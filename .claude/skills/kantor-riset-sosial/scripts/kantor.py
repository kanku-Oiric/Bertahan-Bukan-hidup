#!/usr/bin/env python3
"""Mesin Kantor Riset (pengatur deterministik untuk agen riset). Hanya pustaka standar.

  init      "PERMINTAAN" [jenis=laporan|tinjauan|desain|analisis] [data=PATH] [kedalaman=ringkas|standar|mendalam]
            [bukti=web|internal] [konteks=ya|tidak] [bahasa=id|en] [max_parallel=N] [output_dir=DIR] [resume=true|false]
                                     Mulai (atau lanjutkan) satu pekerjaan riset.
  next      --run DIR                Serap output, jalankan langkah deterministik, kembalikan paket berikutnya.
  check     --run DIR --packet ID    Validasi output satu paket (dipakai agen pekerja).
  abandon   --run DIR --packet ID --reason TEKS
                                     Tinggalkan paket yang benar-benar tidak bisa dikerjakan.
  retry     --run DIR                Buka lagi paket yang ditinggalkan di tahap yang terblokir.
  status    --run DIR                Ringkasan progres.
  live      --run DIR [--url URL]    Siapkan kantor-artifact.html + kantor-live.json untuk Artifact live.
  page      --run DIR | --demo [--out FILE]
                                     Tulis ulang kantor.html (atau halaman contoh tanpa run).
  report    --run DIR                Bangun ulang laporan run yang selesai.
  verify    --run DIR                Verifikasi integritas (exit 0 = lulus).
  list-runs [--root DIR]             Daftar run kantor ini.
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from kr import config as C  # noqa: E402
from kr import office as O  # noqa: E402
from kr import page as PG  # noqa: E402
from kr import pipeline as PL  # noqa: E402
from kr import report as REP  # noqa: E402
from kr import validate as VAL  # noqa: E402
from kr.store import Run  # noqa: E402
from kr.util import atomic_write_text, read_json  # noqa: E402


def emit(obj):
    print(json.dumps(obj, ensure_ascii=False, indent=1))


def fail(msg, code=2):
    emit({"ok": False, "error": msg})
    sys.exit(code)


def flags(argv):
    """--run DIR --packet ID --reason TEKS --url URL --out FILE --root DIR --demo"""
    out, rest, i = {}, [], 0
    while i < len(argv):
        a = argv[i]
        if a.startswith("--"):
            key = a[2:]
            if "=" in key:
                k, v = key.split("=", 1)
                out[k] = v
            elif key in ("demo",):
                out[key] = True
            elif i + 1 < len(argv):
                out[key] = argv[i + 1]
                i += 1
            else:
                fail("--%s butuh nilai" % key)
        else:
            rest.append(a)
        i += 1
    return out, rest


def run_of(opts):
    if "run" not in opts:
        fail("butuh --run DIR")
    run = Run(opts["run"])
    if not run.exists():
        fail("tidak ada run di %s" % run.dir)
    return run


def office():
    try:
        return O.load()
    except (OSError, ValueError) as exc:
        fail("office.json tidak bisa dibaca: %s" % exc)


def _live(run, s):
    st = run.state
    key = s["rev"]
    push = bool(st.get("live_url")) and key != st.get("live_key")
    return {"url": st.get("live_url"), "push": push, "collection": C.LIVE_COLLECTION, "doc_id": C.LIVE_DOC_ID,
            "file": run.path(C.LIVE_FILE), "key": key}


# ------------------------------------------------------------------ perintah
def cmd_init(argv):
    off = office()
    opts, rest = C.parse_kv(argv)
    resume = opts.pop("resume", "true").lower() != "false"
    cfg, errors = C.build_config(off, " ".join(rest), opts)
    if errors:
        fail("; ".join(errors))
    run = Run(cfg["output_dir"])
    if run.exists():
        if resume:
            st = run.state
            if st["config"]["permintaan"] != cfg["permintaan"] or st["config"]["kantor"] != off["id"]:
                fail("direktori %s sudah berisi run lain; pakai output_dir lain" % run.dir)
            emit({"ok": True, "run_dir": run.dir, "resumed": True, "phase": st["phase"], "kantor": off["nama"]})
            return
        i = 2
        while Run("%s-%d" % (cfg["output_dir"], i)).exists():
            i += 1
        cfg["output_dir"] = "%s-%d" % (cfg["output_dir"], i)
        run = Run(cfg["output_dir"])
    run.create(cfg, off)
    run.feed(off["peran"]["brief"], "Pekerjaan baru masuk ke %s: %s" % (off["nama"], cfg["permintaan"][:140]), "mulai")
    run.save_state()
    PG.write(run, off)
    emit({"ok": True, "run_dir": run.dir, "resumed": False, "kantor": off["nama"], "jenis": C.JENIS[cfg["jenis"]],
          "tahap": [C.TAHAP_LABEL[p] for p in C.tahap_untuk(cfg)], "page": run.path(C.PAGE_FILE)})


def cmd_next(argv):
    off = office()
    opts, _ = flags(argv)
    run = run_of(opts)
    with run.lock():
        PL.ingest(run, off)
        PL.advance(run, off)
        run.save_state()
        s = PG.write(run, off)
        live = _live(run, s)
        if live["push"]:
            run.state["live_key"] = live["key"]
            run.save_state()
    st = run.state
    base = {"run_dir": run.dir, "phase": st["phase"], "progress": PL.progress(run),
            "kantor": {"page": run.path(C.PAGE_FILE), "live": live, "feed": [f["teks"] for f in st["feed"][-5:]]}}
    if st.get("blocked"):
        emit(dict(base, action="blocked", blocked=st["blocked"]))
    elif st["phase"] == "selesai":
        rep = run.load("report.json") or {}
        emit(dict(base, action="done", report=run.path("report.md"), report_json=run.path("report.json"),
                  summary={"judul": rep.get("judul"), "peringatan": rep.get("peringatan"), "review": (rep.get("review") or [{}])[-1].get("rerata"),
                           "sumber_dikutip": len((rep.get("audit_sitasi") or {}).get("dikutip", []))}))
    else:
        emit(dict(base, action="execute_packets", max_parallel=run.cfg["max_parallel"], packets=PL.pending_packets(run, off)))


def cmd_check(argv):
    off = office()
    opts, _ = flags(argv)
    run = run_of(opts)
    pid = opts.get("packet")
    rec = run.state["packets"].get(pid)
    if not rec:
        fail("paket %s tidak ada" % pid)
    if rec["status"] != "pending":
        print("OK (paket %s sudah %s)" % (pid, rec["status"]))
        return
    path = run.packet_output_path(pid)
    if not os.path.exists(path):
        print("GAGAL: belum ada output di %s" % path)
        sys.exit(1)
    try:
        out = read_json(path)
    except (ValueError, UnicodeDecodeError) as exc:
        print("GAGAL: output bukan JSON valid: %s" % exc)
        sys.exit(1)
    errs = VAL.validate(run, off, pid, out)
    if errs:
        print("GAGAL: %d galat" % len(errs))
        for e in errs:
            print("- " + e)
        sys.exit(1)
    print("OK")


def cmd_abandon(argv):
    opts, _ = flags(argv)
    run = run_of(opts)
    pid, reason = opts.get("packet"), (opts.get("reason") or "").strip()
    if not reason:
        fail("butuh --reason")
    with run.lock():
        rec = run.state["packets"].get(pid)
        if not rec or rec["status"] != "pending":
            fail("paket %s tidak pending" % pid)
        run.abandon_packet(pid, reason)
        run.feed(rec["staf"], "Paket %s ditinggalkan: %s" % (rec["title"], reason[:120]), "gagal")
        run.save_state()
    emit({"ok": True, "abandoned": pid})


def cmd_retry(argv):
    opts, _ = flags(argv)
    run = run_of(opts)
    with run.lock():
        st = run.state
        phase = (st.get("blocked") or {}).get("phase") or st["phase"]
        reopened = []
        for p in st["packets"].values():
            if p["stage"] == phase and p["status"] == "abandoned":
                p.update({"status": "pending", "attempts": 0, "errors": []})
                p.pop("abandon_reason", None)
                reopened.append(p["id"])
        if not reopened:
            fail("tidak ada paket yang bisa diulang di tahap %s" % phase)
        st["blocked"] = None
        run.log("retry", {"phase": phase, "packets": reopened})
        run.save_state()
    emit({"ok": True, "reopened": reopened})


def cmd_status(argv):
    opts, _ = flags(argv)
    run = run_of(opts)
    st = run.state
    counts = {}
    for p in st["packets"].values():
        counts[p["status"]] = counts.get(p["status"], 0) + 1
    emit({"run_dir": run.dir, "kantor": st["office"]["nama"], "permintaan": st["config"]["permintaan"], "jenis": C.JENIS[st["config"]["jenis"]],
          "phase": st["phase"], "progress": PL.progress(run), "paket": counts, "blocked": st.get("blocked"),
          "flags": [f["detail"] for f in st["flags"]], "feed": [f["teks"] for f in st["feed"][-8:]]})


def cmd_live(argv):
    off = office()
    opts, _ = flags(argv)
    run = run_of(opts)
    if "url" in opts:
        url = opts["url"].strip()
        if not url.startswith("https://"):
            fail("--url harus alamat artifact https://...")
        with run.lock():
            run.state["live_url"] = url
            run.save_state()
            run.log("live_url_set", {"url": url})
    pagef, s = PG.write_artifact(run, off)
    emit({"artifact_page": pagef, "live_file": run.path(C.LIVE_FILE), "collection": C.LIVE_COLLECTION, "doc_id": C.LIVE_DOC_ID,
          "capabilities": {"db": {}}, "icon": "office", "description": "%s: %s" % (off["nama"], s["permintaan"][:150]),
          "url": run.state.get("live_url"), "cloud_session": os.environ.get("CLAUDE_CODE_REMOTE", "").lower() == "true"})


def cmd_page(argv):
    off = office()
    opts, _ = flags(argv)
    if opts.get("demo"):
        out = os.path.abspath(opts.get("out", "kantor-demo.html"))
        atomic_write_text(out, PG.render(PG.demo_summary(off), off))
        emit({"page": out})
        return
    run = run_of(opts)
    PG.write(run, off)
    emit({"page": run.path(C.PAGE_FILE)})


def cmd_report(argv):
    off = office()
    opts, _ = flags(argv)
    run = run_of(opts)
    if run.state["phase"] != "selesai":
        fail("run belum selesai (tahap %s)" % run.state["phase"])
    with run.lock():
        REP.build(run, off)
        run.save_state()
    emit({"report": run.path("report.md"), "report_json": run.path("report.json")})


def cmd_verify(argv):
    opts, _ = flags(argv)
    run = run_of(opts)
    res = REP.verify(run)
    emit(res)
    sys.exit(0 if res["ok"] else 1)


def cmd_list_runs(argv):
    off = office()
    opts, _ = flags(argv)
    root = os.path.abspath(opts.get("root", "kantor-riset-runs"))
    rows = []
    if os.path.isdir(root):
        for name in sorted(os.listdir(root)):
            run = Run(os.path.join(root, name))
            if run.exists() and run.state["config"]["kantor"] == off["id"]:
                st = run.state
                rows.append({"run_dir": run.dir, "permintaan": st["config"]["permintaan"], "jenis": st["config"]["jenis"], "phase": st["phase"],
                             "updated_at": st["updated_at"]})
    emit({"kantor": off["nama"], "runs": rows})


COMMANDS = {"init": cmd_init, "next": cmd_next, "check": cmd_check, "abandon": cmd_abandon, "retry": cmd_retry, "status": cmd_status,
            "live": cmd_live, "page": cmd_page, "report": cmd_report, "verify": cmd_verify, "list-runs": cmd_list_runs}


def main(argv):
    if not argv or argv[0] in ("-h", "--help", "help") or argv[0] not in COMMANDS:
        print(__doc__)
        sys.exit(0 if argv and argv[0] in ("-h", "--help", "help") else 2)
    try:
        COMMANDS[argv[0]](argv[1:])
    except RuntimeError as exc:
        fail(str(exc))


if __name__ == "__main__":
    main(sys.argv[1:])
