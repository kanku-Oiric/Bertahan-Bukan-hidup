"""Alur kerja kantor: menyerap output paket, menjalankan langkah deterministik, membuat paket tahap berikutnya.

Tahap per jenis (lihat config.tahap_untuk): brief → [cari → cek] → [hitung] → inti → tulis → review ⇄ revisi → selesai.
Mesin tidak pernah memanggil LLM; keputusan (lanjut, revisi, blokir) dihitung dari output yang tervalidasi.
"""

import os
import shutil
import statistics

from . import config as C
from . import office as O
from . import packets as P
from . import report as REP
from . import sources as SRC
from . import stats as ST
from . import validate as VAL
from .util import now_iso, read_json, sha256_file


# ------------------------------------------------------------------ menyerap output
def ingest(run, office):
    changed = False
    for pid in sorted(run.state["packets"]):
        rec = run.state["packets"][pid]
        if rec["status"] != "pending" or not os.path.exists(run.packet_output_path(pid)):
            continue
        try:
            out = read_json(run.packet_output_path(pid))
        except (ValueError, UnicodeDecodeError) as exc:
            out, errs = None, ["output bukan JSON valid: %s" % exc]
        else:
            errs = VAL.validate(run, office, pid, out)
        if errs:
            run.reject_packet_output(pid, errs)
            nama = O.staf_label(office, rec["staf"])
            if rec["status"] == "abandoned":
                run.feed(rec["staf"], "%s menyerah pada %s setelah %d percobaan" % (nama, rec["title"], rec["attempts"]), "gagal")
            else:
                run.feed(rec["staf"], "%s merapikan ulang %s (%d catatan format)" % (nama, rec["title"], len(errs)), "ulang")
        else:
            run.mark_packet_done(pid)
            apply(run, office, pid, out)
        changed = True
    if changed:
        run.save_state()
    return changed


def apply(run, office, pid, out):
    rec = run.state["packets"][pid]
    nama = O.staf_label(office, rec["staf"])
    t = rec["type"]
    if t == "brief":
        run.save("brief.json", out)
        run.feed(rec["staf"], "%s merumuskan brief: %d sub-pertanyaan" % (nama, len(out["sub_pertanyaan"])), "selesai")
    elif t == "cari":
        sub = run.packet_payload(pid)["sub_pertanyaan"]["id"]
        new, dup = SRC.merge(run, pid, sub, out["sumber"])
        run.feed(rec["staf"], "%s menemukan %d sumber untuk %s (%d baru)" % (nama, len(out["sumber"]), sub, new), "selesai")
    elif t == "cek":
        rows = SRC.load(run)
        by = {s["id"]: s for s in rows}
        counts = {}
        for h in out["hasil"]:
            s = by[h["id"]]
            s["status"] = h["status"]
            s["catatan_cek"] = h.get("catatan") or ""
            s["dibuka_pemeriksa"] = h.get("dibuka")
            marks = {x["indeks"]: x["cocok"] for x in h.get("temuan") or []}
            for i, tm in enumerate(s["temuan"]):
                if i in marks:
                    tm["status"] = "cocok" if marks[i] else "tidak_cocok"
            counts[h["status"]] = counts.get(h["status"], 0) + 1
        SRC.save(run, rows)
        bits = ", ".join("%d %s" % (n, C.STATUS_SUMBER[k]) for k, n in sorted(counts.items()))
        run.feed(rec["staf"], "%s memeriksa %d sumber: %s" % (nama, len(out["hasil"]), bits), "selesai")
    elif t in ("tulis", "revisi"):
        n = run.state["revisi_done"] + (1 if t == "revisi" else 0)
        run.save("draf_%d.json" % n, out)
        run.save("draf.json", out)
        run.feed(rec["staf"], "%s %s draf \"%s\"" % (nama, "merevisi" if t == "revisi" else "menulis", out["judul"][:80]), "selesai")
    elif t == "review":
        rnd = run.state["review_round"]
        run.save("review_%d.json" % rnd, out)
        mean = statistics.fmean(out["skor"].values())
        serious = sum(1 for m in out["masalah"] if m["tingkat"] in ("kritis", "mayor"))
        run.feed(rec["staf"], "%s menilai draf: rerata %.1f/5, %d masalah kritis/mayor" % (nama, mean, serious), "selesai")
    else:
        label = {"analisis": "menyelesaikan analisis %s" % ", ".join(j["sub"] for j in out.get("jawaban", [])),
                 "peta": "memetakan %d tema literatur" % len(out.get("tema", [])),
                 "desain": "merancang desain %s" % out.get("pendekatan", ""),
                 "tafsir": "menafsirkan %d hasil analisis" % len(out.get("temuan", []))}.get(t, "menyelesaikan %s" % rec["title"])
        run.feed(rec["staf"], "%s %s" % (nama, label), "selesai")


# ------------------------------------------------------------------ alur tahap
def block(run, reason, hint):
    run.state["blocked"] = {"phase": run.state["phase"], "reason": reason, "hint": hint, "at": now_iso()}
    run.log("blocked", run.state["blocked"])
    run.feed("kepala", "Kantor terhenti: %s" % reason, "gagal")
    run.save_state()


def _done_outputs(run, stage):
    return [(p, run.packet_output(p["id"])) for p in run.packets_for(stage) if p["status"] == "done"]


def _abandoned(run, stage):
    return [p for p in run.packets_for(stage) if p["status"] == "abandoned"]


def _next_in_sequence(cfg, phase):
    seq = C.tahap_untuk(cfg)
    return seq[seq.index(phase) + 1]


def advance(run, office):
    for _ in range(50):
        st = run.state
        if st.get("blocked") or st["phase"] == "selesai":
            return
        phase = st["phase"]
        if phase == "init":
            start(run, office, "brief")
            continue
        if any(p["status"] == "pending" for p in run.packets_for(phase)):
            return
        nxt = finish(run, office, phase)
        if nxt is None:
            return
        start(run, office, nxt)


def brief_of(run):
    return run.load("brief.json")


def start(run, office, phase):
    run.set_phase(phase)
    cfg, st = run.cfg, run.state
    kepala = office["peran"]["brief"]
    if phase == "brief":
        profil = None
        if cfg["jenis"] == "analisis":
            ext = os.path.splitext(cfg["data"])[1].lower()
            copy = run.path("data", "masukan" + ext)
            if not os.path.exists(copy):
                os.makedirs(run.path("data"), exist_ok=True)
                shutil.copyfile(cfg["data"], copy)
                st["data_sha256"] = sha256_file(copy)
                run.log("data_copied", {"source": cfg["data"], "sha256": st["data_sha256"]})
            try:
                table = ST.Table.load(copy)
            except (ValueError, OSError, KeyError) as exc:
                block(run, "data tidak bisa dibaca: %s" % exc, "Periksa berkas data (CSV/TSV/XLSX dengan baris judul kolom), lalu mulai run baru.")
                return
            profil = table.profile()
            run.save("data_profil.json", profil)
        P.brief(run, office, profil)
        run.feed(kepala, "%s membaca permintaan dan menyusun brief" % O.staf_label(office, kepala), "mulai")
    elif phase == "cari":
        brief = brief_of(run)
        for sub in brief["sub_pertanyaan"]:
            P.cari(run, office, brief, sub)
            run.feed(sub["spesialis"], "%s mulai mencari sumber untuk %s" % (O.staf_label(office, sub["spesialis"]), sub["id"]), "mulai")
    elif phase == "cek":
        rows = [s for s in SRC.load(run) if s["status"] == "belum_dicek"]
        per = C.KEDALAMAN[cfg["kedalaman"]]["cek_per_paket"]
        for i in range(0, len(rows), per):
            P.cek(run, office, rows[i:i + per], i // per + 1)
        if rows:
            ver = office["peran"]["cek"]
            run.feed(ver, "%s mulai memeriksa %d sumber" % (O.staf_label(office, ver), len(rows)), "mulai")
    elif phase == "hitung":
        analis = office["peran"]["hitung"]
        table = ST.Table.load(run.path("data", "masukan" + os.path.splitext(cfg["data"])[1].lower()))
        hasil = ST.run_plan(table, brief_of(run)["rencana_analisis"])
        grafik = ST.charts(table, hasil, run.path("grafik"))
        run.save("hasil_analisis.json", {"hasil": hasil, "grafik": grafik, "data_sha256": st.get("data_sha256")})
        gagal = [r["id"] for r in hasil if isinstance(r["hasil"], dict) and r["hasil"].get("galat")]
        run.log("analysis_computed", {"n": len(hasil), "gagal": gagal})
        run.feed(analis, "%s menghitung %d analisis dan %d grafik%s" % (O.staf_label(office, analis), len(hasil), len(grafik),
                                                                         (" (%d tidak bisa dihitung)" % len(gagal)) if gagal else ""), "selesai")
    elif phase == "analisis":
        brief, rows = brief_of(run), SRC.usable(SRC.load(run))
        groups = {}
        for sub in brief["sub_pertanyaan"]:
            groups.setdefault(sub["spesialis"], []).append(sub)
        for staf, subs in groups.items():
            P.analisis(run, office, staf, brief, subs, rows)
            run.feed(staf, "%s menganalisis %s" % (O.staf_label(office, staf), ", ".join(s["id"] for s in subs)), "mulai")
    elif phase in ("peta", "desain"):
        brief, rows = brief_of(run), SRC.usable(SRC.load(run))
        (P.peta if phase == "peta" else P.desain)(run, office, brief, rows)
        staf = office["peran"][phase]
        run.feed(staf, "%s mulai %s" % (O.staf_label(office, staf), "memetakan literatur" if phase == "peta" else "merancang penelitian"), "mulai")
    elif phase == "tafsir":
        brief, h = brief_of(run), run.load("hasil_analisis.json")
        rows = SRC.usable(SRC.load(run)) if cfg["konteks"] == "ya" else []
        P.tafsir(run, office, brief, run.load("data_profil.json"), h["hasil"], h["grafik"], rows)
        staf = office["peran"]["tafsir"]
        run.feed(staf, "%s mulai menafsirkan hasil hitung" % O.staf_label(office, staf), "mulai")
    elif phase == "tulis":
        P.tulis(run, office, brief_of(run), bahan(run), SRC.usable(SRC.load(run)))
        staf = office["peran"]["tulis"]
        run.feed(staf, "%s mulai menulis draf" % O.staf_label(office, staf), "mulai")
    elif phase == "review":
        st["review_round"] += 1
        P.review(run, office, brief_of(run), run.load("draf.json"), bahan(run), SRC.usable(SRC.load(run)), st["review_round"])
        staf = office["peran"]["review"]
        run.feed(staf, "%s mulai mereview draf (putaran %d)" % (O.staf_label(office, staf), st["review_round"]), "mulai")
    elif phase == "revisi":
        rev = run.load("review_%d.json" % st["review_round"])
        P.revisi(run, office, brief_of(run), run.load("draf.json"), rev, bahan(run), SRC.usable(SRC.load(run)), st["revisi_done"] + 1)
        staf = office["peran"]["revisi"]
        run.feed(staf, "%s merevisi draf sesuai %d catatan review" % (O.staf_label(office, staf), len(rev["masalah"])), "mulai")
    elif phase == "selesai":
        REP.build(run, office)
        run.feed(kepala, "Laporan selesai: %s" % (run.load("draf.json") or {}).get("judul", "")[:90], "selesai")
    run.save_state()


def finish(run, office, phase):
    """Dipanggil saat tidak ada paket pending di tahap ini. Mengembalikan tahap berikutnya, atau None (terblokir/selesai)."""
    cfg, st = run.cfg, run.state
    if phase == "brief":
        if not brief_of(run):
            block(run, "brief riset tidak berhasil dibuat", "Jalankan `retry` untuk mengulang paket brief, atau perjelas permintaan lalu mulai run baru.")
            return None
        return _next_in_sequence(cfg, phase)
    if phase == "cari":
        lost = _abandoned(run, "cari")
        if lost:
            run.flag("cari_sebagian", "%d paket cari ditinggalkan: %s" % (len(lost), ", ".join(p["id"] for p in lost)))
        if not SRC.load(run):
            block(run, "pencarian tidak menghasilkan sumber",
                  "Pastikan WebSearch/WebFetch tersedia untuk agen, lalu jalankan `retry`. Tanpa web, mulai run baru dengan bukti=internal.")
            return None
        return "cek"
    if phase == "cek":
        lost = _abandoned(run, "cek")
        if lost:
            run.flag("cek_sebagian", "%d paket cek ditinggalkan; sumbernya tetap berstatus belum dicek" % len(lost))
        rows = SRC.load(run)
        if not SRC.usable(rows):
            block(run, "semua sumber gagal pemeriksaan", "Jalankan `retry` pada tahap cari, atau persempit permintaan lalu mulai run baru.")
            return None
        out = [s for s in rows if s["status"] == "tidak_cocok"]
        if out:
            run.flag("sumber_dikeluarkan", "%d sumber dikeluarkan karena tidak cocok: %s" % (len(out), ", ".join(s["id"] for s in out)))
        return _next_in_sequence(cfg, phase)
    if phase == "hitung":
        return "tafsir"
    if phase == "analisis":
        done = _done_outputs(run, "analisis")
        lost = _abandoned(run, "analisis")
        if not done:
            block(run, "tidak ada analisis spesialis yang selesai", "Jalankan `retry` untuk mengulang paket analisis.")
            return None
        if lost:
            run.flag("analisis_sebagian", "sub-pertanyaan tanpa analisis: %s" % ", ".join(
                s["id"] for p in lost for s in run.packet_payload(p["id"])["tugas"]))
        return "tulis"
    if phase in ("peta", "tafsir"):
        if _abandoned(run, phase):
            run.flag("%s_gagal" % phase, "paket %s ditinggalkan; penulis bekerja dari %s" % (phase, "sumber" if phase == "peta" else "hasil hitung mentah"))
        return "tulis"
    if phase == "desain":
        done = _done_outputs(run, "desain")
        if not done:
            block(run, "desain penelitian tidak berhasil dibuat", "Jalankan `retry` untuk mengulang paket desain.")
            return None
        des = done[-1][1]
        run.save("ukuran_sampel.json", ST.sample_size(des["ukuran_sampel"]))
        return "tulis"
    if phase == "tulis":
        if not run.load("draf.json"):
            block(run, "draf tidak berhasil ditulis", "Jalankan `retry` untuk mengulang paket tulis.")
            return None
        return "review"
    if phase == "review":
        rev = run.load("review_%d.json" % st["review_round"])
        if not rev:
            run.flag("review_gagal", "review putaran %d ditinggalkan; laporan terbit tanpa review" % st["review_round"])
            return "selesai"
        maks = C.KEDALAMAN[cfg["kedalaman"]]["revisi"]
        if needs_revision(rev) and st["revisi_done"] < maks:
            return "revisi"
        if needs_revision(rev):
            run.flag("review_belum_lulus", "batas %d putaran revisi tercapai; masalah tersisa dicatat di laporan" % maks)
        return "selesai"
    if phase == "revisi":
        if _abandoned(run, "revisi") and not _done_outputs(run, "revisi")[st["revisi_done"]:]:
            run.flag("revisi_gagal", "revisi putaran %d ditinggalkan; draf sebelumnya dipakai" % (st["revisi_done"] + 1))
            return "selesai"
        st["revisi_done"] += 1
        return "review"
    return None


def needs_revision(rev):
    mean = statistics.fmean(rev["skor"].values())
    serious = any(m["tingkat"] in ("kritis", "mayor") for m in rev["masalah"])
    return serious or mean < C.REVIEW_LULUS


def bahan(run):
    """Hasil kerja tim yang diteruskan ke penulis dan pengulas."""
    cfg = run.cfg
    jenis = cfg["jenis"]
    if jenis == "laporan":
        return {"analisis": [dict(out, staf=p["staf"]) for p, out in _done_outputs(run, "analisis")]}
    if jenis == "tinjauan":
        done = _done_outputs(run, "peta")
        return {"peta": done[-1][1] if done else None}
    if jenis == "desain":
        done = _done_outputs(run, "desain")
        return {"desain": done[-1][1] if done else None, "ukuran_sampel_hitung": run.load("ukuran_sampel.json")}
    h = run.load("hasil_analisis.json") or {}
    done = _done_outputs(run, "tafsir")
    return {"tafsir": done[-1][1] if done else None, "hasil": h.get("hasil"), "grafik": [g["judul"] for g in h.get("grafik", [])],
            "profil_data": run.load("data_profil.json")}


def strip_header(out):
    return {k: v for k, v in (out or {}).items() if k not in ("packet_id", "input_hash")}


# ------------------------------------------------------------------ untuk CLI
def pending_packets(run, office):
    out = []
    for pid in sorted(run.state["packets"]):
        rec = run.state["packets"][pid]
        if rec["status"] != "pending":
            continue
        e = {"id": pid, "type": rec["type"], "staf": rec["staf"], "staf_nama": O.staf_label(office, rec["staf"]), "title": rec["title"],
             "packet_path": run.packet_prompt_path(pid), "output_path": run.packet_output_path(pid)}
        if rec["errors"]:
            e["last_errors"] = rec["errors"][:8]
        out.append(e)
    return out


def progress(run):
    st = run.state
    phase = st["phase"]
    ps = run.packets_for(phase)
    label = C.TAHAP_LABEL.get(phase, phase)
    if phase in ("review", "revisi"):
        label += " putaran %d" % (st["review_round"] if phase == "review" else st["revisi_done"] + 1)
    if not ps:
        return label
    done = sum(1 for p in ps if p["status"] != "pending")
    return "%s: %d/%d paket selesai" % (label, done, len(ps))
