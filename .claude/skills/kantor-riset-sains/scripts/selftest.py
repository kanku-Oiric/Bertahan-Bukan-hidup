#!/usr/bin/env python3
"""Uji mesin Kantor Riset end-to-end dengan agen sintetis (tanpa LLM, tanpa web).

    python3 scripts/selftest.py

Menjalankan keempat jenis pekerjaan (laporan, tinjauan, desain, analisis) dan mode tanpa web lewat CLI kantor.py,
dengan agen sintetis yang menulis output valid, lalu memeriksa: laporan terbentuk, verify lulus, deduplikasi sumber,
sumber yang tidak cocok dikeluarkan, putaran review-revisi, ukuran sampel, statistik, sitasi palsu dan angka tak terlacak
ditolak, paket yang ditinggalkan memicu fallback atau blokir, retry, deteksi pemalsuan, halaman kantor, dan pembaca XLSX.
"""

import csv
import json
import math
import os
import random
import shutil
import statistics
import subprocess
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from kr import config as C  # noqa: E402
from kr import office as O  # noqa: E402
from kr import stats as ST  # noqa: E402
from kr.util import read_json  # noqa: E402

KANTOR = os.path.join(HERE, "kantor.py")
OFFICE = O.load()
PASSED = []


def sh(*args, ok=True):
    p = subprocess.run([sys.executable, KANTOR] + list(args), capture_output=True, text=True)
    if ok and p.returncode != 0:
        raise AssertionError("kantor.py %s gagal (%d): %s %s" % (" ".join(args[:2]), p.returncode, p.stdout[-800:], p.stderr[-800:]))
    return p


def js(*args):
    return json.loads(sh(*args).stdout)


def check(name, cond, detail=""):
    if not cond:
        raise AssertionError("GAGAL: %s %s" % (name, detail))
    PASSED.append(name)


# ------------------------------------------------------------------ agen sintetis
def filler(n_words, tag):
    base = ("Bagian ini menjelaskan temuan %s secara runtut dengan bahasa yang jelas bagi pembaca umum dan peneliti "
            "serta menimbang kekuatan bukti yang tersedia tanpa melebih-lebihkan kesimpulan ") % tag
    words = base.split()
    return " ".join(words[i % len(words)] for i in range(n_words)) + "."


def ids_of(payload):
    return [s["id"] for s in payload.get("sumber") or []]


def draft(payload, cfg, revise=None):
    allowed = ids_of(payload)
    need = C.min_cites(cfg)
    lo = C.KEDALAMAN[cfg["kedalaman"]]["kata"][0]
    per = max(60, lo // 3)
    cites = allowed[:max(need, min(3, len(allowed)))] if allowed else []
    def cite(i):
        return (" [%s]" % cites[i % len(cites)]) if cites else ""
    bagian = [{"judul": "Bagian %d" % (i + 1), "isi": filler(per, "uji %d" % (i + 1)) + cite(i) + " " + filler(20, "lanjutan") + cite(i + 1)} for i in range(4)]
    for i, c in enumerate(cites):
        bagian[i % 4]["isi"] += " Temuan tambahan didukung sumber [%s]." % c
    out = {"judul": "Laporan uji kantor", "ringkasan_eksekutif": filler(60, "ringkasan") + cite(0), "bagian": bagian,
           "keterbatasan": ["Keterbatasan uji pertama yang cukup panjang.", "Keterbatasan uji kedua."], "kesimpulan": filler(40, "kesimpulan") + cite(1)}
    if revise is not None:
        out["tanggapan"] = [{"id": m["id"], "status": "diperbaiki", "penjelasan": "Sudah diperbaiki di bagian terkait."}
                            for m in revise["masalah"] if m["tingkat"] in ("kritis", "mayor")]
    return out


def synth(ptype, payload, cfg, state):
    """Output valid untuk satu paket (tanpa header)."""
    spes = OFFICE["spesialis"]
    if ptype == "brief":
        n = 1 if cfg["jenis"] == "analisis" else C.KEDALAMAN[cfg["kedalaman"]]["sub"][0]
        out = {"judul": "Judul riset uji", "pertanyaan_riset": "Bagaimana pertanyaan riset uji ini dijawab dengan bukti?", "lingkup": "Lingkup uji.",
               "di_luar_lingkup": ["hal di luar uji"], "istilah_kunci": [{"istilah": "uji", "definisi": "definisi kerja uji"}],
               "sub_pertanyaan": [{"id": "Q%d" % (i + 1), "teks": "Sub-pertanyaan uji nomor %d" % (i + 1), "spesialis": spes[i % len(spes)],
                                   "kata_kunci": ["uji", "kata%d" % i]} for i in range(n)],
               "kriteria_sumber": "Sumber uji sejak 2010.", "catatan_etika": ""}
        if cfg["jenis"] == "analisis":
            cols = payload["profil_data"]["kolom"]
            num = [c["nama"] for c in cols if c["tipe"] == "numerik" and c["nama"] != "id"]
            cat = [c["nama"] for c in cols if c["tipe"] == "kategorik"]
            out["rencana_analisis"] = [
                {"id": "A1", "jenis": "deskriptif", "variabel": num[:3], "kelompok": None, "alasan": "gambaran umum"},
                {"id": "A2", "jenis": "frekuensi", "variabel": cat[:2], "kelompok": None, "alasan": "komposisi"},
                {"id": "A3", "jenis": "korelasi", "variabel": num[1:3], "kelompok": None, "alasan": "hubungan"},
                {"id": "A4", "jenis": "beda_rerata", "variabel": [num[2]], "kelompok": cat[0], "alasan": "beda kelompok"},
                {"id": "A5", "jenis": "beda_rerata", "variabel": [num[2]], "kelompok": cat[1], "alasan": "beda tiga kelompok"},
                {"id": "A6", "jenis": "tabulasi_silang", "variabel": [cat[0], cat[2]], "kelompok": None, "alasan": "asosiasi"},
                {"id": "A7", "jenis": "regresi", "variabel": [num[2], num[1], num[0]], "kelompok": None, "alasan": "prediktor"}]
        return out
    if ptype == "cari":
        sub = payload["sub_pertanyaan"]["id"]
        rows = []
        for i in range(payload["sumber_min"]):
            url = "https://contoh.test/bersama/1" if (i == 0 and sub == "Q2") else "https://contoh.test/%s/%d" % (sub, i)
            rows.append({"judul": "Studi uji %s nomor %d" % (sub, i), "penulis": "Peneliti Uji", "tahun": 2015 + i, "penerbit": "Jurnal Uji",
                         "jenis": list(C.JENIS_SUMBER)[i % 5], "url": url if sub != "Q1" or i else "https://contoh.test/bersama/1", "doi": None,
                         "temuan": [{"klaim": "Klaim uji %s-%d" % (sub, i), "kutipan": "kutipan kata per kata %s %d" % (sub, i), "lokasi": "hlm. %d" % (i + 1)},
                                    {"klaim": "Klaim kedua %s-%d" % (sub, i), "kutipan": "kutipan kedua %s %d" % (sub, i), "lokasi": "tabel 1"}],
                         "metode": "survei uji", "relevansi": "relevan untuk uji", "catatan_kualitas": "kualitas uji", "diakses": True})
        return {"sumber": rows, "kueri": ["kueri uji"], "kesenjangan": "tidak ada"}
    if ptype == "cek":
        hasil = []
        for pos, s in enumerate(payload["sumber"]):
            n = len(s["temuan"])
            k = int(s["id"][1:])
            if k % 7 == 3:
                hasil.append({"id": s["id"], "status": "sebagian", "dibuka": True, "temuan": [{"indeks": i, "cocok": i != 0} for i in range(n)], "catatan": "temuan pertama tidak ada"})
            elif k % 7 == 5:
                hasil.append({"id": s["id"], "status": "tidak_cocok", "dibuka": True, "temuan": [{"indeks": i, "cocok": False} for i in range(n)], "catatan": "isi berbeda"})
            elif k % 7 == 6:
                hasil.append({"id": s["id"], "status": "tidak_dapat_diakses", "dibuka": False, "temuan": [], "catatan": "paywall"})
            else:
                hasil.append({"id": s["id"], "status": "terverifikasi", "dibuka": True, "temuan": [{"indeks": i, "cocok": True} for i in range(n)], "catatan": ""})
        return {"hasil": hasil}
    allowed = ids_of(payload)
    a0, a1 = (allowed + allowed + [None, None])[:2]
    c0 = " [%s]" % a0 if a0 else ""
    if ptype == "analisis":
        return {"jawaban": [{"sub": t["id"], "ringkasan": "Ringkasan jawaban uji untuk %s.%s" % (t["id"], c0),
                             "poin": [{"teks": "Poin uji pertama%s" % c0, "sumber": [a0] if a0 else [], "kekuatan": "sedang"},
                                      {"teks": "Poin uji kedua%s" % ((" [%s]" % a1) if a1 else ""), "sumber": [a1] if a1 else [], "kekuatan": "lemah"}],
                             "ketidakpastian": "Masih ada ketidakpastian."} for t in payload["tugas"]], "catatan_lintas": ""}
    if ptype == "peta":
        return {"tema": [{"nama": "Tema %d" % i, "ringkasan": "Ringkasan tema uji %d [%s]" % (i, a0), "sumber": [a0, a1]} for i in (1, 2)],
                "konsensus": [{"teks": "Konsensus uji [%s, %s]" % (a0, a1), "sumber": [a0, a1]}],
                "perdebatan": [{"isu": "Isu uji", "posisi": [{"pandangan": "Pandangan A", "sumber": [a0]}, {"pandangan": "Pandangan B", "sumber": [a1]}]}],
                "studi": [{"sumber": a0, "desain": "survei", "sampel": "n = 100", "temuan_utama": "temuan uji"}], "kesenjangan": ["Celah uji pertama"]}
    if ptype == "desain":
        return {"tujuan": "Tujuan penelitian uji yang jelas.", "pendekatan": "kuantitatif", "desain": "eksperimen acak dua kelompok",
                "hipotesis": [{"id": "H1", "teks": "Perlakuan menaikkan skor hasil.", "arah": "positif"}],
                "variabel": [{"nama": "perlakuan", "peran": "independen", "definisi_operasional": "kelompok perlakuan atau kontrol", "skala": "nominal"},
                             {"nama": "skor", "peran": "dependen", "definisi_operasional": "skor tes baku", "skala": "interval"}],
                "populasi": "Populasi uji.", "teknik_sampel": "acak sederhana",
                "ukuran_sampel": {"uji": "beda_dua_rerata", "effect_size": 0.5, "p1": None, "p2": None, "margin": None, "populasi_n": None,
                                  "alpha": 0.05, "power": 0.8, "atrisi": 0.1, "alasan": "Efek sedang dari studi sebelumnya%s" % c0},
                "instrumen": [{"nama": "Tes baku", "mengukur": "skor", "sumber": [a0] if a0 else [], "catatan": ""}],
                "prosedur": ["Rekrut peserta.", "Acak ke kelompok."], "rencana_analisis": ["Uji t Welch."],
                "ancaman_validitas": [{"ancaman": "atrisi berbeda", "mitigasi": "analisis intention-to-treat"}], "etika": ["Persetujuan peserta."],
                "jadwal": [{"tahap": "Pengumpulan data", "durasi": "3 bulan"}]}
    if ptype == "tafsir":
        temuan = []
        for r in payload["hasil"]:
            h = r["hasil"]
            note = "Hasil dihitung mesin."
            if r["jenis"] == "korelasi" and isinstance(h, list) and h and h[0].get("r") is not None:
                note = "Korelasi r = %s." % ("%.2f" % h[0]["r"]).replace(".", ",")
            temuan.append({"analisis": r["id"], "ringkasan": note, "makna": "Makna substantif uji.", "keterbatasan": "Data potong-lintang."})
        return {"temuan": temuan, "kesimpulan": "Kesimpulan uji dari data yang dihitung.", "saran_lanjutan": ["Tambah data panel."]}
    if ptype == "tulis":
        return draft(payload, cfg)
    if ptype == "revisi":
        return draft(payload, cfg, revise=payload["review"])
    if ptype == "review":
        rnd = state.setdefault("review", 0) + 1
        state["review"] = rnd
        if rnd == 1:
            return {"skor": {k: 3 for k in C.KRITERIA_REVIEW}, "masalah": [{"id": "M1", "lokasi": "Bagian 1", "masalah": "Klaim terlalu kuat.", "tingkat": "mayor", "saran": "Perlunak."},
                                                                         {"id": "M2", "lokasi": "Bagian 2", "masalah": "Kalimat panjang.", "tingkat": "minor", "saran": "Pecah."}],
                    "keputusan_pengulas": "revisi", "catatan": "Perlu revisi kecil pada kekuatan klaim."}
        return {"skor": {k: 4 for k in C.KRITERIA_REVIEW}, "masalah": [{"id": "M1", "lokasi": "Bagian 3", "masalah": "Istilah belum konsisten.", "tingkat": "minor", "saran": "Seragamkan."}],
                "keputusan_pengulas": "terima", "catatan": "Draf sudah layak setelah revisi."}
    raise AssertionError("paket tak dikenal: %s" % ptype)


def work(run_dir, packets, cfg, state, override=None):
    for p in packets:
        meta = read_json(os.path.join(run_dir, "packets", p["id"], "meta.json"))
        rec, payload = meta["record"], meta["payload"]
        out = (override or {}).get(rec["type"], lambda *_: None)(payload, cfg, state)
        if out is None:
            out = synth(rec["type"], payload, cfg, state)
        out = dict({"packet_id": rec["id"], "input_hash": rec["input_hash"]}, **out)
        with open(p["output_path"], "w", encoding="utf-8") as fh:
            json.dump(out, fh, ensure_ascii=False)


def drive(run_dir, cfg, state=None, override=None, limit=60, stop_on_block=True):
    state = {} if state is None else state
    for _ in range(limit):
        res = js("next", "--run", run_dir)
        if res["action"] == "done":
            return res
        if res["action"] == "blocked":
            if stop_on_block:
                return res
            raise AssertionError("terblokir: %s" % res["blocked"])
        work(run_dir, res["packets"], cfg, state, override)
    raise AssertionError("run tidak selesai dalam %d langkah" % limit)


def start(tmp, name, permintaan, *kv):
    out = js("init", permintaan, "output_dir=%s" % os.path.join(tmp, name), *kv)
    run_dir = out["run_dir"]
    return run_dir, read_json(os.path.join(run_dir, "state.json"))["config"]


# ------------------------------------------------------------------ data uji
def make_csv(path):
    rnd = random.Random(7)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "usia", "jam_medsos", "skor_cemas", "gender", "kota", "status"])
        for i in range(60):
            jam = round(rnd.uniform(0.5, 8), 1)
            cemas = round(20 + 2.5 * jam + rnd.gauss(0, 3), 1)
            w.writerow([i + 1, rnd.randint(13, 19), str(jam).replace(".", ","), cemas, rnd.choice(["L", "P"]),
                        ["A", "B", "C"][i % 3], "ya" if cemas > 32 else ("tidak" if i % 4 else "")])


def make_xlsx(path):
    shared = ["nama", "nilai", "ali", "budi"]
    ss = '<?xml version="1.0" encoding="UTF-8"?><sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">' + \
         "".join("<si><t>%s</t></si>" % s for s in shared) + "</sst>"
    sheet = ('<?xml version="1.0" encoding="UTF-8"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
             '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row>'
             '<row r="2"><c r="A2" t="s"><v>2</v></c><c r="B2"><v>3.5</v></c></row>'
             '<row r="3"><c r="A3" t="s"><v>3</v></c><c r="B3"><v>4.5</v></c></row>'
             '<row r="4"><c r="A4" t="inlineStr"><is><t>citra</t></is></c><c r="B4"><v>7</v></c></row></sheetData></worksheet>')
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("xl/sharedStrings.xml", ss)
        z.writestr("xl/worksheets/sheet1.xml", sheet)


# ------------------------------------------------------------------ skenario
def test_stats():
    check("p t", abs(ST.p_t(2.0, 10) - 0.073388) < 1e-5)
    check("p chi2", abs(ST.p_chi2(3.841, 1) - 0.05) < 1e-4)
    check("p F", abs(ST.p_f(3.0, 3, 20) - 0.054859) < 1e-5)
    check("ukuran sampel d=0,5", ST.sample_size({"uji": "beda_dua_rerata", "effect_size": 0.5})["per_kelompok"] == 64)
    check("ukuran sampel r=0,3", ST.sample_size({"uji": "korelasi", "effect_size": 0.3})["total"] == 85)
    check("ukuran sampel proporsi", ST.sample_size({"uji": "proporsi_satu", "p1": 0.5, "margin": 0.05})["total"] == 385)
    check("ukuran sampel atrisi", ST.sample_size({"uji": "korelasi", "effect_size": 0.3, "atrisi": 0.15})["total_dengan_atrisi"] == 100)
    check("ukuran sampel galat", "galat" in ST.sample_size({"uji": "korelasi", "effect_size": 1.5}))
    check("angka tak terlacak", ST.untraced_numbers("r = 0,43 dan p = 0,05 serta 12,345", {0.4321} | ST.STANDARD_NUMBERS) == ["12,345"])


def test_xlsx(tmp):
    path = os.path.join(tmp, "uji.xlsx")
    make_xlsx(path)
    head, rows = ST.read_table(path)
    check("xlsx judul", head == ["nama", "nilai"], head)
    check("xlsx baris", rows == [["ali", "3.5"], ["budi", "4.5"], ["citra", "7"]], rows)


def test_laporan(tmp):
    run, cfg = start(tmp, "laporan", "Apa dampak media sosial terhadap kesehatan mental remaja?", "kedalaman=standar")
    res = drive(run, cfg, stop_on_block=False)
    check("laporan selesai", res["action"] == "done")
    rows = read_json(os.path.join(run, "sources.json"))
    urls = [s["url"] for s in rows]
    check("dedup sumber", urls.count("https://contoh.test/bersama/1") == 1)
    shared = next(s for s in rows if s["url"] == "https://contoh.test/bersama/1")
    check("dedup gabung asal", sorted(shared["sub"]) == ["Q1", "Q2"], shared["sub"])
    st = {s["id"]: s["status"] for s in rows}
    check("status cek", "tidak_cocok" in st.values() and "sebagian" in st.values() and "tidak_dapat_diakses" in st.values(), st)
    rep = read_json(os.path.join(run, "report.json"))
    excluded = [k for k, v in st.items() if v == "tidak_cocok"]
    check("sumber tidak cocok tidak dikutip", not set(excluded) & set(rep["audit_sitasi"]["dikutip"]))
    check("dua putaran review", len(rep["review"]) == 2 and rep["review"][-1]["rerata"] == 4.0, rep["review"])
    state = read_json(os.path.join(run, "state.json"))
    check("satu revisi", state["revisi_done"] == 1)
    md = open(os.path.join(run, "report.md"), encoding="utf-8").read()
    check("laporan punya daftar sumber", "## Daftar sumber" in md and "Dikeluarkan setelah pemeriksaan" in md)
    check("peringatan belum terverifikasi", any("belum terverifikasi" in w for w in rep["peringatan"]) == bool(rep["audit_sitasi"]["belum_terverifikasi"]))
    v = js("verify", "--run", run)
    check("verify laporan", v["ok"], v)
    html = open(os.path.join(run, C.PAGE_FILE), encoding="utf-8").read()
    check("halaman kantor", '"kantor":"%s"' % OFFICE["id"] in html and '"done":true' in html and "__KR_DATA__" not in html)
    live = read_json(os.path.join(run, C.LIVE_FILE))
    check("dokumen live", live["done"] and len(json.dumps(live).encode()) < C.LIVE_LIMIT)
    out = js("live", "--run", run, "--url", "https://claude.ai/artifact/contoh")
    frag = open(out["artifact_page"], encoding="utf-8").read()
    check("halaman artifact tanpa kerangka", "<!doctype" not in frag.lower() and "<body" not in frag.lower() and "kr-data" in frag)
    # pemalsuan: ubah output paket dan laporan
    done = [p for p in state["packets"].values() if p["status"] == "done"]
    victim = os.path.join(run, "packets", done[0]["id"], "output.json")
    keep = open(victim, encoding="utf-8").read()
    open(victim, "w", encoding="utf-8").write(keep.replace("Judul", "Judul palsu", 1) + " ")
    check("deteksi output diubah", sh("verify", "--run", run, ok=False).returncode == 1)
    open(victim, "w", encoding="utf-8").write(keep)
    with open(os.path.join(run, "report.md"), "a", encoding="utf-8") as fh:
        fh.write("\nKlaim sisipan.\n")
    check("deteksi laporan diubah", sh("verify", "--run", run, ok=False).returncode == 1)
    sh("report", "--run", run)
    check("verify setelah bangun ulang", js("verify", "--run", run)["ok"])
    return run


def test_tinjauan(tmp):
    run, cfg = start(tmp, "tinjauan", "Tinjau literatur tentang topik uji tinjauan", "jenis=tinjauan", "kedalaman=ringkas")
    res = drive(run, cfg, stop_on_block=False)
    check("tinjauan selesai", res["action"] == "done")
    check("verify tinjauan", js("verify", "--run", run)["ok"])


def test_desain(tmp):
    run, cfg = start(tmp, "desain", "Rancang penelitian uji tentang perlakuan dan skor", "jenis=desain", "kedalaman=ringkas")
    res = drive(run, cfg, stop_on_block=False)
    check("desain selesai", res["action"] == "done")
    ss = read_json(os.path.join(run, "ukuran_sampel.json"))
    check("ukuran sampel desain", ss["per_kelompok"] == 64 and ss["per_kelompok_dengan_atrisi"] == 72 and ss["total_dengan_atrisi"] == 144, ss)
    md = open(os.path.join(run, "report.md"), encoding="utf-8").read()
    check("tabel desain di laporan", "Ringkasan desain" in md and "| n total | 128 |" in md)


def test_analisis(tmp):
    data = os.path.join(tmp, "survei.csv")
    make_csv(data)
    run, cfg = start(tmp, "analisis", "Apakah jam media sosial berhubungan dengan skor kecemasan?", "data=%s" % data, "kedalaman=ringkas")
    check("jenis otomatis analisis", cfg["jenis"] == "analisis")
    # angka karangan di tafsir harus ditolak, lalu versi benar diterima
    tries = {"n": 0}

    def bad_tafsir(payload, cfg, state):
        tries["n"] += 1
        if tries["n"] == 1:
            out = synth("tafsir", payload, cfg, state)
            out["kesimpulan"] = "Korelasinya kuat sekali, r = 0,9876, jadi pasti sebab-akibat."
            return out
        return None
    res = drive(run, cfg, override={"tafsir": bad_tafsir}, stop_on_block=False)
    check("analisis selesai", res["action"] == "done")
    state = read_json(os.path.join(run, "state.json"))
    tafsir = [p for p in state["packets"].values() if p["type"] == "tafsir"][0]
    check("angka karangan ditolak", tafsir["attempts"] == 1 and os.path.exists(os.path.join(run, "packets", tafsir["id"], "output.rejected.1.json")))
    h = read_json(os.path.join(run, "hasil_analisis.json"))
    by = {r["id"]: r for r in h["hasil"]}
    table = ST.Table.load(data)
    xs, ys = table.num("jam_medsos"), table.num("skor_cemas")
    pairs = [(x, y) for x, y in zip(xs, ys) if x is not None and y is not None]
    ref = statistics.correlation([p[0] for p in pairs], [p[1] for p in pairs])
    got = [x for x in by["A3"]["hasil"] if x["x"] == "jam_medsos"][0]["r"]
    check("korelasi cocok dengan statistics", abs(ref - got) < 1e-4, (ref, got))
    check("koma desimal dibaca", table.types["jam_medsos"] == "numerik")
    check("welch dua kelompok", by["A4"]["hasil"]["uji"] == "Welch t")
    check("anova tiga kelompok", by["A5"]["hasil"]["uji"] == "ANOVA satu arah")
    check("tabulasi silang", by["A6"]["hasil"]["df"] == 1)
    reg = by["A7"]["hasil"]
    check("regresi", reg["df1"] == 2 and 0 <= reg["r2"] <= 1 and abs(reg["koefisien"][1]["b"] - 2.5) < 0.6, reg)
    check("grafik svg", len(h["grafik"]) >= 5 and all(os.path.exists(os.path.join(run, g["berkas"])) for g in h["grafik"]))
    md = open(os.path.join(run, "report.md"), encoding="utf-8").read()
    check("hasil hitung di laporan", "Hasil hitung (disusun mesin" in md and "ANOVA satu arah" in md)
    packets_text = "".join(open(os.path.join(run, "packets", p, "packet.md"), encoding="utf-8").read() for p in state["packets"])
    check("data mentah tidak dikirim ke agen", "20,6" not in packets_text and ",".join(open(data).read().splitlines()[1].split(",")[:3]) not in packets_text)
    check("verify analisis + data", js("verify", "--run", run)["ok"])


def test_internal_dan_tolak(tmp):
    run, cfg = start(tmp, "internal", "Pertanyaan uji tanpa web tentang perilaku", "bukti=internal", "kedalaman=ringkas")
    state = {}
    res = js("next", "--run", run)
    work(run, res["packets"], cfg, state)
    res = js("next", "--run", run)
    check("internal melewati cari", res["phase"] == "analisis", res["phase"])
    # sitasi di mode internal ditolak oleh check
    p = res["packets"][0]
    meta = read_json(os.path.join(run, "packets", p["id"], "meta.json"))
    out = dict({"packet_id": p["id"], "input_hash": meta["record"]["input_hash"]}, **synth("analisis", meta["payload"], cfg, state))
    out["jawaban"][0]["ringkasan"] += " [S1]"
    json.dump(out, open(p["output_path"], "w", encoding="utf-8"))
    chk = sh("check", "--run", run, "--packet", p["id"], ok=False)
    check("sitasi di mode internal ditolak", chk.returncode == 1 and "mode internal" in chk.stdout, chk.stdout)
    os.remove(p["output_path"])
    res = drive(run, cfg, state=state, stop_on_block=False)
    check("internal selesai", res["action"] == "done")
    rep = read_json(os.path.join(run, "report.json"))
    check("peringatan mode internal", any("Mode bukti internal" in w for w in rep["peringatan"]))


def test_blokir_dan_retry(tmp):
    run, cfg = start(tmp, "blokir", "Pertanyaan uji yang briefnya gagal", "kedalaman=ringkas")
    res = js("next", "--run", run)
    pid = res["packets"][0]["id"]
    for _ in range(3):
        with open(res["packets"][0]["output_path"], "w") as fh:
            fh.write("{bukan json")
        res = js("next", "--run", run)
    check("brief gagal 3x diblokir", res["action"] == "blocked" and "brief" in res["blocked"]["reason"], res)
    r = js("retry", "--run", run)
    check("retry membuka paket", r["reopened"] == [pid])
    res = drive(run, cfg, stop_on_block=False)
    check("selesai setelah retry", res["action"] == "done")
    # paket cari ditinggalkan → fallback tercatat
    run2, cfg2 = start(tmp, "abandon", "Pertanyaan uji dengan pencarian yang ditinggalkan", "kedalaman=ringkas")
    res = js("next", "--run", run2)
    work(run2, res["packets"], cfg2, {})
    res = js("next", "--run", run2)
    cari = [p for p in res["packets"] if p["type"] == "cari"]
    sh("abandon", "--run", run2, "--packet", cari[0]["id"], "--reason", "web tidak tersedia")
    work(run2, cari[1:], cfg2, {})
    res = drive(run2, cfg2, stop_on_block=False)
    rep = read_json(os.path.join(run2, "report.json"))
    check("fallback cari tercatat", any(f["code"] == "cari_sebagian" for f in rep["flags"]))
    # tanpa sumber sama sekali → blokir dengan petunjuk
    run3, cfg3 = start(tmp, "nosrc", "Pertanyaan uji tanpa sumber yang ditemukan", "kedalaman=ringkas")
    res = js("next", "--run", run3)
    work(run3, res["packets"], cfg3, {})
    res = js("next", "--run", run3)
    for p in res["packets"]:
        sh("abandon", "--run", run3, "--packet", p["id"], "--reason", "web tidak tersedia")
    res = js("next", "--run", run3)
    check("tanpa sumber diblokir", res["action"] == "blocked" and "bukti=internal" in res["blocked"]["hint"])


def test_page_demo(tmp):
    out = js("page", "--demo", "--out", os.path.join(tmp, "demo.html"))
    html = open(out["page"], encoding="utf-8").read()
    check("halaman contoh", '"demo":true' in html and "data:image/png;base64," in html, len(html))
    check("ukuran halaman", len(html.encode()) < 1500000, len(html))


def main():
    tmp = tempfile.mkdtemp(prefix="kantor-selftest-")
    try:
        test_stats()
        test_xlsx(tmp)
        test_laporan(tmp)
        test_tinjauan(tmp)
        test_desain(tmp)
        test_analisis(tmp)
        test_internal_dan_tolak(tmp)
        test_blokir_dan_retry(tmp)
        test_page_demo(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(json.dumps({"kantor": OFFICE["nama"], "lulus": len(PASSED)}, ensure_ascii=False))
    print("SEMUA UJI LULUS")


if __name__ == "__main__":
    main()
