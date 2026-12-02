"""Penyimpanan run: state (checkpoint), ledger berantai-hash, registri paket, umpan aktivitas kantor."""

import os
import shutil

from . import config as C
from .util import RunLock, atomic_write_json, canonical_json, hash_obj, now_iso, read_json, read_jsonl, sha256_file, sha256_text

GENESIS = "0" * 64
FEED_MAX = 400


class Run:
    def __init__(self, run_dir):
        self.dir = os.path.abspath(run_dir)
        self._state = None

    # ------------------------------------------------------------------ paths
    def path(self, *parts):
        return os.path.join(self.dir, *parts)

    @property
    def state_path(self):
        return self.path("state.json")

    @property
    def ledger_path(self):
        return self.path("ledger.jsonl")

    def exists(self):
        return os.path.exists(self.state_path)

    def lock(self):
        return RunLock(self.path(".lock"))

    # ------------------------------------------------------------------ state
    @property
    def state(self):
        if self._state is None:
            self._state = read_json(self.state_path)
            if self._state is None:
                raise FileNotFoundError("Tidak ada run di %s (state.json tidak ditemukan)." % self.dir)
        return self._state

    @property
    def cfg(self):
        return self.state["config"]

    def save_state(self):
        self._state["updated_at"] = now_iso()
        atomic_write_json(self.state_path, self._state)

    def create(self, config, office):
        os.makedirs(self.path("packets"), exist_ok=True)
        self._state = {
            "schema_version": C.SCHEMA_VERSION,
            "engine_version": C.ENGINE_VERSION,
            "created_at": now_iso(),
            "updated_at": now_iso(),
            "config": config,
            "office": {"id": office["id"], "nama": office["nama"], "sha256": office["_sha256"]},
            "phase": "init",
            "phase_history": [],
            "packet_seq": 0,
            "packets": {},
            "review_round": 0,
            "revisi_done": 0,
            "blocked": None,
            "flags": [],
            "feed": [],
            "live_url": None,
            "live_key": None,
        }
        self.save_state()
        self.log("run_initialized", {"config": config, "office": self._state["office"]})

    def set_phase(self, phase, note=None):
        st = self.state
        if st["phase"] == phase:
            return
        st["phase_history"].append({"from": st["phase"], "to": phase, "at": now_iso(), "note": note})
        st["phase"] = phase
        self.save_state()
        self.log("phase_changed", {"to": phase, "note": note})

    def flag(self, code, detail):
        entry = {"code": code, "detail": detail, "at": now_iso()}
        self.state["flags"].append(entry)
        self.log("flag", entry)

    def feed(self, staf, teks, kind="info"):
        """Satu baris di umpan aktivitas kantor (ditampilkan di halaman kantor)."""
        st = self.state
        st["feed"].append({"n": len(st["feed"]) + st.get("feed_dropped", 0), "at": now_iso(), "staf": staf, "teks": teks, "kind": kind})
        if len(st["feed"]) > FEED_MAX:
            drop = len(st["feed"]) - FEED_MAX
            st["feed"] = st["feed"][drop:]
            st["feed_dropped"] = st.get("feed_dropped", 0) + drop

    # ----------------------------------------------------------------- ledger
    def _last_hash(self):
        rows = read_jsonl(self.ledger_path)
        return (rows[-1]["hash"], rows[-1]["seq"]) if rows else (GENESIS, -1)

    def log(self, event, data):
        prev, seq = self._last_hash()
        entry = {"seq": seq + 1, "ts": now_iso(), "event": event, "data": data, "prev": prev}
        entry["hash"] = sha256_text(prev + canonical_json({k: entry[k] for k in ("seq", "ts", "event", "data", "prev")}))
        with open(self.ledger_path, "a", encoding="utf-8") as fh:
            fh.write(canonical_json(entry) + "\n")
        return entry

    # ---------------------------------------------------------------- packets
    def packet_dir(self, pid):
        return self.path("packets", pid)

    def packet_output_path(self, pid):
        return self.path("packets", pid, "output.json")

    def packet_prompt_path(self, pid):
        return self.path("packets", pid, "packet.md")

    def register_packet(self, ptype, stage, staf, payload, prompt_text, title):
        self.state["packet_seq"] += 1
        pid = "P%03d-%s" % (self.state["packet_seq"], ptype)
        input_hash = hash_obj(payload)
        os.makedirs(self.packet_dir(pid), exist_ok=True)
        prompt_text = prompt_text.replace("{{PACKET_ID}}", pid).replace("{{INPUT_HASH}}", input_hash)
        with open(self.packet_prompt_path(pid), "w", encoding="utf-8") as fh:
            fh.write(prompt_text)
        record = {"id": pid, "type": ptype, "stage": stage, "staf": staf, "title": title, "status": "pending",
                  "attempts": 0, "input_hash": input_hash, "created_at": now_iso(), "errors": []}
        atomic_write_json(self.path("packets", pid, "meta.json"), {"record": record, "payload": payload})
        self.state["packets"][pid] = record
        self.log("packet_created", {"id": pid, "type": ptype, "stage": stage, "staf": staf, "input_hash": input_hash})
        return pid

    def packet_payload(self, pid):
        return read_json(self.path("packets", pid, "meta.json"))["payload"]

    def packet_output(self, pid):
        return read_json(self.packet_output_path(pid))

    def packets_for(self, stage):
        return [p for p in self.state["packets"].values() if p["stage"] == stage]

    def mark_packet_done(self, pid):
        rec = self.state["packets"][pid]
        rec["status"] = "done"
        rec["done_at"] = now_iso()
        rec["output_sha256"] = sha256_file(self.packet_output_path(pid))
        self.log("packet_ingested", {"id": pid, "output_sha256": rec["output_sha256"]})

    def reject_packet_output(self, pid, errors):
        rec = self.state["packets"][pid]
        rec["attempts"] += 1
        rec["errors"] = errors[:30]
        dst = self.path("packets", pid, "output.rejected.%d.json" % rec["attempts"])
        shutil.move(self.packet_output_path(pid), dst)
        self.log("packet_rejected", {"id": pid, "attempt": rec["attempts"], "errors": errors[:10]})
        if rec["attempts"] >= C.MAX_ATTEMPTS:
            self.abandon_packet(pid, "gagal validasi %d kali" % rec["attempts"])

    def abandon_packet(self, pid, reason):
        rec = self.state["packets"][pid]
        rec["status"] = "abandoned"
        rec["abandon_reason"] = reason
        self.log("packet_abandoned", {"id": pid, "reason": reason})

    # ------------------------------------------------------------------ misc
    def load(self, name, default=None):
        return read_json(self.path(name), default)

    def save(self, name, obj):
        atomic_write_json(self.path(name), obj)
