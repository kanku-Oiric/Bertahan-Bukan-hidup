"""Konstanta dan parsing parameter Kantor Riset."""

import os

from .util import sha256_text, slugify

SCHEMA_VERSION = 1
ENGINE_VERSION = "1.0.0"
MAX_ATTEMPTS = 3

JENIS = {
    "laporan": "Laporan riset bersumber",
    "tinjauan": "Tinjauan literatur",
    "desain": "Desain penelitian",
    "analisis": "Analisis data",
}

# urutan tahap per jenis; "cari" dan "cek" dilewati bila bukti=internal, dan untuk analisis hanya bila konteks=ya
TAHAP_INTI = {"laporan": "analisis", "tinjauan": "peta", "desain": "desain", "analisis": "tafsir"}
TAHAP_LABEL = {
    "brief": "Brief riset",
    "cari": "Cari sumber",
    "cek": "Cek sumber",
    "hitung": "Hitung data",
    "analisis": "Analisis spesialis",
    "peta": "Peta literatur",
    "desain": "Rancang desain",
    "tafsir": "Tafsir hasil",
    "tulis": "Tulis draf",
    "review": "Review",
    "revisi": "Revisi",
    "selesai": "Selesai",
}

KEDALAMAN = {
    "ringkas": {"sub": (2, 3), "sumber": (3, 6), "revisi": 1, "cek_per_paket": 10, "kata": (250, 1500)},
    "standar": {"sub": (3, 5), "sumber": (4, 8), "revisi": 1, "cek_per_paket": 8, "kata": (500, 3000)},
    "mendalam": {"sub": (4, 6), "sumber": (6, 12), "revisi": 2, "cek_per_paket": 6, "kata": (900, 6000)},
}

JENIS_SUMBER = {
    "meta_analisis": "meta-analisis / tinjauan sistematis",
    "jurnal": "artikel jurnal peer-review",
    "buku": "buku akademik",
    "laporan_lembaga": "laporan lembaga / pemerintah / organisasi internasional",
    "data_resmi": "data resmi / statistik",
    "preprint": "preprint, belum peer-review",
    "prosiding": "prosiding konferensi",
    "berita": "berita / media",
    "lainnya": "lainnya",
}
STATUS_SUMBER = {
    "belum_dicek": "belum dicek",
    "terverifikasi": "terverifikasi",
    "sebagian": "sebagian cocok",
    "tidak_cocok": "tidak cocok (dikeluarkan)",
    "tidak_dapat_diakses": "tidak dapat diakses (belum terverifikasi)",
}
SUMBER_DIPAKAI = ("terverifikasi", "sebagian", "tidak_dapat_diakses", "belum_dicek")

KRITERIA_REVIEW = {
    "relevansi": "menjawab pertanyaan riset dan lingkupnya",
    "dukungan_bukti": "setiap klaim penting didukung sumber atau hasil hitung",
    "ketepatan_sitasi": "sitasi [S#] benar-benar mendukung kalimatnya",
    "metodologi": "metode, desain, atau analisis tepat dan dijelaskan",
    "keseimbangan": "pandangan dan bukti yang bertentangan ditampilkan adil",
    "kejelasan": "tersusun runtut dan mudah dipahami pembaca sasaran",
    "kejujuran_keterbatasan": "keterbatasan dan ketidakpastian dinyatakan jujur",
}
REVIEW_LULUS = 3.5  # rerata skor minimal tanpa masalah kritis/mayor

LIVE_LIMIT = 240000
LIVE_FILE = "kantor-live.json"
LIVE_COLLECTION = "kantor"
LIVE_DOC_ID = "live"
PAGE_FILE = "kantor.html"
ARTIFACT_FILE = "kantor-artifact.html"


def parse_kv(args):
    """Pisahkan argumen `key=value` dari teks bebas."""
    opts, rest = {}, []
    for a in args:
        if "=" in a and not a.startswith("=") and a.split("=", 1)[0].replace("_", "").isalnum():
            k, v = a.split("=", 1)
            opts[k.strip().lower()] = v.strip()
        else:
            rest.append(a)
    return opts, rest


def build_config(office, permintaan, opts):
    errors = []
    permintaan = (permintaan or opts.pop("permintaan", "") or "").strip()
    if len(permintaan) < 8:
        errors.append("permintaan riset terlalu pendek (minimal 8 karakter)")
    data = opts.get("data")
    jenis = opts.get("jenis") or ("analisis" if data else "laporan")
    if jenis not in JENIS:
        errors.append("jenis harus salah satu dari: %s" % ", ".join(JENIS))
    if jenis == "analisis" and not data:
        errors.append("jenis=analisis butuh data=PATH ke berkas .csv, .tsv, atau .xlsx")
    if data:
        data = os.path.abspath(os.path.expanduser(data))
        if not os.path.isfile(data):
            errors.append("berkas data tidak ditemukan: %s" % data)
        elif os.path.splitext(data)[1].lower() not in (".csv", ".tsv", ".txt", ".xlsx"):
            errors.append("format data harus .csv, .tsv, .txt, atau .xlsx")
    kedalaman = opts.get("kedalaman", "standar")
    if kedalaman not in KEDALAMAN:
        errors.append("kedalaman harus ringkas, standar, atau mendalam")
    bukti = opts.get("bukti", "web")
    if bukti not in ("web", "internal"):
        errors.append("bukti harus web atau internal")
    konteks = opts.get("konteks", "tidak")
    if konteks not in ("ya", "tidak"):
        errors.append("konteks harus ya atau tidak")
    bahasa = opts.get("bahasa", "id")
    try:
        max_parallel = int(opts.get("max_parallel", 4))
        if not 1 <= max_parallel <= 10:
            raise ValueError
    except ValueError:
        errors.append("max_parallel harus bilangan 1-10")
        max_parallel = 4
    if errors:
        return None, errors
    key = sha256_text("%s|%s|%s|%s" % (office["id"], jenis, permintaan, data or ""))[:6]
    out = opts.get("output_dir") or os.path.join("kantor-riset-runs", "%s-%s-%s" % (office["id"], slugify(permintaan), key))
    return {
        "kantor": office["id"],
        "permintaan": permintaan,
        "jenis": jenis,
        "data": data,
        "kedalaman": kedalaman,
        "bukti": bukti,
        "konteks": konteks,
        "bahasa": bahasa,
        "max_parallel": max_parallel,
        "output_dir": os.path.abspath(out),
    }, []


def min_cites(cfg):
    """Jumlah minimal sumber berbeda yang harus dikutip draf (0 = tidak dipaksa)."""
    if cfg["bukti"] != "web":
        return 0
    return {"laporan": 5, "tinjauan": 6, "desain": 3, "analisis": 0}[cfg["jenis"]]


def tahap_untuk(cfg):
    """Urutan tahap utama (tanpa putaran review/revisi) untuk sebuah konfigurasi."""
    jenis = cfg["jenis"]
    cari = cfg["bukti"] == "web" and (jenis != "analisis" or cfg["konteks"] == "ya")
    out = ["brief"]
    if cari:
        out += ["cari", "cek"]
    if jenis == "analisis":
        out.append("hitung")
    out += [TAHAP_INTI[jenis], "tulis", "review", "selesai"]
    return out
