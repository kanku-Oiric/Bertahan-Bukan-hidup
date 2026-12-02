"""Konfigurasi kantor (office.json di akar skill): staf Gobyet, peran per tahap, standar bukti, metode, etika."""

import json
import os

from .util import sha256_file

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OFFICE_PATH = os.path.join(SKILL_DIR, "office.json")
PERAN_WAJIB = ("brief", "cek", "peta", "desain", "hitung", "tafsir", "tulis", "review", "revisi")


def load(path=OFFICE_PATH):
    with open(path, "r", encoding="utf-8") as fh:
        office = json.load(fh)
    office["_sha256"] = sha256_file(path)
    problems = check(office)
    if problems:
        raise ValueError("office.json tidak valid: " + "; ".join(problems))
    return office


def check(office):
    out = []
    staf = office.get("staf") or {}
    for key in ("id", "nama", "bidang", "staf", "spesialis", "peran", "tata_letak", "standar_bukti", "metode", "etika"):
        if key not in office:
            out.append("kunci %s tidak ada" % key)
    for sid, s in staf.items():
        for key in ("char", "nama", "label", "keahlian", "kerja"):
            if not s.get(key):
                out.append("staf %s tidak punya %s" % (sid, key))
    for sid in office.get("spesialis", []):
        if sid not in staf:
            out.append("spesialis %s bukan staf" % sid)
    for tahap in PERAN_WAJIB:
        if office.get("peran", {}).get(tahap) not in staf:
            out.append("peran tahap %s tidak menunjuk staf" % tahap)
    seen = [sid for row in office.get("tata_letak", []) for sid in row]
    if sorted(seen) != sorted(staf):
        out.append("tata_letak harus memuat setiap staf tepat sekali")
    return out


def staf_label(office, sid):
    s = office["staf"].get(sid)
    return s["nama"] if s else sid


def spesialis_block(office):
    lines = []
    for sid in office["spesialis"]:
        s = office["staf"][sid]
        lines.append("- `%s`: %s (%s)" % (sid, s["nama"], s["keahlian"]))
    return "\n".join(lines)


def konteks_block(office):
    """Bagian paket yang menjelaskan kantor: bidang, hierarki bukti, metode khas, etika."""
    lines = ["**Kantor:** %s. Bidang: %s." % (office["nama"], office["bidang"]), "", "**Hierarki bukti kantor ini (kuat → lemah):**"]
    lines += ["%d. %s" % (i + 1, x) for i, x in enumerate(office["standar_bukti"])]
    lines += ["", "**Metode yang lazim di bidang ini:** " + "; ".join(office["metode"]) + ".",
              "", "**Etika:** " + "; ".join(office["etika"]) + "."]
    return "\n".join(lines)
