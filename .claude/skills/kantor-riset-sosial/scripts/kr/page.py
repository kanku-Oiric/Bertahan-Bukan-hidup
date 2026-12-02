"""Halaman kantor pixel: ringkasan run untuk tampilan, dokumen live (database Artifact), dan sprite Gobyet."""

import base64
import json
import os
import re

from . import config as C
from . import office as O
from . import sources as SRC
from .util import atomic_write_text, now_iso, read_json, sha256_text

SKILL_DIR = O.SKILL_DIR
TEMPLATE = os.path.join(SKILL_DIR, "templates", "kantor.html")
ASSETS = os.path.join(SKILL_DIR, "assets", "gobyet")


# ------------------------------------------------------------------ sprite
def sprites(office, root=ASSETS):
    """Sheet Gobyet (data URI) untuk setiap staf: idle, kerja, selesai (victory), gagal (defeat). None bila aset tidak ada."""
    reg = read_json(os.path.join(root, "kantor.json"))
    if not reg:
        return None
    out = {"canvas": reg["canvas"], "anchor": reg["anchor"], "chars": {}}
    for sid, s in office["staf"].items():
        c = reg["chars"].get(s["char"])
        if not c:
            continue
        states = {}
        for role, name in (("idle", "idle"), ("kerja", s["kerja"]), ("selesai", c.get("victory", "victory")), ("gagal", c.get("defeat", "defeat"))):
            st = c["states"].get(name)
            path = os.path.join(root, st["sheet"]) if st else None
            if not st or not os.path.exists(path):
                continue
            with open(path, "rb") as fh:
                uri = "data:image/png;base64," + base64.b64encode(fh.read()).decode("ascii")
            states[role] = {"n": st["n"], "ms": st["ms"], "loop": st["loop"], "src": uri}
        if "idle" in states:
            out["chars"][s["char"]] = {"name": c["name"], "states": states}
    return out if out["chars"] else None


# ------------------------------------------------------------------ ringkasan
def tahap_view(run):
    st, cfg = run.state, run.cfg
    seq = C.tahap_untuk(cfg)
    phase = st["phase"]
    order = {p: i for i, p in enumerate(seq)}
    cur = order.get("review" if phase == "revisi" else phase, -1) if phase != "init" else -1
    out = []
    for i, p in enumerate(seq):
        label = C.TAHAP_LABEL[p]
        if p == "review" and st["review_round"] > 1:
            label += " ×%d" % st["review_round"]
        status = "selesai" if (i < cur or phase == "selesai") else ("aktif" if i == cur else "nanti")
        if p == "review" and phase == "revisi":
            label = "Revisi %d" % (st["revisi_done"] + 1)
        out.append({"id": p, "label": label, "status": status})
    return out


def staf_view(run, office):
    st = run.state
    done_run = st["phase"] == "selesai"
    rows = []
    for row in office["tata_letak"]:
        for sid in row:
            s = office["staf"][sid]
            mine = [p for p in st["packets"].values() if p["staf"] == sid]
            pend = [p for p in mine if p["status"] == "pending"]
            done = [p for p in mine if p["status"] == "done"]
            lost = [p for p in mine if p["status"] == "abandoned"]
            hitung = sid == office["peran"]["hitung"] and run.load("hasil_analisis.json") is not None
            if pend:
                status, tugas = "kerja", pend[0]["title"]
            elif lost and not done:
                status, tugas = "gagal", lost[-1]["title"]
            elif done or hitung:
                status, tugas = "selesai", (done[-1]["title"] if done else "Hitung data")
            else:
                status, tugas = "idle", ""
            if done_run and (done or hitung):
                status = "selesai"
            rows.append({"id": sid, "char": s["char"], "nama": s["nama"], "label": s["label"], "keahlian": s["keahlian"], "status": status, "tugas": tugas,
                         "jumlah": len(done)})
    return rows


def summary(run, office):
    st, cfg = run.state, run.cfg
    brief = run.load("brief.json") or {}
    rows = SRC.load(run)
    counts = {}
    for s in rows:
        counts[s["status"]] = counts.get(s["status"], 0) + 1
    ps = list(st["packets"].values())
    out = {
        "run_id": "%s@%s" % (os.path.basename(run.dir), st["created_at"]),
        "kantor": office["id"],
        "permintaan": cfg["permintaan"],
        "jenis": cfg["jenis"],
        "jenis_label": C.JENIS[cfg["jenis"]],
        "kedalaman": cfg["kedalaman"],
        "bukti": cfg["bukti"],
        "judul": brief.get("judul"),
        "pertanyaan": brief.get("pertanyaan_riset"),
        "phase": st["phase"],
        "phase_label": C.TAHAP_LABEL.get(st["phase"], "Persiapan"),
        "tahap": tahap_view(run),
        "staf": staf_view(run, office),
        "feed": st["feed"][-60:],
        "angka": {"sumber": len(rows), "status_sumber": counts, "paket_selesai": sum(1 for p in ps if p["status"] == "done"),
                  "paket_total": len(ps), "review_putaran": st["review_round"]},
        "blocked": st.get("blocked"),
        "done": st["phase"] == "selesai",
        "updated_at": st.get("updated_at") or now_iso(),
    }
    if out["done"]:
        rep = run.load("report.json") or {}
        rv = rep.get("review") or []
        cited = set(rep.get("audit_sitasi", {}).get("dikutip", []))
        out["hasil"] = {
            "judul": rep.get("judul"),
            "ringkasan": rep.get("ringkasan_eksekutif"),
            "kesimpulan": rep.get("kesimpulan"),
            "review": ({"rerata": rv[-1]["rerata"], "putaran": len(rv), "skor": rv[-1]["skor"]} if rv else None),
            "peringatan": rep.get("peringatan", []),
            "sumber": [{"id": s["id"], "judul": s["judul"], "tahun": s.get("tahun"), "url": s.get("url"), "status": s["status"],
                        "jenis": s["jenis"]} for s in rows if s["id"] in cited][:40],
            "laporan": os.path.join(run.dir, "report.md"),
        }
        h = run.load("hasil_analisis.json")
        if h:
            out["hasil"]["analisis"] = len(h.get("hasil", []))
    out["rev"] = sha256_text(json.dumps([out["phase"], [f["n"] for f in out["feed"]], out["angka"], out["done"], bool(out["blocked"])]))[:16]
    return out


def office_view(office):
    return {"id": office["id"], "nama": office["nama"], "slogan": office.get("slogan", ""), "warna": office.get("warna", {}),
            "tata_letak": office["tata_letak"], "bidang": office["bidang"]}


# ------------------------------------------------------------------ render
def render(summary_obj, office):
    with open(TEMPLATE, "r", encoding="utf-8") as fh:
        html = fh.read()
    data = {"run": summary_obj, "office": office_view(office), "sprites": sprites(office), "live": {"collection": C.LIVE_COLLECTION, "doc": C.LIVE_DOC_ID}}
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return html.replace("__KR_DATA__", payload).replace("__KR_TITLE__", office["nama"])


def fragment(html):
    """Isi halaman tanpa doctype/html/head/body: Artifact menambahkan kerangkanya sendiri."""
    html = re.sub(r"(?is)<!doctype[^>]*>|</?html[^>]*>|</?head>|</?body[^>]*>|<meta charset=[^>]*>|<meta name=\"viewport\"[^>]*>|<title>.*?</title>", "", html)
    return html.strip() + "\n"


def _dump(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def live_doc(s, limit=C.LIVE_LIMIT):
    s = json.loads(_dump(s))
    body = _dump(s)
    while len(body.encode("utf-8")) > limit and len(s["feed"]) > 5:
        s["feed"] = s["feed"][len(s["feed"]) // 2:]
        body = _dump(s)
    if len(body.encode("utf-8")) > limit and s.get("hasil"):
        s["hasil"]["sumber"] = s["hasil"]["sumber"][:10]
        s["hasil"]["ringkasan"] = (s["hasil"].get("ringkasan") or "")[:3000]
        body = _dump(s)
    return {"format": "kantor-riset-live/1", "run_id": s["run_id"], "rev": s["rev"], "done": s["done"], "updated_at": s["updated_at"], "summary": body}


def write(run, office):
    """Tulis kantor.html (dengan kerangka) dan kantor-live.json. Mengembalikan ringkasannya."""
    s = summary(run, office)
    atomic_write_text(run.path(C.PAGE_FILE), render(s, office))
    atomic_write_text(run.path(C.LIVE_FILE), _dump(live_doc(s)))
    return s


def write_artifact(run, office):
    s = write(run, office)
    atomic_write_text(run.path(C.ARTIFACT_FILE), fragment(render(s, office)))
    return run.path(C.ARTIFACT_FILE), s


def demo_summary(office):
    """Ringkasan contoh (tanpa run) untuk pratinjau halaman kantor."""
    lay = [sid for row in office["tata_letak"] for sid in row]
    status = ["selesai", "kerja", "kerja", "idle", "selesai", "kerja", "idle", "selesai", "idle", "kerja"]
    staf = []
    for i, sid in enumerate(lay):
        s = office["staf"][sid]
        st = status[i % len(status)]
        staf.append({"id": sid, "char": s["char"], "nama": s["nama"], "label": s["label"], "keahlian": s["keahlian"], "status": st,
                     "tugas": {"kerja": "Cari sumber Q%d" % (i + 1), "selesai": "Brief riset" if i == 0 else "Cek sumber 1"}.get(st, ""), "jumlah": 1 if st == "selesai" else 0})
    sp, kep = office["spesialis"], office["peran"]["brief"]
    nm = lambda sid: office["staf"][sid]["nama"]  # noqa: E731
    feed = [{"n": i, "at": now_iso(), "staf": e[0], "teks": e[1], "kind": e[2]} for i, e in enumerate([
        (kep, "%s membaca permintaan dan menyusun brief" % nm(kep), "mulai"),
        (kep, "%s merumuskan brief: 4 sub-pertanyaan" % nm(kep), "selesai"),
        (sp[0], "%s mulai mencari sumber untuk Q1" % nm(sp[0]), "mulai"),
        (sp[1], "%s mulai mencari sumber untuk Q2" % nm(sp[1]), "mulai"),
        (sp[2], "%s menemukan 7 sumber untuk Q3 (6 baru)" % nm(sp[2]), "selesai"),
    ])]
    s = {"run_id": "demo", "kantor": office["id"], "permintaan": "(contoh) %s" % (office.get("contoh_permintaan") or ["Pertanyaan riset contoh"])[0],
         "jenis": "laporan", "jenis_label": C.JENIS["laporan"], "kedalaman": "standar", "bukti": "web",
         "judul": "Contoh kerja kantor", "pertanyaan": None, "phase": "cari", "phase_label": C.TAHAP_LABEL["cari"],
         "tahap": [{"id": p, "label": C.TAHAP_LABEL[p], "status": ("selesai" if p == "brief" else "aktif" if p == "cari" else "nanti")}
                   for p in ("brief", "cari", "cek", "analisis", "tulis", "review", "selesai")],
         "staf": staf, "feed": feed, "angka": {"sumber": 13, "status_sumber": {"belum_dicek": 13}, "paket_selesai": 3, "paket_total": 6, "review_putaran": 0},
         "blocked": None, "done": False, "updated_at": now_iso(), "demo": True}
    s["rev"] = "demo"
    return s
