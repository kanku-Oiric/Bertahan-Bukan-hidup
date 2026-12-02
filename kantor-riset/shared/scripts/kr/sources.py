"""Registri sumber: penggabungan hasil pencarian, deduplikasi, status verifikasi, dan audit sitasi [S#]."""

import re
from urllib.parse import urlsplit

from . import config as C
from .util import norm_text

FILE = "sources.json"
CITE_RE = re.compile(r"\[(S\d+(?:\s*[,;]\s*S\d+)*)\]")


def load(run):
    return run.load(FILE, [])


def save(run, rows):
    run.save(FILE, rows)


def url_key(url):
    try:
        p = urlsplit(url.strip())
    except ValueError:
        return url.strip().lower()
    host = p.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    path = p.path.rstrip("/")
    q = "&".join(x for x in p.query.split("&") if x and not x.lower().startswith(("utm_", "fbclid", "gclid")))
    return host + path + (("?" + q) if q else "")


def keys_of(src):
    out = []
    if src.get("doi"):
        out.append("doi:" + src["doi"].strip().lower().replace("https://doi.org/", ""))
    if src.get("url"):
        out.append("url:" + url_key(src["url"]))
    out.append("judul:%s|%s" % (norm_text(src.get("judul", ""))[:120], src.get("tahun") or ""))
    return out


def merge(run, packet_id, sub_id, found):
    """Gabungkan sumber dari satu paket cari ke registri. Mengembalikan (baru, duplikat)."""
    rows = load(run)
    index = {}
    for s in rows:
        for k in keys_of(s):
            index[k] = s
    new, dup = 0, 0
    for f in found:
        hit = next((index[k] for k in keys_of(f) if k in index), None)
        if hit:
            dup += 1
            if packet_id not in hit["dari"]:
                hit["dari"].append(packet_id)
            if sub_id and sub_id not in hit["sub"]:
                hit["sub"].append(sub_id)
            known = {norm_text(t["kutipan"]) for t in hit["temuan"]}
            for t in f["temuan"]:
                if norm_text(t["kutipan"]) not in known:
                    hit["temuan"].append(dict(t, status="belum_dicek"))
            continue
        sid = "S%d" % (len(rows) + 1)
        src = {
            "id": sid,
            "judul": f["judul"].strip(),
            "penulis": f.get("penulis") or "",
            "tahun": f.get("tahun"),
            "penerbit": f.get("penerbit") or "",
            "jenis": f["jenis"],
            "url": f.get("url") or "",
            "doi": f.get("doi") or "",
            "metode": f.get("metode") or "",
            "relevansi": f.get("relevansi") or "",
            "catatan_kualitas": f.get("catatan_kualitas") or "",
            "temuan": [dict(t, status="belum_dicek") for t in f["temuan"]],
            "dari": [packet_id],
            "sub": [sub_id] if sub_id else [],
            "status": "belum_dicek",
            "catatan_cek": "",
        }
        rows.append(src)
        new += 1
        for k in keys_of(src):
            index[k] = src
    save(run, rows)
    return new, dup


def usable(rows):
    return [s for s in rows if s["status"] in C.SUMBER_DIPAKAI]


def compact(rows, with_temuan=True):
    """Ringkasan sumber untuk paket (tanpa catatan internal)."""
    out = []
    for s in usable(rows):
        e = {"id": s["id"], "judul": s["judul"], "penulis": s["penulis"], "tahun": s["tahun"], "jenis": s["jenis"],
             "penerbit": s["penerbit"], "url": s["url"], "status": s["status"], "metode": s["metode"]}
        if with_temuan:
            e["temuan"] = [{"klaim": t["klaim"], "kutipan": t["kutipan"]} for t in s["temuan"] if t.get("status") != "tidak_cocok"]
        out.append(e)
    return out


def cited_ids(text):
    out = []
    for m in CITE_RE.finditer(text or ""):
        for part in re.split(r"\s*[,;]\s*", m.group(1)):
            if part not in out:
                out.append(part)
    return out


def stray_ids(text):
    """Pola S# yang tidak ditulis dalam kurung siku (mis. 'S3' atau '(S3)')."""
    bare = set(re.findall(r"(?<![\w\[,; ])S\d+\b", CITE_RE.sub("", text or "")))
    return sorted(bare)


def audit(texts, rows):
    """Audit sitasi untuk laporan: sumber yang dikutip, yang tidak ada, dan yang tidak terverifikasi."""
    by_id = {s["id"]: s for s in rows}
    cited = []
    for t in texts:
        for sid in cited_ids(t):
            if sid not in cited:
                cited.append(sid)
    missing = [sid for sid in cited if sid not in by_id]
    excluded = [sid for sid in cited if sid in by_id and by_id[sid]["status"] not in C.SUMBER_DIPAKAI]
    unverified = [sid for sid in cited if sid in by_id and by_id[sid]["status"] in ("tidak_dapat_diakses", "belum_dicek")]
    return {"dikutip": cited, "tidak_ada": missing, "dikeluarkan": excluded, "belum_terverifikasi": unverified}
