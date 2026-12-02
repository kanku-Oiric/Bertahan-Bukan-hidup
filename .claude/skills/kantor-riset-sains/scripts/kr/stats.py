"""Statistik deterministik untuk analisis data (hanya pustaka standar).

Membaca CSV/TSV/XLSX, membuat profil kolom (tanpa baris mentah), lalu menjalankan analisis dari rencana brief:
deskriptif, frekuensi, korelasi (Pearson), beda_rerata (Welch t atau ANOVA satu arah), tabulasi_silang (chi-kuadrat),
dan regresi (OLS, 1-5 prediktor numerik). Semua angka di laporan analisis berasal dari modul ini, bukan dari agen.
Grafik ditulis sebagai SVG. Ukuran sampel untuk desain penelitian ada di sample_size().
"""

import csv
import io
import math
import os
import re
import statistics
import zipfile
from xml.etree import ElementTree as ET

JENIS_ANALISIS = ("deskriptif", "frekuensi", "korelasi", "beda_rerata", "tabulasi_silang", "regresi")
MISSING = {"", "na", "n/a", "nan", "null", "none", "-", "?", ".", "missing"}
MAX_LEVELS = 30


# ------------------------------------------------------------------ distribusi
def _betacf(a, b, x):
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c, d = 1.0, 1.0 - qab * x / qap
    d = 1.0 / (d if abs(d) > 1e-300 else 1e-300)
    h = d
    for m in range(1, 300):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > 1e-300 else 1e-300)
        c = 1.0 + aa / c
        c = c if abs(c) > 1e-300 else 1e-300
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > 1e-300 else 1e-300)
        c = 1.0 + aa / c
        c = c if abs(c) > 1e-300 else 1e-300
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 3e-14:
            break
    return h


def betainc(a, b, x):
    """Fungsi beta tak lengkap teregulasi I_x(a, b)."""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    lbt = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1.0 - x)
    if x < (a + 1.0) / (a + b + 2.0):
        return math.exp(lbt) * _betacf(a, b, x) / a
    return 1.0 - math.exp(lbt) * _betacf(b, a, 1.0 - x) / b


def gammainc_upper(a, x):
    """Q(a, x) = 1 - P(a, x), fungsi gamma tak lengkap atas teregulasi."""
    if x <= 0:
        return 1.0
    if x < a + 1.0:
        ap, s, d = a, 1.0 / a, 1.0 / a
        for _ in range(1000):
            ap += 1.0
            d *= x / ap
            s += d
            if abs(d) < abs(s) * 3e-15:
                break
        return 1.0 - s * math.exp(-x + a * math.log(x) - math.lgamma(a))
    b, c = x + 1.0 - a, 1.0 / 1e-300
    d = 1.0 / b
    h = d
    for i in range(1, 1000):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        d = 1.0 / (d if abs(d) > 1e-300 else 1e-300)
        c = b + an / c
        c = c if abs(c) > 1e-300 else 1e-300
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 3e-15:
            break
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def p_t(t, df):
    """p dua sisi untuk statistik t."""
    if df <= 0 or t != t:
        return None
    return betainc(df / 2.0, 0.5, df / (df + t * t))


def p_f(f, d1, d2):
    if f is None or f != f or d1 <= 0 or d2 <= 0:
        return None
    if f <= 0:
        return 1.0
    return betainc(d2 / 2.0, d1 / 2.0, d2 / (d2 + d1 * f))


def p_chi2(x, df):
    if df <= 0:
        return None
    return gammainc_upper(df / 2.0, x / 2.0)


def z_of(p):
    return statistics.NormalDist().inv_cdf(p)


# ------------------------------------------------------------------ pembulatan
def r4(x):
    if x is None or (isinstance(x, float) and (x != x or math.isinf(x))):
        return None
    return round(float(x), 4)


def fmt_p(p):
    if p is None:
        return "-"
    return "< 0,001" if p < 0.001 else ("%.3f" % p).replace(".", ",")


def p_text(p):
    """'p < 0,001' atau 'p = 0,433' untuk kalimat."""
    f = fmt_p(p)
    return "p " + f if f.startswith("<") else "p = " + f


def dec(x):
    return str(x).replace(".", ",")


# ------------------------------------------------------------------ membaca data
def _xlsx_rows(path):
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    with zipfile.ZipFile(path) as z:
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in root.findall("m:si", ns):
                shared.append("".join(t.text or "" for t in si.iter("{%s}t" % ns["m"])))
        sheets = sorted(n for n in z.namelist() if re.match(r"xl/worksheets/sheet\d+\.xml$", n))
        if not sheets:
            raise ValueError("berkas xlsx tidak punya lembar kerja")
        first = "xl/worksheets/sheet1.xml" if "xl/worksheets/sheet1.xml" in sheets else sheets[0]
        root = ET.fromstring(z.read(first))
    rows = []
    for row in root.iter("{%s}row" % ns["m"]):
        cells = {}
        for c in row.findall("m:c", ns):
            ref = c.get("r", "")
            col = 0
            for ch in re.match(r"[A-Z]*", ref).group(0):
                col = col * 26 + (ord(ch) - 64)
            t = c.get("t")
            v = c.find("m:v", ns)
            if t == "s" and v is not None:
                val = shared[int(v.text)]
            elif t == "inlineStr":
                val = "".join(x.text or "" for x in c.iter("{%s}t" % ns["m"]))
            elif t == "b" and v is not None:
                val = "TRUE" if v.text == "1" else "FALSE"
            else:
                val = v.text if v is not None and v.text is not None else ""
            cells[max(col - 1, len(cells)) if col == 0 else col - 1] = val
        if cells:
            width = max(cells) + 1
            rows.append([cells.get(i, "") for i in range(width)])
    return rows


def read_table(path):
    """Mengembalikan (header, baris). Baris kosong dibuang; kolom dipangkas ke lebar header."""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".xlsx":
        rows = _xlsx_rows(path)
    else:
        with open(path, "rb") as fh:
            raw = fh.read()
        text = None
        for enc in ("utf-8-sig", "cp1252", "latin-1"):
            try:
                text = raw.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        sample = text[:20000]
        delim = "\t" if ext == ".tsv" else None
        if delim is None:
            try:
                delim = csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
            except csv.Error:
                delim = ","
        rows = list(csv.reader(io.StringIO(text), delimiter=delim))
    rows = [r for r in rows if any((c or "").strip() for c in r)]
    if len(rows) < 2:
        raise ValueError("data harus punya baris judul kolom dan minimal satu baris data")
    header = [(h or "").strip() or "kolom_%d" % (i + 1) for i, h in enumerate(rows[0])]
    seen = {}
    for i, h in enumerate(header):
        if h in seen:
            seen[h] += 1
            header[i] = "%s_%d" % (h, seen[h])
        else:
            seen[h] = 1
    body = [[(r[i] if i < len(r) else "").strip() for i in range(len(header))] for r in rows[1:]]
    return header, body


def to_num(s):
    s = (s or "").strip()
    if s.lower() in MISSING:
        return None
    s2 = s.replace(" ", "")
    if re.fullmatch(r"-?\d{1,3}(\.\d{3})+(,\d+)?", s2):  # 1.234,5 gaya Indonesia
        s2 = s2.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"-?\d+,\d+", s2):
        s2 = s2.replace(",", ".")
    try:
        v = float(s2)
    except ValueError:
        return None
    return v if math.isfinite(v) else None


def is_missing(s):
    return (s or "").strip().lower() in MISSING


class Table:
    def __init__(self, header, rows):
        self.header = header
        self.rows = rows
        self.n = len(rows)
        self.cols = {h: [r[i] for r in rows] for i, h in enumerate(header)}
        self.types = {}
        for h, vals in self.cols.items():
            present = [v for v in vals if not is_missing(v)]
            nums = [to_num(v) for v in present]
            numeric = present and sum(x is not None for x in nums) >= 0.9 * len(present)
            distinct = len(set(present))
            if numeric and distinct > 2:
                self.types[h] = "numerik"
            elif present and distinct <= MAX_LEVELS:
                self.types[h] = "kategorik"
            elif numeric:
                self.types[h] = "kategorik"
            else:
                self.types[h] = "teks"

    @classmethod
    def load(cls, path):
        return cls(*read_table(path))

    def num(self, col):
        return [to_num(v) for v in self.cols[col]]

    def cat(self, col):
        return [None if is_missing(v) else v for v in self.cols[col]]

    def profile(self):
        """Profil kolom untuk brief: tipe, hilang, ringkasan. Tidak memuat baris mentah."""
        cols = []
        for h in self.header:
            t = self.types[h]
            missing = sum(1 for v in self.cols[h] if is_missing(v))
            e = {"nama": h, "tipe": t, "hilang": missing}
            if t == "numerik":
                xs = [x for x in self.num(h) if x is not None]
                if xs:
                    e.update({"min": r4(min(xs)), "maks": r4(max(xs)), "rerata": r4(statistics.fmean(xs))})
            elif t == "kategorik":
                counts = {}
                for v in self.cat(h):
                    if v is not None:
                        counts[v] = counts.get(v, 0) + 1
                top = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
                e["kategori"] = [{"nilai": k, "n": c} for k, c in top[:12]]
                e["jumlah_kategori"] = len(counts)
            cols.append(e)
        return {"baris": self.n, "kolom": cols}


# ------------------------------------------------------------------ analisis
def _quantile(xs, q):
    s = sorted(xs)
    if len(s) == 1:
        return s[0]
    pos = (len(s) - 1) * q
    lo = int(math.floor(pos))
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


def describe(xs):
    xs = [x for x in xs if x is not None]
    n = len(xs)
    if n == 0:
        return {"n": 0}
    out = {"n": n, "rerata": statistics.fmean(xs), "median": statistics.median(xs), "min": min(xs), "maks": max(xs),
           "q1": _quantile(xs, 0.25), "q3": _quantile(xs, 0.75)}
    out["sd"] = statistics.stdev(xs) if n > 1 else None
    return {k: (r4(v) if isinstance(v, float) else v) for k, v in out.items()}


def frequencies(vals):
    counts = {}
    for v in vals:
        if v is not None:
            counts[v] = counts.get(v, 0) + 1
    total = sum(counts.values())
    rows = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    return {"n": total, "hilang": sum(1 for v in vals if v is None),
            "tabel": [{"nilai": k, "n": c, "persen": r4(100.0 * c / total) if total else None} for k, c in rows]}


def pearson(xs, ys):
    pairs = [(x, y) for x, y in zip(xs, ys) if x is not None and y is not None]
    n = len(pairs)
    if n < 3:
        return {"n": n, "galat": "kurang dari 3 pasangan data lengkap"}
    mx = statistics.fmean(p[0] for p in pairs)
    my = statistics.fmean(p[1] for p in pairs)
    sxx = sum((p[0] - mx) ** 2 for p in pairs)
    syy = sum((p[1] - my) ** 2 for p in pairs)
    sxy = sum((p[0] - mx) * (p[1] - my) for p in pairs)
    if sxx == 0 or syy == 0:
        return {"n": n, "galat": "salah satu variabel tidak bervariasi"}
    r = max(-1.0, min(1.0, sxy / math.sqrt(sxx * syy)))
    df = n - 2
    if abs(r) >= 1.0:
        t, p = float("inf"), 0.0
    else:
        t = r * math.sqrt(df / (1 - r * r))
        p = p_t(t, df)
    out = {"n": n, "r": r4(r), "r2": r4(r * r), "t": r4(t) if math.isfinite(t) else None, "df": df, "p": r4(p)}
    if n > 3 and abs(r) < 1:
        z = math.atanh(r)
        se = 1 / math.sqrt(n - 3)
        out["ci95"] = [r4(math.tanh(z - 1.959964 * se)), r4(math.tanh(z + 1.959964 * se))]
    return out


def group_compare(ys, groups):
    data = {}
    for y, g in zip(ys, groups):
        if y is not None and g is not None:
            data.setdefault(g, []).append(y)
    levels = sorted(data, key=lambda k: (-len(data[k]), k))
    if len(levels) < 2:
        return {"galat": "variabel kelompok kurang dari 2 kategori dengan data"}
    if len(levels) > 10:
        return {"galat": "variabel kelompok punya lebih dari 10 kategori"}
    stats = [{"kelompok": g, **describe(data[g])} for g in levels]
    if any(len(data[g]) < 2 for g in levels):
        return {"kelompok": stats, "galat": "setiap kelompok butuh minimal 2 data"}
    if len(levels) == 2:
        a, b = data[levels[0]], data[levels[1]]
        ma, mb = statistics.fmean(a), statistics.fmean(b)
        va, vb = statistics.variance(a), statistics.variance(b)
        na, nb = len(a), len(b)
        se = math.sqrt(va / na + vb / nb)
        if se == 0:
            return {"kelompok": stats, "galat": "tidak ada variasi di dalam kelompok"}
        t = (ma - mb) / se
        df = (va / na + vb / nb) ** 2 / ((va / na) ** 2 / (na - 1) + (vb / nb) ** 2 / (nb - 1))
        sp = math.sqrt(((na - 1) * va + (nb - 1) * vb) / (na + nb - 2))
        d = (ma - mb) / sp if sp else None
        return {"uji": "Welch t", "kelompok": stats, "selisih": r4(ma - mb), "t": r4(t), "df": r4(df), "p": r4(p_t(t, df)),
                "cohen_d": r4(d)}
    allv = [y for g in levels for y in data[g]]
    gm = statistics.fmean(allv)
    ssb = sum(len(data[g]) * (statistics.fmean(data[g]) - gm) ** 2 for g in levels)
    ssw = sum(sum((y - statistics.fmean(data[g])) ** 2 for y in data[g]) for g in levels)
    d1, d2 = len(levels) - 1, len(allv) - len(levels)
    if ssw == 0:
        return {"kelompok": stats, "galat": "tidak ada variasi di dalam kelompok"}
    f = (ssb / d1) / (ssw / d2)
    return {"uji": "ANOVA satu arah", "kelompok": stats, "F": r4(f), "df1": d1, "df2": d2, "p": r4(p_f(f, d1, d2)),
            "eta2": r4(ssb / (ssb + ssw))}


def crosstab(a, b):
    pairs = [(x, y) for x, y in zip(a, b) if x is not None and y is not None]
    ra = sorted({p[0] for p in pairs})
    cb = sorted({p[1] for p in pairs})
    if len(ra) < 2 or len(cb) < 2:
        return {"galat": "setiap variabel butuh minimal 2 kategori"}
    if len(ra) > 12 or len(cb) > 12:
        return {"galat": "terlalu banyak kategori (maks 12 per variabel)"}
    table = [[sum(1 for p in pairs if p[0] == i and p[1] == j) for j in cb] for i in ra]
    n = len(pairs)
    rs = [sum(r) for r in table]
    cs = [sum(table[i][j] for i in range(len(ra))) for j in range(len(cb))]
    chi, low = 0.0, 0
    for i in range(len(ra)):
        for j in range(len(cb)):
            e = rs[i] * cs[j] / n
            if e < 5:
                low += 1
            chi += (table[i][j] - e) ** 2 / e if e else 0
    df = (len(ra) - 1) * (len(cb) - 1)
    k = min(len(ra), len(cb)) - 1
    out = {"n": n, "baris": ra, "kolom": cb, "tabel": table, "chi2": r4(chi), "df": df, "p": r4(p_chi2(chi, df)),
           "cramer_v": r4(math.sqrt(chi / (n * k))) if k else None, "sel_harapan_kurang_5": low}
    if low:
        out["peringatan"] = "%d sel punya frekuensi harapan < 5; hasil chi-kuadrat kurang andal" % low
    return out


def _solve(a, b):
    """Eliminasi Gauss dengan pivot parsial; mengembalikan (x, invers) atau None bila singular."""
    n = len(a)
    m = [row[:] + [b[i]] + [1.0 if j == i else 0.0 for j in range(n)] for i, row in enumerate(a)]
    for c in range(n):
        piv = max(range(c, n), key=lambda r: abs(m[r][c]))
        if abs(m[piv][c]) < 1e-12:
            return None
        m[c], m[piv] = m[piv], m[c]
        pv = m[c][c]
        m[c] = [v / pv for v in m[c]]
        for r in range(n):
            if r != c and m[r][c]:
                f = m[r][c]
                m[r] = [vr - f * vc for vr, vc in zip(m[r], m[c])]
    return [m[i][n] for i in range(n)], [m[i][n + 1:] for i in range(n)]


def regression(y, xs, names):
    rows = [(yy,) + tuple(xx) for yy, xx in zip(y, zip(*xs)) if yy is not None and all(v is not None for v in xx)]
    n, k = len(rows), len(xs)
    if n < k + 3:
        return {"n": n, "galat": "data lengkap terlalu sedikit untuk %d prediktor" % k}
    X = [[1.0] + list(r[1:]) for r in rows]
    Y = [r[0] for r in rows]
    xtx = [[sum(X[i][p] * X[i][q] for i in range(n)) for q in range(k + 1)] for p in range(k + 1)]
    xty = [sum(X[i][p] * Y[i] for i in range(n)) for p in range(k + 1)]
    sol = _solve(xtx, xty)
    if sol is None:
        return {"n": n, "galat": "prediktor saling bergantung sempurna (multikolinear)"}
    beta, inv = sol
    fitted = [sum(b * xv for b, xv in zip(beta, row)) for row in X]
    ybar = statistics.fmean(Y)
    sse = sum((yy - f) ** 2 for yy, f in zip(Y, fitted))
    sst = sum((yy - ybar) ** 2 for yy in Y)
    df = n - k - 1
    if sst == 0:
        return {"n": n, "galat": "variabel terikat tidak bervariasi"}
    mse = sse / df
    coef = []
    for j, name in enumerate(["(konstanta)"] + list(names)):
        se = math.sqrt(max(inv[j][j] * mse, 0.0))
        t = beta[j] / se if se else None
        coef.append({"nama": name, "b": r4(beta[j]), "se": r4(se), "t": r4(t), "p": r4(p_t(t, df)) if t is not None else None})
    r2 = 1 - sse / sst
    f = ((sst - sse) / k) / mse if mse else None
    return {"n": n, "koefisien": coef, "r2": r4(r2), "r2_adj": r4(1 - (1 - r2) * (n - 1) / df), "F": r4(f), "df1": k, "df2": df,
            "p": r4(p_f(f, k, df)) if f is not None else None}


def run_plan(table, plan):
    """Jalankan rencana analisis. Mengembalikan daftar hasil (dengan galat per analisis bila ada)."""
    results = []
    for item in plan:
        jenis, var = item["jenis"], item["variabel"]
        res = {"id": item["id"], "jenis": jenis, "variabel": var, "kelompok": item.get("kelompok"), "alasan": item.get("alasan", "")}
        try:
            if jenis == "deskriptif":
                res["hasil"] = [{"variabel": v, **describe(table.num(v))} for v in var]
            elif jenis == "frekuensi":
                res["hasil"] = [{"variabel": v, **frequencies(table.cat(v))} for v in var]
            elif jenis == "korelasi":
                pairs = [(var[i], var[j]) for i in range(len(var)) for j in range(i + 1, len(var))]
                res["hasil"] = [{"x": a, "y": b, **pearson(table.num(a), table.num(b))} for a, b in pairs]
            elif jenis == "beda_rerata":
                res["hasil"] = group_compare(table.num(var[0]), table.cat(item["kelompok"]))
            elif jenis == "tabulasi_silang":
                res["hasil"] = crosstab(table.cat(var[0]), table.cat(var[1]))
            elif jenis == "regresi":
                res["hasil"] = regression(table.num(var[0]), [table.num(v) for v in var[1:]], var[1:])
        except (ValueError, ZeroDivisionError, statistics.StatisticsError) as exc:
            res["hasil"] = {"galat": "gagal dihitung: %s" % exc}
        results.append(res)
    return results


def numbers_in(obj, out=None):
    """Semua angka dalam struktur hasil (untuk memeriksa angka yang dikutip agen)."""
    out = set() if out is None else out
    if isinstance(obj, bool):
        return out
    if isinstance(obj, (int, float)):
        out.add(float(obj))
    elif isinstance(obj, dict):
        for v in obj.values():
            numbers_in(v, out)
    elif isinstance(obj, list):
        for v in obj:
            numbers_in(v, out)
    return out


# ambang dan patokan baku yang boleh disebut tanpa berasal dari hasil hitung (alpha, selang kepercayaan, patokan Cohen)
STANDARD_NUMBERS = {0.001, 0.01, 0.05, 0.1, 0.2, 0.3, 0.5, 0.8, 0.9, 0.95, 0.99}
NUM_RE = re.compile(r"(?<![\w.,])-?\d+[.,]\d{2,}(?![\w])")


def untraced_numbers(text, known):
    """Angka berdesimal ≥ 2 digit di teks yang tidak cocok dengan angka hasil hitung (setelah pembulatan)."""
    bad = []
    for m in NUM_RE.finditer(text or ""):
        tok = m.group(0)
        val = float(tok.replace(",", "."))
        places = len(re.split(r"[.,]", tok)[1])
        ok = any(abs(round(k, places) - val) < 10 ** (-places) / 2 + 1e-12 for k in known) or \
            any(abs(round(k * 100, places) - val) < 10 ** (-places) / 2 + 1e-12 for k in known)
        if not ok and tok not in bad:
            bad.append(tok)
    return bad


# ------------------------------------------------------------------ ukuran sampel
UJI_SAMPEL = {
    "beda_dua_rerata": "beda rerata dua kelompok independen (Cohen's d)",
    "korelasi": "korelasi Pearson (r)",
    "proporsi_satu": "estimasi satu proporsi dengan margin galat",
    "beda_dua_proporsi": "beda dua proporsi independen",
    "kualitatif": "kualitatif (saturasi, tidak dihitung dengan rumus)",
}


def sample_size(spec):
    """Hitung ukuran sampel dari spesifikasi desain. Mengembalikan dict hasil + rumus, atau galat."""
    uji = spec.get("uji")
    alpha = float(spec.get("alpha", 0.05))
    power = float(spec.get("power", 0.8))
    attr = float(spec.get("atrisi", 0) or 0)
    if not 0 < alpha < 0.5 or not 0.5 <= power < 1 or not 0 <= attr < 0.6:
        return {"galat": "alpha harus 0-0,5, power 0,5-0,99, atrisi 0-0,6"}
    za, zb = z_of(1 - alpha / 2), z_of(power)
    out = {"uji": uji, "alpha": alpha, "power": power, "atrisi": attr}
    if uji == "beda_dua_rerata":
        d = float(spec.get("effect_size") or 0)
        if d <= 0:
            return {"galat": "effect_size (Cohen's d) harus > 0"}
        per = 2 * ((za + zb) / d) ** 2 + za ** 2 / 4  # koreksi Guenther (1981) mendekati uji t
        out.update({"effect_size": d, "per_kelompok": math.ceil(per), "total": 2 * math.ceil(per),
                    "rumus": "n per kelompok = 2 × ((z₁₋α/₂ + z₁₋β) / d)² + z₁₋α/₂² / 4 (koreksi Guenther)"})
    elif uji == "korelasi":
        r = float(spec.get("effect_size") or 0)
        if not 0 < abs(r) < 1:
            return {"galat": "effect_size (r) harus di antara 0 dan 1"}
        c = 0.5 * math.log((1 + abs(r)) / (1 - abs(r)))
        n = ((za + zb) / c) ** 2 + 3
        out.update({"effect_size": r, "total": math.ceil(n), "rumus": "n = ((z₁₋α/₂ + z₁₋β) / C)² + 3, C = ½ ln((1+r)/(1−r))"})
    elif uji == "proporsi_satu":
        p = float(spec.get("p1") if spec.get("p1") is not None else 0.5)
        e = float(spec.get("margin") or 0)
        if not 0 < p < 1 or not 0 < e < 0.5:
            return {"galat": "p1 harus 0-1 dan margin 0-0,5"}
        n = za ** 2 * p * (1 - p) / e ** 2
        pop = spec.get("populasi_n")
        if pop:
            n = n / (1 + (n - 1) / float(pop))
        out.update({"p1": p, "margin": e, "total": math.ceil(n), "rumus": "n = z²·p(1−p) / E² (dengan koreksi populasi terbatas bila N diberikan)"})
    elif uji == "beda_dua_proporsi":
        p1, p2 = float(spec.get("p1") or 0), float(spec.get("p2") or 0)
        if not (0 < p1 < 1 and 0 < p2 < 1) or p1 == p2:
            return {"galat": "p1 dan p2 harus 0-1 dan berbeda"}
        pb = (p1 + p2) / 2
        per = (za * math.sqrt(2 * pb * (1 - pb)) + zb * math.sqrt(p1 * (1 - p1) + p2 * (1 - p2))) ** 2 / (p1 - p2) ** 2
        out.update({"p1": p1, "p2": p2, "per_kelompok": math.ceil(per), "total": 2 * math.ceil(per),
                    "rumus": "n per kelompok = (z₁₋α/₂√(2p̄q̄) + z₁₋β√(p₁q₁+p₂q₂))² / (p₁−p₂)²"})
    elif uji == "kualitatif":
        out.update({"total": None, "rumus": "tidak dihitung: ditentukan oleh saturasi data dan rujukan metodologis"})
        return out
    else:
        return {"galat": "uji ukuran sampel tidak dikenal: %s" % uji}
    if attr:
        if "per_kelompok" in out:
            # dibulatkan per kelompok lebih dulu supaya total = jumlah kelompok × n per kelompok yang direkrut
            out["per_kelompok_dengan_atrisi"] = math.ceil(out["per_kelompok"] / (1 - attr))
            out["total_dengan_atrisi"] = 2 * out["per_kelompok_dengan_atrisi"]
        else:
            out["total_dengan_atrisi"] = math.ceil(out["total"] / (1 - attr))
    return out


# ------------------------------------------------------------------ grafik SVG
def _esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def _svg(w, h, body, title):
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" width="%d" height="%d" role="img" aria-label="%s" '
            'font-family="system-ui, sans-serif" font-size="11"><rect width="100%%" height="100%%" fill="#ffffff"/>%s</svg>\n'
            % (w, h, w, h, _esc(title), body))


def bar_svg(labels, values, title, unit=""):
    w, h, left, top, bottom = 520, 300, 56, 30, 70
    vmax = max([v for v in values if v is not None] + [1e-9])
    bw = (w - left - 16) / max(1, len(values))
    parts = ['<text x="%d" y="18" font-weight="600" font-size="13">%s</text>' % (left, _esc(title))]
    parts.append('<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="#888"/>' % (left, h - bottom, w - 10, h - bottom))
    for i, (lab, v) in enumerate(zip(labels, values)):
        if v is None:
            continue
        bh = (h - top - bottom) * v / vmax
        x = left + i * bw + bw * 0.15
        parts.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="#3b6ea8"/>' % (x, h - bottom - bh, bw * 0.7, bh))
        parts.append('<text x="%.1f" y="%.1f" text-anchor="middle">%s%s</text>' % (x + bw * 0.35, h - bottom - bh - 4, _esc(r4(v)), unit))
        parts.append('<text x="%.1f" y="%d" text-anchor="end" transform="rotate(-35 %.1f %d)">%s</text>'
                     % (x + bw * 0.35, h - bottom + 14, x + bw * 0.35, h - bottom + 14, _esc(str(lab)[:22])))
    return _svg(w, h, "".join(parts), title)


def hist_svg(xs, title):
    xs = [x for x in xs if x is not None]
    if not xs:
        return None
    lo, hi = min(xs), max(xs)
    k = max(5, min(20, int(math.sqrt(len(xs))) + 1))
    width = (hi - lo) / k or 1.0
    counts = [0] * k
    for x in xs:
        counts[min(k - 1, int((x - lo) / width))] += 1
    labels = ["%s" % r4(lo + i * width) for i in range(k)]
    return bar_svg(labels, counts, title)


def scatter_svg(xs, ys, title, xl, yl):
    pts = [(x, y) for x, y in zip(xs, ys) if x is not None and y is not None][:2000]
    if len(pts) < 2:
        return None
    w, h, left, top, bottom = 520, 320, 56, 30, 46
    x0, x1 = min(p[0] for p in pts), max(p[0] for p in pts)
    y0, y1 = min(p[1] for p in pts), max(p[1] for p in pts)
    sx = (w - left - 16) / ((x1 - x0) or 1)
    sy = (h - top - bottom) / ((y1 - y0) or 1)
    parts = ['<text x="%d" y="18" font-weight="600" font-size="13">%s</text>' % (left, _esc(title)),
             '<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="#888"/>' % (left, h - bottom, w - 10, h - bottom),
             '<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="#888"/>' % (left, top, left, h - bottom),
             '<text x="%d" y="%d" text-anchor="middle">%s</text>' % ((left + w) // 2, h - 10, _esc(xl)),
             '<text x="14" y="%d" text-anchor="middle" transform="rotate(-90 14 %d)">%s</text>' % ((top + h - bottom) // 2, (top + h - bottom) // 2, _esc(yl))]
    for x, y in pts:
        parts.append('<circle cx="%.1f" cy="%.1f" r="2.5" fill="#3b6ea8" fill-opacity="0.6"/>' % (left + (x - x0) * sx, h - bottom - (y - y0) * sy))
    return _svg(w, h, "".join(parts), title)


def charts(table, results, folder):
    """Tulis grafik SVG untuk hasil analisis ke folder. Mengembalikan daftar {id, berkas, judul}."""
    os.makedirs(folder, exist_ok=True)
    out = []

    def put(name, svg, judul, aid):
        if not svg:
            return
        path = os.path.join(folder, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(svg)
        out.append({"analisis": aid, "berkas": os.path.join(os.path.basename(folder), name), "judul": judul})

    for res in results:
        h, aid = res.get("hasil"), res["id"]
        if isinstance(h, dict) and h.get("galat"):
            continue
        if res["jenis"] == "deskriptif":
            for i, v in enumerate(res["variabel"]):
                put("%s-%d-histogram.svg" % (aid, i + 1), hist_svg(table.num(v), "Sebaran %s" % v), "Sebaran %s" % v, aid)
        elif res["jenis"] == "frekuensi":
            for i, item in enumerate(h):
                rows = item.get("tabel", [])[:15]
                put("%s-%d-frekuensi.svg" % (aid, i + 1), bar_svg([r["nilai"] for r in rows], [r["n"] for r in rows], "Frekuensi %s" % item["variabel"]),
                    "Frekuensi %s" % item["variabel"], aid)
        elif res["jenis"] == "korelasi":
            for i, item in enumerate(h):
                if item.get("galat"):
                    continue
                put("%s-%d-sebaran.svg" % (aid, i + 1), scatter_svg(table.num(item["x"]), table.num(item["y"]), "%s vs %s" % (item["x"], item["y"]), item["x"], item["y"]),
                    "%s vs %s (r = %s)" % (item["x"], item["y"], dec(item["r"])), aid)
        elif res["jenis"] == "beda_rerata" and h.get("kelompok"):
            g = h["kelompok"]
            put("%s-rerata.svg" % aid, bar_svg([x["kelompok"] for x in g], [x.get("rerata") for x in g], "Rerata %s per %s" % (res["variabel"][0], res["kelompok"])),
                "Rerata %s per %s" % (res["variabel"][0], res["kelompok"]), aid)
        elif res["jenis"] == "regresi" and len(res["variabel"]) == 2:
            put("%s-regresi.svg" % aid, scatter_svg(table.num(res["variabel"][1]), table.num(res["variabel"][0]), "%s terhadap %s" % (res["variabel"][0], res["variabel"][1]),
                                                     res["variabel"][1], res["variabel"][0]), "%s terhadap %s" % (res["variabel"][0], res["variabel"][1]), aid)
    return out
