"""Validasi output paket. Setiap validator mengembalikan daftar galat (kosong = OK)."""

import re

from . import config as C
from . import sources as SRC
from . import stats as ST
from .util import this_year, word_count

ID_RE = {"sub": re.compile(r"^Q\d{1,2}$"), "analisis": re.compile(r"^A\d{1,2}$"), "hipotesis": re.compile(r"^H\d{1,2}$"),
         "masalah": re.compile(r"^M\d{1,3}$")}


class V:
    def __init__(self):
        self.errors = []

    def err(self, msg):
        if len(self.errors) < 60:
            self.errors.append(msg)

    def text(self, obj, key, where, lo=1, hi=20000, required=True):
        v = obj.get(key) if isinstance(obj, dict) else None
        if v is None or (isinstance(v, str) and not v.strip()):
            if required:
                self.err("%s.%s wajib diisi" % (where, key))
            return ""
        if not isinstance(v, str):
            self.err("%s.%s harus teks" % (where, key))
            return ""
        if not lo <= len(v.strip()) <= hi:
            self.err("%s.%s harus %d-%d karakter (sekarang %d)" % (where, key, lo, hi, len(v.strip())))
        return v

    def lst(self, obj, key, where, lo=0, hi=1000):
        v = obj.get(key) if isinstance(obj, dict) else None
        if not isinstance(v, list):
            self.err("%s.%s harus daftar (list)" % (where, key))
            return []
        if not lo <= len(v) <= hi:
            self.err("%s.%s harus berisi %d-%d butir (sekarang %d)" % (where, key, lo, hi, len(v)))
        return v

    def enum(self, obj, key, where, allowed):
        v = obj.get(key) if isinstance(obj, dict) else None
        if v not in allowed:
            self.err("%s.%s harus salah satu dari: %s" % (where, key, ", ".join(map(str, allowed))))
        return v

    def ids(self, values, where, allowed):
        if not isinstance(values, list):
            self.err("%s harus daftar id sumber" % where)
            return
        for v in values:
            if v not in allowed:
                self.err("%s menyebut %r yang tidak ada di sumber yang boleh dipakai" % (where, v))

    def cites(self, text, where, allowed, forbid=False):
        found = SRC.cited_ids(text)
        if forbid and found:
            self.err("%s memakai sitasi %s padahal mode internal tidak memakai sitasi" % (where, ", ".join(found)))
            return
        for sid in found:
            if sid not in allowed:
                self.err("%s mengutip [%s] yang tidak ada di daftar sumber yang boleh dipakai" % (where, sid))


def check_header(out, record):
    errs = []
    if not isinstance(out, dict):
        return ["output harus objek JSON"]
    if out.get("packet_id") != record["id"]:
        errs.append("packet_id harus %s" % record["id"])
    if out.get("input_hash") != record["input_hash"]:
        errs.append("input_hash harus %s" % record["input_hash"])
    return errs


def _allowed(payload):
    return {s["id"] for s in payload.get("sumber") or []}


# ------------------------------------------------------------------ brief
def brief(out, payload, ctx):
    v = V()
    cfg, office = ctx["cfg"], ctx["office"]
    k = C.KEDALAMAN[cfg["kedalaman"]]
    sub_min = 1 if cfg["jenis"] == "analisis" else k["sub"][0]
    v.text(out, "judul", "brief", 5, 160)
    v.text(out, "pertanyaan_riset", "brief", 10, 600)
    v.text(out, "lingkup", "brief", 5, 2000)
    for i, x in enumerate(v.lst(out, "di_luar_lingkup", "brief", 0, 8)):
        if not isinstance(x, str) or not x.strip():
            v.err("brief.di_luar_lingkup[%d] harus teks" % i)
    for i, x in enumerate(v.lst(out, "istilah_kunci", "brief", 0, 10)):
        v.text(x, "istilah", "brief.istilah_kunci[%d]" % i, 1, 120)
        v.text(x, "definisi", "brief.istilah_kunci[%d]" % i, 3, 800)
    subs = v.lst(out, "sub_pertanyaan", "brief", sub_min, k["sub"][1])
    seen = set()
    for i, s in enumerate(subs):
        w = "brief.sub_pertanyaan[%d]" % i
        sid = s.get("id") if isinstance(s, dict) else None
        if not isinstance(sid, str) or not ID_RE["sub"].match(sid) or sid in seen:
            v.err("%s.id harus Q1, Q2, ... dan unik" % w)
        seen.add(sid)
        v.text(s, "teks", w, 8, 600)
        v.enum(s, "spesialis", w, office["spesialis"])
        kws = v.lst(s, "kata_kunci", w, 1, 10)
        if any(not isinstance(x, str) or not x.strip() for x in kws):
            v.err("%s.kata_kunci harus teks" % w)
    v.text(out, "kriteria_sumber", "brief", 5, 1500)
    v.text(out, "catatan_etika", "brief", 0, 1500, required=False)
    if cfg["jenis"] == "analisis":
        prof = {c["nama"]: c["tipe"] for c in payload.get("profil_data", {}).get("kolom", [])}
        plan = v.lst(out, "rencana_analisis", "brief", 1, 10)
        seen = set()
        for i, a in enumerate(plan):
            w = "brief.rencana_analisis[%d]" % i
            aid = a.get("id") if isinstance(a, dict) else None
            if not isinstance(aid, str) or not ID_RE["analisis"].match(aid) or aid in seen:
                v.err("%s.id harus A1, A2, ... dan unik" % w)
            seen.add(aid)
            jenis = v.enum(a, "jenis", w, ST.JENIS_ANALISIS)
            var = a.get("variabel") if isinstance(a, dict) else None
            if not isinstance(var, list) or not var:
                v.err("%s.variabel harus daftar nama kolom" % w)
                continue
            for col in var:
                if col not in prof:
                    v.err("%s.variabel menyebut kolom %r yang tidak ada di data" % (w, col))
            types = [prof.get(c) for c in var]
            need = {"deskriptif": ("numerik", 1, 10), "frekuensi": ("kategorik", 1, 10), "korelasi": ("numerik", 2, 6),
                    "beda_rerata": ("numerik", 1, 1), "tabulasi_silang": ("kategorik", 2, 2), "regresi": ("numerik", 2, 6)}.get(jenis)
            if need:
                t, lo, hi = need
                if not lo <= len(var) <= hi:
                    v.err("%s: %s butuh %d-%d variabel" % (w, jenis, lo, hi))
                if any(x is not None and x != t for x in types):
                    v.err("%s: %s butuh kolom %s (tipe kolom: %s)" % (w, jenis, t, ", ".join("%s=%s" % (c, prof.get(c)) for c in var)))
            if jenis == "beda_rerata":
                g = a.get("kelompok")
                if g not in prof or prof.get(g) != "kategorik":
                    v.err("%s.kelompok harus kolom kategorik yang ada di data" % w)
            v.text(a, "alasan", w, 3, 800)
    return v.errors


# ------------------------------------------------------------------ cari
def cari(out, payload, ctx):
    v = V()
    hi = payload["sumber_max"]
    found = v.lst(out, "sumber", "output", 1, hi + 2)
    year_max = this_year() + 1
    for i, s in enumerate(found):
        w = "sumber[%d]" % i
        if not isinstance(s, dict):
            v.err("%s harus objek" % w)
            continue
        v.text(s, "judul", w, 3, 400)
        p = s.get("penulis")
        if isinstance(p, list):
            s["penulis"] = ", ".join(str(x) for x in p)
        v.text(s, "penulis", w, 1, 600)
        t = s.get("tahun")
        if t is not None and (not isinstance(t, int) or not 1700 <= t <= year_max):
            v.err("%s.tahun harus bilangan 1700-%d atau null" % (w, year_max))
        v.text(s, "penerbit", w, 0, 300, required=False)
        v.enum(s, "jenis", w, list(C.JENIS_SUMBER))
        url = v.text(s, "url", w, 10, 2000)
        if url and not re.match(r"^https?://[^\s/]+\.[^\s]+$", url.strip()):
            v.err("%s.url harus alamat http(s) lengkap" % w)
        if s.get("doi") is not None and not isinstance(s.get("doi"), str):
            v.err("%s.doi harus teks atau null" % w)
        tem = v.lst(s, "temuan", w, 1, 5)
        for j, t in enumerate(tem):
            ww = "%s.temuan[%d]" % (w, j)
            v.text(t, "klaim", ww, 5, 1000)
            v.text(t, "kutipan", ww, 5, 400)
            v.text(t, "lokasi", ww, 0, 200, required=False)
        v.text(s, "relevansi", w, 3, 1000)
        v.text(s, "catatan_kualitas", w, 3, 1000)
        v.text(s, "metode", w, 0, 600, required=False)
        if not isinstance(s.get("diakses"), bool):
            v.err("%s.diakses harus true atau false" % w)
    kueri = v.lst(out, "kueri", "output", 1, 20)
    if any(not isinstance(q, str) or not q.strip() for q in kueri):
        v.err("kueri harus daftar teks")
    v.text(out, "kesenjangan", "output", 0, 2000, required=False)
    return v.errors


# ------------------------------------------------------------------ cek
def cek(out, payload, ctx):
    v = V()
    want = {s["id"]: len(s["temuan"]) for s in payload["sumber"]}
    rows = v.lst(out, "hasil", "output", len(want), len(want))
    got = set()
    for i, h in enumerate(rows):
        w = "hasil[%d]" % i
        sid = h.get("id") if isinstance(h, dict) else None
        if sid not in want or sid in got:
            v.err("%s.id harus id sumber dari data masukan, masing-masing tepat sekali" % w)
            continue
        got.add(sid)
        st = v.enum(h, "status", w, ["terverifikasi", "sebagian", "tidak_cocok", "tidak_dapat_diakses"])
        dib = h.get("dibuka")
        if not isinstance(dib, bool):
            v.err("%s.dibuka harus true atau false" % w)
        if st in ("terverifikasi", "sebagian") and dib is False:
            v.err("%s: status %s butuh dibuka = true" % (w, st))
        tem = v.lst(h, "temuan", w, 0, want[sid])
        idx = set()
        for t in tem:
            if not isinstance(t, dict) or t.get("indeks") not in range(want[sid]) or not isinstance(t.get("cocok"), bool):
                v.err("%s.temuan harus berisi {indeks 0-%d, cocok true/false}" % (w, want[sid] - 1))
            else:
                idx.add(t["indeks"])
        if st in ("terverifikasi", "sebagian") and len(idx) != want[sid]:
            v.err("%s.temuan harus menilai setiap indeks temuan (0-%d)" % (w, want[sid] - 1))
        if st == "terverifikasi" and any(isinstance(t, dict) and t.get("cocok") is False for t in tem):
            v.err("%s: ada temuan tidak cocok, jadi status seharusnya sebagian atau tidak_cocok" % w)
        if st != "terverifikasi":
            v.text(h, "catatan", w, 3, 1000)
    missing = set(want) - got
    if missing:
        v.err("hasil belum mencakup: %s" % ", ".join(sorted(missing)))
    return v.errors


# ------------------------------------------------------------------ analisis / peta / desain / tafsir
def analisis(out, payload, ctx):
    v = V()
    allowed = _allowed(payload)
    forbid = ctx["cfg"]["bukti"] == "internal"
    want = [s["id"] for s in payload["tugas"]]
    rows = v.lst(out, "jawaban", "output", len(want), len(want))
    got = []
    for i, j in enumerate(rows):
        w = "jawaban[%d]" % i
        sub = j.get("sub") if isinstance(j, dict) else None
        if sub not in want or sub in got:
            v.err("%s.sub harus salah satu dari %s, masing-masing tepat sekali" % (w, ", ".join(want)))
        got.append(sub)
        v.cites(v.text(j, "ringkasan", w, 20, 3000), w + ".ringkasan", allowed, forbid)
        for k, p in enumerate(v.lst(j, "poin", w, 1, 8)):
            ww = "%s.poin[%d]" % (w, k)
            v.cites(v.text(p, "teks", ww, 10, 2000), ww, allowed, forbid)
            if forbid:
                if p.get("sumber"):
                    v.err("%s.sumber harus kosong di mode internal" % ww)
            else:
                v.lst(p, "sumber", ww, 1, 20)
                v.ids(p.get("sumber"), ww + ".sumber", allowed)
            v.enum(p, "kekuatan", ww, ["kuat", "sedang", "lemah"])
        v.text(j, "ketidakpastian", w, 5, 2000)
    v.text(out, "catatan_lintas", "output", 0, 3000, required=False)
    return v.errors


def peta(out, payload, ctx):
    v = V()
    allowed = _allowed(payload)
    for i, t in enumerate(v.lst(out, "tema", "output", 2, 8)):
        w = "tema[%d]" % i
        v.text(t, "nama", w, 2, 200)
        v.cites(v.text(t, "ringkasan", w, 20, 3000), w, allowed)
        v.lst(t, "sumber", w, 1, 40)
        v.ids(t.get("sumber"), w + ".sumber", allowed)
    for i, t in enumerate(v.lst(out, "konsensus", "output", 0, 12)):
        w = "konsensus[%d]" % i
        v.cites(v.text(t, "teks", w, 10, 1500), w, allowed)
        v.lst(t, "sumber", w, 2, 40)
        v.ids(t.get("sumber"), w + ".sumber", allowed)
    for i, d in enumerate(v.lst(out, "perdebatan", "output", 0, 10)):
        w = "perdebatan[%d]" % i
        v.text(d, "isu", w, 5, 600)
        for k, p in enumerate(v.lst(d, "posisi", w, 2, 6)):
            ww = "%s.posisi[%d]" % (w, k)
            v.cites(v.text(p, "pandangan", ww, 5, 1500), ww, allowed)
            v.lst(p, "sumber", ww, 1, 20)
            v.ids(p.get("sumber"), ww + ".sumber", allowed)
    for i, s in enumerate(v.lst(out, "studi", "output", 0, 60)):
        w = "studi[%d]" % i
        if s.get("sumber") not in allowed:
            v.err("%s.sumber harus satu id sumber yang ada" % w)
        for key in ("desain", "sampel", "temuan_utama"):
            v.text(s, key, w, 2, 1500)
    gaps = v.lst(out, "kesenjangan", "output", 1, 8)
    if any(not isinstance(g, str) or len(g.strip()) < 5 for g in gaps):
        v.err("kesenjangan harus daftar teks")
    return v.errors


def desain(out, payload, ctx):
    v = V()
    allowed = _allowed(payload)
    forbid = ctx["cfg"]["bukti"] == "internal"
    v.text(out, "tujuan", "output", 10, 2000)
    pend = v.enum(out, "pendekatan", "output", ["kuantitatif", "kualitatif", "campuran"])
    v.text(out, "desain", "output", 5, 2000)
    hyp = v.lst(out, "hipotesis", "output", 1 if pend in ("kuantitatif", "campuran") else 0, 6)
    for i, h in enumerate(hyp):
        w = "hipotesis[%d]" % i
        if not isinstance(h.get("id"), str) or not ID_RE["hipotesis"].match(h.get("id", "")):
            v.err("%s.id harus H1, H2, ..." % w)
        v.text(h, "teks", w, 10, 800)
        v.enum(h, "arah", w, ["positif", "negatif", "beda", "tidak_berarah"])
    for i, x in enumerate(v.lst(out, "variabel", "output", 1, 20)):
        w = "variabel[%d]" % i
        v.text(x, "nama", w, 1, 200)
        v.enum(x, "peran", w, ["independen", "dependen", "kontrol", "moderator", "mediator", "fokus"])
        v.text(x, "definisi_operasional", w, 5, 1500)
        v.enum(x, "skala", w, ["nominal", "ordinal", "interval", "rasio", "kualitatif"])
    v.text(out, "populasi", "output", 5, 1500)
    v.text(out, "teknik_sampel", "output", 5, 1500)
    us = out.get("ukuran_sampel")
    if not isinstance(us, dict):
        v.err("ukuran_sampel harus objek")
    else:
        uji = v.enum(us, "uji", "ukuran_sampel", list(ST.UJI_SAMPEL))
        if uji and uji != "kualitatif":
            res = ST.sample_size(us)
            if res.get("galat"):
                v.err("ukuran_sampel: %s" % res["galat"])
        if pend == "kuantitatif" and uji == "kualitatif":
            v.err("ukuran_sampel.uji kualitatif tidak cocok dengan pendekatan kuantitatif")
        v.cites(v.text(us, "alasan", "ukuran_sampel", 10, 1500), "ukuran_sampel.alasan", allowed, forbid)
    for i, x in enumerate(v.lst(out, "instrumen", "output", 1, 15)):
        w = "instrumen[%d]" % i
        v.text(x, "nama", w, 2, 300)
        v.text(x, "mengukur", w, 2, 600)
        if forbid and x.get("sumber"):
            v.err("%s.sumber harus kosong di mode internal" % w)
        else:
            v.ids(x.get("sumber", []), w + ".sumber", allowed)
    for key, lo in (("prosedur", 2), ("rencana_analisis", 1), ("etika", 1)):
        items = v.lst(out, key, "output", lo, 20)
        if any(not isinstance(t, str) or len(t.strip()) < 5 for t in items):
            v.err("%s harus daftar teks" % key)
    for i, a in enumerate(v.lst(out, "ancaman_validitas", "output", 1, 12)):
        v.text(a, "ancaman", "ancaman_validitas[%d]" % i, 5, 800)
        v.text(a, "mitigasi", "ancaman_validitas[%d]" % i, 5, 800)
    for i, j in enumerate(v.lst(out, "jadwal", "output", 1, 15)):
        v.text(j, "tahap", "jadwal[%d]" % i, 2, 300)
        v.text(j, "durasi", "jadwal[%d]" % i, 1, 100)
    for key in ("tujuan", "desain", "populasi", "teknik_sampel"):
        v.cites(out.get(key) or "", key, allowed, forbid)
    return v.errors


def tafsir(out, payload, ctx):
    v = V()
    allowed = _allowed(payload)
    known = ST.numbers_in(payload["hasil"]) | ST.numbers_in(payload.get("profil_data", {})) | ST.STANDARD_NUMBERS
    want = [r["id"] for r in payload["hasil"]]
    rows = v.lst(out, "temuan", "output", len(want), len(want))
    got = []
    texts = []
    for i, t in enumerate(rows):
        w = "temuan[%d]" % i
        aid = t.get("analisis") if isinstance(t, dict) else None
        if aid not in want or aid in got:
            v.err("%s.analisis harus salah satu dari %s, masing-masing tepat sekali" % (w, ", ".join(want)))
        got.append(aid)
        for key in ("ringkasan", "makna", "keterbatasan"):
            texts.append((w + "." + key, v.text(t, key, w, 5, 3000)))
    texts.append(("kesimpulan", v.text(out, "kesimpulan", "output", 20, 4000)))
    sar = v.lst(out, "saran_lanjutan", "output", 1, 10)
    if any(not isinstance(s, str) for s in sar):
        v.err("saran_lanjutan harus daftar teks")
    for where, text in texts:
        bad = ST.untraced_numbers(text, known)
        if bad:
            v.err("%s memuat angka yang tidak ada di hasil hitung: %s" % (where, ", ".join(bad)))
        v.cites(text, where, allowed, forbid=not allowed)
    return v.errors


# ------------------------------------------------------------------ tulis / revisi / review
def _draft(v, out, payload, ctx, where="output"):
    cfg = ctx["cfg"]
    allowed = _allowed(payload)
    forbid = not allowed
    k = C.KEDALAMAN[cfg["kedalaman"]]
    v.text(out, "judul", where, 5, 200)
    ring = v.text(out, "ringkasan_eksekutif", where, 40, 4000)
    texts = [("ringkasan_eksekutif", ring)]
    for i, b in enumerate(v.lst(out, "bagian", where, 3, 10)):
        w = "bagian[%d]" % i
        v.text(b, "judul", w, 2, 200)
        texts.append((w, v.text(b, "isi", w, 20, 40000)))
    kets = v.lst(out, "keterbatasan", where, 1, 8)
    for i, x in enumerate(kets):
        if not isinstance(x, str) or len(x.strip()) < 5:
            v.err("keterbatasan[%d] harus teks" % i)
        else:
            texts.append(("keterbatasan[%d]" % i, x))
    texts.append(("kesimpulan", v.text(out, "kesimpulan", where, 20, 6000)))
    words = sum(word_count(t) for _, t in texts)
    lo, hi = k["kata"]
    if not int(lo * 0.6) <= words <= int(hi * 1.5):
        v.err("panjang draf %d kata; targetnya %d-%d kata" % (words, lo, hi))
    for where_t, t in texts:
        v.cites(t, where_t, allowed, forbid)
    cited = set()
    for _, t in texts:
        cited.update(SRC.cited_ids(t))
    need = ctx.get("min_cites", 0)
    if need and len(cited & allowed) < min(need, len(allowed)):
        v.err("draf hanya mengutip %d sumber berbeda; minimal %d" % (len(cited & allowed), min(need, len(allowed))))
    if cfg["jenis"] == "analisis":
        known = ST.numbers_in(payload.get("bahan", {})) | ST.STANDARD_NUMBERS
        for where_t, t in texts:
            bad = ST.untraced_numbers(t, known)
            if bad:
                v.err("%s memuat angka yang tidak ada di hasil hitung: %s" % (where_t, ", ".join(bad)))
    return texts


def tulis(out, payload, ctx):
    v = V()
    _draft(v, out, payload, ctx)
    return v.errors


def revisi(out, payload, ctx):
    v = V()
    _draft(v, out, payload, ctx)
    serious = [m["id"] for m in payload["review"].get("masalah", []) if m.get("tingkat") in ("kritis", "mayor")]
    tg = v.lst(out, "tanggapan", "output", len(serious), 80)
    got = set()
    for i, t in enumerate(tg):
        w = "tanggapan[%d]" % i
        got.add(t.get("id") if isinstance(t, dict) else None)
        v.enum(t, "status", w, ["diperbaiki", "ditolak"])
        v.text(t, "penjelasan", w, 5, 1500)
    missing = [m for m in serious if m not in got]
    if missing:
        v.err("tanggapan belum mencakup masalah kritis/mayor: %s" % ", ".join(missing))
    return v.errors


def review(out, payload, ctx):
    v = V()
    skor = out.get("skor")
    if not isinstance(skor, dict):
        v.err("skor harus objek")
    else:
        for k in C.KRITERIA_REVIEW:
            s = skor.get(k)
            if not isinstance(s, int) or isinstance(s, bool) or not 1 <= s <= 5:
                v.err("skor.%s harus bilangan bulat 1-5" % k)
        extra = set(skor) - set(C.KRITERIA_REVIEW)
        if extra:
            v.err("skor punya kriteria tak dikenal: %s" % ", ".join(sorted(extra)))
    seen = set()
    for i, m in enumerate(v.lst(out, "masalah", "output", 0, 60)):
        w = "masalah[%d]" % i
        mid = m.get("id") if isinstance(m, dict) else None
        if not isinstance(mid, str) or not ID_RE["masalah"].match(mid) or mid in seen:
            v.err("%s.id harus M1, M2, ... dan unik" % w)
        seen.add(mid)
        v.text(m, "lokasi", w, 2, 400)
        v.text(m, "masalah", w, 5, 1500)
        v.enum(m, "tingkat", w, ["kritis", "mayor", "minor"])
        v.text(m, "saran", w, 3, 1500)
    v.enum(out, "keputusan_pengulas", "output", ["terima", "revisi"])
    v.text(out, "catatan", "output", 10, 3000)
    return v.errors


VALIDATORS = {"brief": brief, "cari": cari, "cek": cek, "analisis": analisis, "peta": peta, "desain": desain, "tafsir": tafsir,
              "tulis": tulis, "review": review, "revisi": revisi}


def validate(run, office, pid, out):
    rec = run.state["packets"][pid]
    errs = check_header(out, rec)
    if errs and not isinstance(out, dict):
        return errs
    payload = run.packet_payload(pid)
    ctx = {"cfg": run.cfg, "office": office, "min_cites": C.min_cites(run.cfg)}
    try:
        errs += VALIDATORS[rec["type"]](out, payload, ctx)
    except (AttributeError, TypeError, KeyError) as exc:
        errs.append("struktur output tidak sesuai format (%s: %s)" % (type(exc).__name__, exc))
    return errs
