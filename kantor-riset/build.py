#!/usr/bin/env python3
"""Susun skill Kantor Riset dari sumber bersama.

    python3 kantor-riset/build.py            # tulis .claude/skills/kantor-riset-<id>/ untuk setiap kantor
    python3 kantor-riset/build.py --check    # periksa bahwa skill yang ada sama persis dengan hasil susun (untuk CI)

Sumber:
  kantor-riset/shared/scripts, templates      mesin dan template paket (sama untuk semua kantor)
  kantor-riset/SKILL.template.md, README.template.md
  kantor-riset/offices/<id>/office.json       staf, peran, hierarki bukti, metode, etika; references/ opsional
  .claude/skills/argument-battle-royale/assets/gobyet
                                              sprite Gobyet (disalin dari repo Gobyet); hanya karakter dan state staf kantor
Skill hasil susun jangan diedit langsung: ubah sumbernya lalu jalankan build lagi.
"""

import filecmp
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SKILLS = os.path.join(ROOT, ".claude", "skills")
GOBYET = os.path.join(SKILLS, "argument-battle-royale", "assets", "gobyet")
SKIP = {"__pycache__"}
sys.path.insert(0, os.path.join(HERE, "shared", "scripts"))

from kr import config as C  # noqa: E402
from kr import office as O  # noqa: E402


def offices():
    base = os.path.join(HERE, "offices")
    return sorted(d for d in os.listdir(base) if os.path.isfile(os.path.join(base, d, "office.json")))


def copytree(src, dst):
    for dirpath, dirnames, filenames in os.walk(src):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP)
        rel = os.path.relpath(dirpath, src)
        os.makedirs(os.path.join(dst, rel), exist_ok=True)
        for name in sorted(filenames):
            if not name.endswith(".pyc"):
                shutil.copyfile(os.path.join(dirpath, name), os.path.join(dst, rel, name))


def fill(text, mapping):
    for k, v in mapping.items():
        text = text.replace("{{%s}}" % k, v)
    if "{{" in text:
        raise SystemExit("placeholder belum terisi: " + text[text.index("{{"):text.index("{{") + 40])
    return text


def staf_table(office):
    rows = ["| Staf | Gobyet | Keahlian | Tugas |", "|---|---|---|---|"]
    peran = {}
    for tahap, sid in office["peran"].items():
        peran.setdefault(sid, []).append(C.TAHAP_LABEL[tahap].lower())
    for row in office["tata_letak"]:
        for sid in row:
            s = office["staf"][sid]
            tugas = peran.get(sid, [])
            if sid in office["spesialis"]:
                tugas = tugas + ["cari sumber dan analisis sub-pertanyaan"]
            rows.append("| %s (`%s`) | %s | %s | %s |" % (s["nama"], sid, s["char"], s["keahlian"], ", ".join(tugas)))
    return "\n".join(rows)


def mapping(office, other):
    return {
        "NAME": "kantor-riset-%s" % office["id"],
        "NAMA": office["nama"],
        "BIDANG": office["bidang"],
        "SLOGAN": office.get("slogan", ""),
        "STAF_TABEL": staf_table(office),
        "CONTOH": "\n".join("- %s" % c for c in office.get("contoh_permintaan", [])),
        "CONTOH_1": office.get("contoh_permintaan", ["..."])[0],
        "BUKTI": "\n".join("%d. %s" % (i + 1, b) for i, b in enumerate(office["standar_bukti"])),
        "KANTOR_LAIN": "kantor-riset-%s" % other["id"],
        "KANTOR_LAIN_NAMA": other["nama"],
        "KANTOR_LAIN_BIDANG": other["bidang"],
    }


def gobyet_subset(office, dest):
    reg_path = os.path.join(GOBYET, "registry.json")
    if not os.path.exists(reg_path):
        print("peringatan: aset Gobyet tidak ada di %s; halaman kantor memakai figur pengganti" % GOBYET)
        return
    with open(reg_path, encoding="utf-8") as fh:
        reg = json.load(fh)
    chars = {c["id"]: c for c in reg["characters"]}
    out = {"format": "kantor-riset-gobyet/1", "canvas": reg["canvas"], "anchor": reg["anchor"], "source": reg.get("source"), "chars": {}}
    for sid in sorted(office["staf"]):
        s = office["staf"][sid]
        c = chars.get(s["char"])
        if not c:
            raise SystemExit("karakter Gobyet %s (staf %s) tidak ada di registry arena" % (s["char"], sid))
        if s["char"] in out["chars"]:
            continue
        want = {"idle": c["core"].get("idle", "idle"), "kerja": s["kerja"], "victory": c["core"].get("victory", "victory"),
                "defeat": c["core"].get("defeat", "defeat")}
        states = {}
        for name in sorted(set(want.values())):
            st = c["states"].get(name)
            if not st:
                if name in (want["idle"], want["kerja"]):
                    raise SystemExit("state %s untuk %s tidak ada di registry arena" % (name, s["char"]))
                continue
            rel = "sheets/%s/%s.png" % (s["char"], name)
            os.makedirs(os.path.join(dest, "sheets", s["char"]), exist_ok=True)
            shutil.copyfile(os.path.join(GOBYET, st["sheet"]), os.path.join(dest, rel))
            states[name] = {"n": st["frames"], "ms": st["ms"], "loop": st["loop"], "label": st.get("label", ""), "sheet": rel}
        out["chars"][s["char"]] = {"name": c["name"], "victory": want["victory"], "defeat": want["defeat"], "states": states}
    with open(os.path.join(dest, "kantor.json"), "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
        fh.write("\n")
    with open(os.path.join(dest, "README.md"), "w", encoding="utf-8") as fh:
        fh.write("# Sprite Gobyet untuk %s\n\nDisalin oleh `kantor-riset/build.py` dari `.claude/skills/argument-battle-royale/assets/gobyet/` "
                 "(sumber: repo Gobyet, commit %s). Hanya karakter staf kantor ini dan state idle, kerja, menang, kalah. "
                 "Jangan edit di sini.\n" % (office["nama"], (reg.get("source") or {}).get("commit", "?")))


def build_one(office_id, target_root):
    base = os.path.join(HERE, "offices", office_id)
    office = O.load(os.path.join(base, "office.json"))
    others = [o for o in offices() if o != office_id]
    other = O.load(os.path.join(HERE, "offices", others[0], "office.json")) if others else office
    dest = os.path.join(target_root, "kantor-riset-%s" % office_id)
    if os.path.isdir(dest):
        shutil.rmtree(dest)
    os.makedirs(dest)
    copytree(os.path.join(HERE, "shared", "scripts"), os.path.join(dest, "scripts"))
    copytree(os.path.join(HERE, "shared", "templates"), os.path.join(dest, "templates"))
    copytree(os.path.join(HERE, "shared", "references"), os.path.join(dest, "references"))
    if os.path.isdir(os.path.join(base, "references")):
        copytree(os.path.join(base, "references"), os.path.join(dest, "references"))
    shutil.copyfile(os.path.join(base, "office.json"), os.path.join(dest, "office.json"))
    m = mapping(office, other)
    for name in ("SKILL", "README"):
        with open(os.path.join(HERE, "%s.template.md" % name), encoding="utf-8") as fh:
            text = fill(fh.read(), m)
        with open(os.path.join(dest, "%s.md" % name), "w", encoding="utf-8") as fh:
            fh.write(text)
    gobyet_subset(office, os.path.join(dest, "assets", "gobyet"))
    return dest


def same_tree(a, b):
    diffs = []
    for dirpath, dirnames, filenames in os.walk(a):
        dirnames[:] = [d for d in dirnames if d not in SKIP]
        for name in filenames:
            if name.endswith(".pyc"):
                continue
            pa = os.path.join(dirpath, name)
            pb = os.path.join(b, os.path.relpath(pa, a))
            if not os.path.exists(pb) or not filecmp.cmp(pa, pb, shallow=False):
                diffs.append(os.path.relpath(pa, a))
    for dirpath, dirnames, filenames in os.walk(b):
        dirnames[:] = [d for d in dirnames if d not in SKIP]
        for name in filenames:
            if not name.endswith(".pyc") and not os.path.exists(os.path.join(a, os.path.relpath(os.path.join(dirpath, name), b))):
                diffs.append(os.path.relpath(os.path.join(dirpath, name), b) + " (tidak ada di hasil susun)")
    return diffs


def main(argv):
    if "--check" in argv:
        tmp = tempfile.mkdtemp(prefix="kantor-build-")
        try:
            bad = 0
            for oid in offices():
                built = build_one(oid, tmp)
                have = os.path.join(SKILLS, os.path.basename(built))
                diffs = same_tree(built, have) if os.path.isdir(have) else ["(skill belum disusun)"]
                if diffs:
                    bad += 1
                    print("BEDA %s: %s" % (os.path.basename(built), ", ".join(diffs[:10])))
                else:
                    print("SAMA %s" % os.path.basename(built))
            if bad:
                print("Jalankan: python3 kantor-riset/build.py")
                sys.exit(1)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        return
    for oid in offices():
        dest = build_one(oid, SKILLS)
        n = sum(len(f) for _, _, f in os.walk(dest))
        print("disusun %s (%d berkas)" % (os.path.relpath(dest, ROOT), n))


if __name__ == "__main__":
    main(sys.argv[1:])
