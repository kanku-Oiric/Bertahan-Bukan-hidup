"""Pembuat paket kerja: satu packet.md mandiri + meta.json (payload yang di-hash) per tugas staf."""

import json
import os

from . import config as C
from . import office as O
from . import sources as SRC
from . import stats as ST

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TEMPLATE_DIR = os.path.join(SKILL_DIR, "templates")
SCRIPT_PATH = os.path.join(SKILL_DIR, "scripts", "kantor.py")
BAHASA = {"id": "Bahasa Indonesia", "en": "English"}

ANALISIS_SPEC = """
8. **`rencana_analisis`** (wajib untuk analisis data): 1–10 analisis yang menjawab pertanyaan riset dari kolom yang ada di `profil_data`. Setiap butir: `id` (A1, A2, ...), `jenis`, `variabel` (nama kolom persis), `kelompok` (hanya untuk `beda_rerata`), dan `alasan`. Jenis yang tersedia:
   - `deskriptif`: 1–10 kolom numerik (rerata, sd, median, kuartil, min, maks);
   - `frekuensi`: 1–10 kolom kategorik (jumlah dan persen);
   - `korelasi`: 2–6 kolom numerik (Pearson r untuk setiap pasangan, p, selang kepercayaan 95%);
   - `beda_rerata`: 1 kolom numerik + `kelompok` kategorik 2–10 kategori (Welch t untuk 2 kelompok, ANOVA satu arah untuk lebih);
   - `tabulasi_silang`: 2 kolom kategorik (chi-kuadrat, Cramér's V);
   - `regresi`: kolom numerik terikat lalu 1–5 prediktor numerik (OLS, koefisien, R²).
   Mesin yang menghitung; Anda hanya memilih. Jangan memakai kolom identitas (nama, nomor HP, alamat) sebagai variabel.
"""

BAGIAN_SARAN = {
    "laporan": "Pendahuluan dan pertanyaan; satu bagian per sub-pertanyaan atau tema; Sintesis (apa yang kita ketahui dan seberapa yakin); Implikasi atau rekomendasi.",
    "tinjauan": "Pendahuluan dan metode penelusuran (kueri, kriteria sumber); Tema-tema utama; Konsensus dan perdebatan; Ringkasan metode studi; Kesenjangan dan agenda riset.",
    "desain": "Latar belakang dan rumusan masalah (dengan literatur); Tujuan dan hipotesis; Metode (desain, populasi, sampel, instrumen, prosedur); Rencana analisis; Ancaman validitas; Etika; Jadwal. Tabel hipotesis, variabel, dan ukuran sampel disusun mesin; Anda menulis narasinya.",
    "analisis": "Pendahuluan dan pertanyaan; Data dan metode (sumber data, variabel, analisis yang dijalankan); Hasil (satu subbagian per analisis); Pembahasan; Rekomendasi.",
}


def _tpl(name):
    with open(os.path.join(TEMPLATE_DIR, name), "r", encoding="utf-8") as fh:
        return fh.read()


def _fill(text, mapping):
    for key, value in mapping.items():
        text = text.replace("{{%s}}" % key, str(value))
    return text


def _check_cmd(run, pid):
    return 'python3 "%s" check --run "%s" --packet %s' % (SCRIPT_PATH, run.dir, pid)


def brief_compact(brief):
    if not brief:
        return None
    keys = ("judul", "pertanyaan_riset", "lingkup", "di_luar_lingkup", "istilah_kunci", "kriteria_sumber", "catatan_etika")
    return {k: brief.get(k) for k in keys}


def register(run, office, ptype, stage, staf, title, body, payload, example, extra=None):
    cfg = run.cfg
    s = office["staf"][staf]
    text = _tpl("_header.md") + _tpl(body) + _tpl("_footer.md")
    example = dict({"packet_id": "{{PACKET_ID}}", "input_hash": "{{INPUT_HASH}}"}, **example)
    mapping = {
        "PACKET_TITLE": title,
        "STAF_NAMA": s["nama"],
        "STAF_KEAHLIAN": s["keahlian"],
        "KANTOR": office["nama"],
        "PERMINTAAN": cfg["permintaan"].replace('"', "'"),
        "JENIS_LABEL": C.JENIS[cfg["jenis"]],
        "JENIS_LABEL_KECIL": C.JENIS[cfg["jenis"]].lower(),
        "TAHAP_LABEL": C.TAHAP_LABEL.get(stage, stage),
        "BAHASA": BAHASA.get(cfg["bahasa"], cfg["bahasa"]),
        "KONTEKS_KANTOR": O.konteks_block(office),
        "BUKTI": _tpl("_bukti_web.md" if cfg["bukti"] == "web" else "_bukti_internal.md").strip(),
        "DATA": json.dumps(payload, ensure_ascii=False, indent=1),
        "OUTPUT_EXAMPLE": json.dumps(example, ensure_ascii=False, indent=2),
    }
    mapping.update(extra or {})
    text = _fill(text, mapping)
    pid = run.register_packet(ptype, stage, staf, payload, text, title)
    path = run.packet_prompt_path(pid)
    with open(path, "r", encoding="utf-8") as fh:
        body_text = fh.read()
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(_fill(body_text, {"OUTPUT_PATH": run.packet_output_path(pid), "CHECK_CMD": _check_cmd(run, pid)}))
    return pid


def _sitasi_rules(cfg):
    if cfg["bukti"] == "internal" and not (cfg["jenis"] == "analisis" and cfg["konteks"] == "ya"):
        return "Mode internal: **jangan** memakai sitasi `[S#]` sama sekali."
    need = C.min_cites(cfg)
    return ("Kutip minimal %d sumber berbeda (atau semua sumber bila jumlahnya lebih sedikit)." % need) if need else \
        "Kutip sumber bila membandingkan dengan literatur."


# ------------------------------------------------------------------ per tahap
def brief(run, office, profil=None):
    cfg = run.cfg
    k = C.KEDALAMAN[cfg["kedalaman"]]
    sub_min = 1 if cfg["jenis"] == "analisis" else k["sub"][0]
    payload = {"permintaan": cfg["permintaan"], "jenis": cfg["jenis"], "kedalaman": cfg["kedalaman"], "spesialis": office["spesialis"]}
    if profil:
        payload["profil_data"] = profil
    sp = office["spesialis"]
    example = {"judul": "…", "pertanyaan_riset": "…", "lingkup": "…", "di_luar_lingkup": ["…"],
               "istilah_kunci": [{"istilah": "…", "definisi": "…"}],
               "sub_pertanyaan": [{"id": "Q1", "teks": "…", "spesialis": sp[0], "kata_kunci": ["…", "…"]},
                                  {"id": "Q2", "teks": "…", "spesialis": sp[1 % len(sp)], "kata_kunci": ["…"]}],
               "kriteria_sumber": "…", "catatan_etika": "…"}
    if cfg["jenis"] == "analisis":
        example["rencana_analisis"] = [{"id": "A1", "jenis": "deskriptif", "variabel": ["…"], "kelompok": None, "alasan": "…"}]
    return register(run, office, "brief", "brief", office["peran"]["brief"], "Brief riset", "brief.md", payload, example,
                    {"SUB_MIN": sub_min, "SUB_MAX": k["sub"][1], "SPESIALIS": O.spesialis_block(office),
                     "BRIEF_ANALISIS": ANALISIS_SPEC if cfg["jenis"] == "analisis" else ""})


def cari(run, office, brief_out, sub):
    k = C.KEDALAMAN[run.cfg["kedalaman"]]
    payload = {"brief": brief_compact(brief_out), "sub_pertanyaan": sub, "sumber_min": k["sumber"][0], "sumber_max": k["sumber"][1]}
    example = {"sumber": [{"judul": "…", "penulis": "…", "tahun": 2021, "penerbit": "…", "jenis": "jurnal", "url": "https://…",
                           "doi": None, "temuan": [{"klaim": "…", "kutipan": "…", "lokasi": "hlm. 4"}], "metode": "…",
                           "relevansi": "…", "catatan_kualitas": "…", "diakses": True}],
               "kueri": ["…"], "kesenjangan": "…"}
    return register(run, office, "cari", "cari", sub["spesialis"], "Cari sumber %s" % sub["id"], "cari.md", payload, example,
                    {"SUB_ID": sub["id"], "SUMBER_MIN": k["sumber"][0], "SUMBER_MAX": k["sumber"][1],
                     "JENIS_SUMBER": ", ".join("`%s` (%s)" % kv for kv in C.JENIS_SUMBER.items())})


def cek(run, office, chunk, n):
    items = []
    for s in chunk:
        items.append({"id": s["id"], "judul": s["judul"], "penulis": s["penulis"], "tahun": s["tahun"], "penerbit": s["penerbit"],
                      "url": s["url"], "doi": s["doi"],
                      "temuan": [{"indeks": i, "klaim": t["klaim"], "kutipan": t["kutipan"], "lokasi": t.get("lokasi", "")} for i, t in enumerate(s["temuan"])]})
    payload = {"sumber": items}
    example = {"hasil": [{"id": items[0]["id"], "status": "terverifikasi", "dibuka": True,
                          "temuan": [{"indeks": 0, "cocok": True}], "catatan": "…"}]}
    return register(run, office, "cek", "cek", office["peran"]["cek"], "Cek sumber %d" % n, "cek.md", payload, example)


def analisis(run, office, staf, brief_out, subs, rows):
    payload = {"brief": brief_compact(brief_out), "tugas": subs, "sumber": SRC.compact(rows)}
    example = {"jawaban": [{"sub": subs[0]["id"], "ringkasan": "… [S1]", "poin": [{"teks": "…", "sumber": ["S1"], "kekuatan": "sedang"}],
                            "ketidakpastian": "…"}], "catatan_lintas": "…"}
    return register(run, office, "analisis", "analisis", staf, "Analisis %s" % ", ".join(s["id"] for s in subs), "analisis.md", payload, example)


def peta(run, office, brief_out, rows):
    payload = {"brief": brief_compact(brief_out), "sub_pertanyaan": brief_out["sub_pertanyaan"], "sumber": SRC.compact(rows)}
    example = {"tema": [{"nama": "…", "ringkasan": "… [S1, S2]", "sumber": ["S1", "S2"]}], "konsensus": [{"teks": "…", "sumber": ["S1", "S3"]}],
               "perdebatan": [{"isu": "…", "posisi": [{"pandangan": "…", "sumber": ["S1"]}, {"pandangan": "…", "sumber": ["S2"]}]}],
               "studi": [{"sumber": "S1", "desain": "…", "sampel": "…", "temuan_utama": "…"}], "kesenjangan": ["…"]}
    return register(run, office, "peta", "peta", office["peran"]["peta"], "Peta literatur", "peta.md", payload, example)


def desain(run, office, brief_out, rows):
    payload = {"brief": brief_compact(brief_out), "sub_pertanyaan": brief_out["sub_pertanyaan"], "sumber": SRC.compact(rows)}
    example = {"tujuan": "…", "pendekatan": "kuantitatif", "desain": "…", "hipotesis": [{"id": "H1", "teks": "…", "arah": "positif"}],
               "variabel": [{"nama": "…", "peran": "independen", "definisi_operasional": "…", "skala": "interval"}],
               "populasi": "…", "teknik_sampel": "…",
               "ukuran_sampel": {"uji": "beda_dua_rerata", "effect_size": 0.5, "p1": None, "p2": None, "margin": None, "populasi_n": None,
                                 "alpha": 0.05, "power": 0.8, "atrisi": 0.1, "alasan": "… [S2]"},
               "instrumen": [{"nama": "…", "mengukur": "…", "sumber": ["S3"], "catatan": "…"}], "prosedur": ["…"],
               "rencana_analisis": ["…"], "ancaman_validitas": [{"ancaman": "…", "mitigasi": "…"}], "etika": ["…"],
               "jadwal": [{"tahap": "…", "durasi": "…"}]}
    return register(run, office, "desain", "desain", office["peran"]["desain"], "Desain penelitian", "desain.md", payload, example,
                    {"UJI_SAMPEL": ", ".join("`%s` (%s)" % kv for kv in ST.UJI_SAMPEL.items())})


def tafsir(run, office, brief_out, profil, hasil, grafik, rows):
    payload = {"brief": brief_compact(brief_out), "rencana_analisis": brief_out.get("rencana_analisis"), "profil_data": profil,
               "hasil": hasil, "grafik": [g["judul"] for g in grafik]}
    konteks = ""
    if rows:
        payload["sumber"] = SRC.compact(rows)
        konteks = "\nSumber konteks tersedia di data masukan; kutip dengan `[S#]` bila membandingkan temuan data dengan literatur."
    example = {"temuan": [{"analisis": "A1", "ringkasan": "…", "makna": "…", "keterbatasan": "…"}], "kesimpulan": "…", "saran_lanjutan": ["…"]}
    return register(run, office, "tafsir", "tafsir", office["peran"]["tafsir"], "Tafsir hasil analisis", "tafsir.md", payload, example,
                    {"SITASI_KONTEKS": konteks})


ATURAN_ANGKA = "- Setiap angka berdesimal harus sama dengan angka di `bahan.hasil` setelah pembulatan; mesin menolak angka yang tidak terlacak."


def _draft_rules(cfg):
    return {"ATURAN_SITASI": _sitasi_rules(cfg), "ATURAN_ANGKA": ATURAN_ANGKA if cfg["jenis"] == "analisis" else ""}


def tulis(run, office, brief_out, bahan, rows):
    cfg = run.cfg
    k = C.KEDALAMAN[cfg["kedalaman"]]
    payload = {"brief": brief_compact(brief_out), "sub_pertanyaan": brief_out["sub_pertanyaan"], "jenis": cfg["jenis"], "bahan": bahan,
               "sumber": SRC.compact(rows)}
    example = {"judul": "…", "ringkasan_eksekutif": "…", "bagian": [{"judul": "Pendahuluan", "isi": "… [S1]"}], "keterbatasan": ["…"],
               "kesimpulan": "…"}
    extra = {"KATA_MIN": k["kata"][0], "KATA_MAX": k["kata"][1], "BAGIAN_SARAN": BAGIAN_SARAN[cfg["jenis"]]}
    extra.update(_draft_rules(cfg))
    return register(run, office, "tulis", "tulis", office["peran"]["tulis"], "Tulis draf", "tulis.md", payload, example, extra)


def review(run, office, brief_out, draft, bahan, rows, putaran):
    cfg = run.cfg
    payload = {"brief": brief_compact(brief_out), "jenis": cfg["jenis"], "draf": draft, "bahan": bahan, "sumber": SRC.compact(rows)}
    example = {"skor": {k: 4 for k in C.KRITERIA_REVIEW}, "masalah": [{"id": "M1", "lokasi": "…", "masalah": "…", "tingkat": "mayor", "saran": "…"}],
               "keputusan_pengulas": "revisi", "catatan": "…"}
    khusus = {"desain": " Untuk desain: apakah hipotesis, variabel, ukuran sampel, dan rencana analisis saling cocok, dan apakah etika memadai?",
              "analisis": " Untuk analisis: apakah setiap angka cocok dengan `bahan.hasil` dan tafsirannya tidak melampaui data (mis. korelasi dibaca sebagai sebab)?",
              "tinjauan": " Untuk tinjauan: apakah konsensus benar-benar didukung banyak sumber dan perdebatan ditampilkan adil?",
              "laporan": ""}[cfg["jenis"]]
    kriteria = "\n".join("   - `%s`: %s" % kv for kv in C.KRITERIA_REVIEW.items())
    return register(run, office, "review", "review", office["peran"]["review"], "Review putaran %d" % putaran, "review.md", payload, example,
                    {"PUTARAN": putaran, "KRITERIA": kriteria, "CEK_KHUSUS": khusus})


def revisi(run, office, brief_out, draft, rev, bahan, rows, putaran):
    cfg = run.cfg
    payload = {"brief": brief_compact(brief_out), "jenis": cfg["jenis"], "draf": draft, "review": rev, "bahan": bahan, "sumber": SRC.compact(rows)}
    example = {"judul": "…", "ringkasan_eksekutif": "…", "bagian": [{"judul": "…", "isi": "…"}], "keterbatasan": ["…"], "kesimpulan": "…",
               "tanggapan": [{"id": "M1", "status": "diperbaiki", "penjelasan": "…"}]}
    extra = {"PUTARAN": putaran}
    extra.update(_draft_rules(cfg))
    return register(run, office, "revisi", "revisi", office["peran"]["revisi"], "Revisi putaran %d" % putaran, "revisi.md", payload, example, extra)
