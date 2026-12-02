"""Laporan akhir (report.md + report.json) dan verifikasi integritas run."""

import datetime as _dt
import os
import statistics

from . import config as C
from . import office as O
from . import sources as SRC
from . import stats as ST
from .util import atomic_write_text, canonical_json, read_jsonl, sha256_file, sha256_text


def _cell(x):
    return str(x if x is not None else "-").replace("|", "\\|").replace("\n", " ")


def _table(head, rows):
    out = ["| " + " | ".join(head) + " |", "|" + "|".join("---" for _ in head) + "|"]
    out += ["| " + " | ".join(_cell(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def _num(x):
    if x is None:
        return "-"
    if isinstance(x, float):
        return ("%.4g" % x).replace(".", ",") if abs(x) < 1e6 else ("%.0f" % x)
    return str(x)


def _bib(s):
    who = s.get("penulis") or s.get("penerbit") or "Tanpa penulis"
    year = s.get("tahun") or "t.t."
    parts = ["**%s.** %s (%s). *%s*." % (s["id"], who, year, s["judul"])]
    if s.get("penerbit") and s.get("penerbit") != who:
        parts.append("%s." % s["penerbit"])
    if s.get("doi"):
        parts.append("doi:%s." % s["doi"])
    if s.get("url"):
        parts.append("<%s>" % s["url"])
    note = C.STATUS_SUMBER.get(s["status"], s["status"])
    parts.append("— %s; %s." % (C.JENIS_SUMBER.get(s["jenis"], s["jenis"]), note))
    return " ".join(parts)


def _analysis_md(res):
    h = res.get("hasil")
    head = "### %s · %s (%s)" % (res["id"], res["jenis"].replace("_", " "), ", ".join(res["variabel"]) + (" × " + res["kelompok"] if res.get("kelompok") else ""))
    lines = [head, ""]
    if isinstance(h, dict) and h.get("galat"):
        return "\n".join(lines + ["Tidak dapat dihitung: %s." % h["galat"], ""])
    j = res["jenis"]
    if j == "deskriptif":
        lines.append(_table(["Variabel", "n", "Rerata", "SD", "Median", "Q1", "Q3", "Min", "Maks"],
                            [[x["variabel"], x.get("n"), _num(x.get("rerata")), _num(x.get("sd")), _num(x.get("median")), _num(x.get("q1")),
                              _num(x.get("q3")), _num(x.get("min")), _num(x.get("maks"))] for x in h]))
    elif j == "frekuensi":
        for x in h:
            lines += ["**%s** (n = %s, hilang %s)" % (x["variabel"], x["n"], x["hilang"]), "",
                      _table(["Kategori", "n", "%"], [[r["nilai"], r["n"], _num(r["persen"])] for r in x["tabel"][:30]]), ""]
    elif j == "korelasi":
        lines.append(_table(["X", "Y", "n", "r", "IK 95%", "t", "df", "p"],
                            [[x["x"], x["y"], x.get("n"), _num(x.get("r")), ("%s s.d. %s" % (_num(x["ci95"][0]), _num(x["ci95"][1]))) if x.get("ci95") else "-",
                              _num(x.get("t")), x.get("df"), ST.fmt_p(x.get("p"))] if not x.get("galat") else [x["x"], x["y"], x.get("n"), x["galat"], "", "", "", ""]
                             for x in h]))
    elif j == "beda_rerata":
        lines.append(_table(["Kelompok", "n", "Rerata", "SD"], [[g["kelompok"], g.get("n"), _num(g.get("rerata")), _num(g.get("sd"))] for g in h["kelompok"]]))
        lines.append("")
        if h.get("uji") == "Welch t":
            lines.append("Uji Welch t: t = %s, df = %s, %s, selisih rerata = %s, Cohen's d = %s." % (
                _num(h["t"]), _num(h["df"]), ST.p_text(h["p"]), _num(h["selisih"]), _num(h["cohen_d"])))
        else:
            lines.append("ANOVA satu arah: F(%s, %s) = %s, %s, η² = %s." % (h["df1"], h["df2"], _num(h["F"]), ST.p_text(h["p"]), _num(h["eta2"])))
    elif j == "tabulasi_silang":
        lines.append(_table([res["variabel"][0] + " \\ " + res["variabel"][1]] + [str(c) for c in h["kolom"]],
                            [[r] + row for r, row in zip(h["baris"], h["tabel"])]))
        lines += ["", "χ²(%s) = %s, %s, Cramér's V = %s, n = %s." % (h["df"], _num(h["chi2"]), ST.p_text(h["p"]), _num(h["cramer_v"]), h["n"])]
        if h.get("peringatan"):
            lines.append("⚠ %s." % h["peringatan"])
    elif j == "regresi":
        lines.append(_table(["Prediktor", "b", "SE", "t", "p"], [[c["nama"], _num(c["b"]), _num(c["se"]), _num(c["t"]), ST.fmt_p(c["p"])] for c in h["koefisien"]]))
        lines += ["", "n = %s, R² = %s, R² disesuaikan = %s, F(%s, %s) = %s, %s." % (
            h["n"], _num(h["r2"]), _num(h["r2_adj"]), h["df1"], h["df2"], _num(h["F"]), ST.p_text(h["p"]))]
    return "\n".join(lines + [""])


def _desain_md(des, ss):
    lines = ["## Ringkasan desain (disusun mesin dari rancangan metodolog)", ""]
    lines.append("**Pendekatan:** %s · **Desain:** %s" % (des["pendekatan"], des["desain"]))
    lines.append("")
    if des.get("hipotesis"):
        lines += ["**Hipotesis**", "", _table(["Id", "Hipotesis", "Arah"], [[h["id"], h["teks"], h["arah"]] for h in des["hipotesis"]]), ""]
    lines += ["**Variabel**", "", _table(["Variabel", "Peran", "Definisi operasional", "Skala"],
                                          [[v["nama"], v["peran"], v["definisi_operasional"], v["skala"]] for v in des["variabel"]]), ""]
    lines += ["**Ukuran sampel** (dihitung mesin, bukan perkiraan agen)", ""]
    if not ss:
        lines.append("Tidak tersedia.")
    elif ss.get("galat"):
        lines.append("Tidak dapat dihitung: %s." % ss["galat"])
    elif ss.get("total") is None:
        lines.append("Pendekatan kualitatif: %s. Alasan metodolog: %s" % (ss["rumus"], des["ukuran_sampel"].get("alasan", "")))
    else:
        rows = [["Uji", ST.UJI_SAMPEL.get(ss["uji"], ss["uji"])], ["α", _num(ss["alpha"])], ["Power (1−β)", _num(ss["power"])]]
        for key, label in (("effect_size", "Ukuran efek"), ("p1", "p₁"), ("p2", "p₂"), ("margin", "Margin galat")):
            if ss.get(key) is not None:
                rows.append([label, _num(ss[key])])
        if ss.get("per_kelompok"):
            rows.append(["n per kelompok", ss["per_kelompok"]])
        rows.append(["n total", ss["total"]])
        if ss.get("atrisi"):
            rows.append(["n total setelah perkiraan atrisi %s" % _num(ss["atrisi"]), ss.get("total_dengan_atrisi")])
        lines += [_table(["Parameter", "Nilai"], rows), "", "Rumus: %s. Dasar ukuran efek: %s" % (ss["rumus"], des["ukuran_sampel"].get("alasan", ""))]
    lines.append("")
    return "\n".join(lines)


def build(run, office):
    cfg, st = run.cfg, run.state
    draft = run.load("draf.json") or {}
    brief = run.load("brief.json") or {}
    rows = SRC.load(run)
    reviews = []
    for i in range(1, st["review_round"] + 1):
        r = run.load("review_%d.json" % i)
        if r:
            reviews.append((i, r))
    texts = [draft.get("ringkasan_eksekutif", ""), draft.get("kesimpulan", "")] + [b["isi"] for b in draft.get("bagian", [])] + list(draft.get("keterbatasan", []))
    audit = SRC.audit(texts, rows)
    cited = set(audit["dikutip"])
    md = ["# %s" % draft.get("judul", brief.get("judul", "Laporan")), ""]
    md.append("*%s · %s · %s*" % (office["nama"], C.JENIS[cfg["jenis"]], _dt.date.today().isoformat()))
    md += ["", "> **Permintaan:** %s" % cfg["permintaan"], ">", "> **Pertanyaan riset:** %s" % brief.get("pertanyaan_riset", "-"), ""]
    warn = []
    if cfg["bukti"] == "internal":
        warn.append("Mode bukti internal: tidak ada penelusuran sumber web; klaim belum didukung sumber yang dapat dicek.")
    if audit["belum_terverifikasi"]:
        warn.append("Sumber %s dikutip tetapi belum terverifikasi isinya oleh pemeriksa." % ", ".join(audit["belum_terverifikasi"]))
    for f in st["flags"]:
        if f["code"] in ("review_belum_lulus", "review_gagal", "revisi_gagal", "analisis_sebagian", "cari_sebagian", "cek_sebagian", "tafsir_gagal", "peta_gagal"):
            warn.append(f["detail"][0].upper() + f["detail"][1:] + ".")
    if warn:
        md += ["> ⚠ " + w for w in warn] + [""]
    md += ["## Ringkasan eksekutif", "", draft.get("ringkasan_eksekutif", "-"), ""]
    for b in draft.get("bagian", []):
        md += ["## %s" % b["judul"], "", b["isi"].strip(), ""]
    if cfg["jenis"] == "desain":
        done = [run.packet_output(p["id"]) for p in run.packets_for("desain") if p["status"] == "done"]
        if done:
            md.append(_desain_md(done[-1], run.load("ukuran_sampel.json")))
    if cfg["jenis"] == "analisis":
        h = run.load("hasil_analisis.json") or {}
        md += ["## Hasil hitung (disusun mesin dari data)", "",
               "Semua angka di bagian ini dihitung langsung dari data oleh mesin kantor (sha256 data: `%s`). Data mentah tidak dikirim ke agen; agen hanya menerima ringkasan hasil." % (st.get("data_sha256") or "-")[:16], ""]
        for res in h.get("hasil", []):
            md.append(_analysis_md(res))
        for g in h.get("grafik", []):
            md.append("- Grafik: [%s](%s)" % (g["judul"], g["berkas"]))
        md.append("")
    md += ["## Keterbatasan", ""] + ["- %s" % k for k in draft.get("keterbatasan", [])] + [""]
    md += ["## Kesimpulan", "", draft.get("kesimpulan", "-"), ""]
    if rows:
        md += ["## Daftar sumber", ""]
        used = [s for s in rows if s["id"] in cited]
        other = [s for s in rows if s["id"] not in cited and s["status"] in C.SUMBER_DIPAKAI]
        dropped = [s for s in rows if s["status"] not in C.SUMBER_DIPAKAI]
        md += ["- %s" % _bib(s) for s in used]
        if other:
            md += ["", "**Sumber lain yang ditemukan tetapi tidak dikutip:**", ""] + ["- %s" % _bib(s) for s in other]
        if dropped:
            md += ["", "**Dikeluarkan setelah pemeriksaan:**", ""] + ["- %s %s" % (_bib(s), ("Catatan pemeriksa: %s" % s["catatan_cek"]) if s["catatan_cek"] else "") for s in dropped]
        md.append("")
    md += ["## Proses kantor", ""]
    team = []
    for p in sorted(st["packets"].values(), key=lambda p: p["id"]):
        if p["status"] == "done" and p["staf"] not in team:
            team.append(p["staf"])
    md.append("- **Tim:** " + ", ".join("%s (%s)" % (O.staf_label(office, s), office["staf"][s]["char"]) for s in team))
    md.append("- **Paket kerja:** %d selesai, %d ditinggalkan." % (sum(1 for p in st["packets"].values() if p["status"] == "done"),
                                                                    sum(1 for p in st["packets"].values() if p["status"] == "abandoned")))
    if rows:
        cnt = {}
        for s in rows:
            cnt[s["status"]] = cnt.get(s["status"], 0) + 1
        md.append("- **Sumber:** %d ditemukan; " % len(rows) + ", ".join("%d %s" % (n, C.STATUS_SUMBER[k]) for k, n in sorted(cnt.items())) + ".")
    md.append("- **Audit sitasi:** %d sumber dikutip; tidak ada di registri: %s; dikutip padahal dikeluarkan: %s." % (
        len(audit["dikutip"]), ", ".join(audit["tidak_ada"]) or "tidak ada", ", ".join(audit["dikeluarkan"]) or "tidak ada"))
    if reviews:
        md += ["", "**Review** (skor 1–5 per putaran)", "",
               _table(["Kriteria"] + ["Putaran %d" % i for i, _ in reviews], [[k.replace("_", " ")] + [r["skor"][k] for _, r in reviews] for k in C.KRITERIA_REVIEW]),
               ""]
        last = reviews[-1][1]
        left = [m for m in last["masalah"] if m["tingkat"] in ("kritis", "mayor")]
        md.append("Catatan pengulas terakhir: %s" % last["catatan"])
        if left:
            md += ["", "Masalah kritis/mayor yang tercatat pada review terakhir:", ""] + ["- **%s** (%s, %s): %s" % (m["id"], m["tingkat"], m["lokasi"], m["masalah"]) for m in left]
        md.append("")
    md += ["", "---", "", "*Disusun oleh agen AI %s. Hasil riset ini membantu, bukan menggantikan, telaah ahli: periksa sumber penting secara langsung sebelum dipakai untuk keputusan.*" % office["nama"], ""]
    text = "\n".join(md)
    atomic_write_text(run.path("report.md"), text)
    rep = {
        "kantor": office["id"], "jenis": cfg["jenis"], "permintaan": cfg["permintaan"], "judul": draft.get("judul"),
        "pertanyaan_riset": brief.get("pertanyaan_riset"), "ringkasan_eksekutif": draft.get("ringkasan_eksekutif"),
        "bagian": draft.get("bagian"), "keterbatasan": draft.get("keterbatasan"), "kesimpulan": draft.get("kesimpulan"),
        "sumber": rows, "audit_sitasi": audit,
        "review": [{"putaran": i, "skor": r["skor"], "rerata": round(statistics.fmean(r["skor"].values()), 2),
                    "masalah": r["masalah"], "catatan": r["catatan"]} for i, r in reviews],
        "flags": st["flags"], "peringatan": warn,
        "hasil_analisis": run.load("hasil_analisis.json"), "ukuran_sampel": run.load("ukuran_sampel.json"),
        "report_md_sha256": sha256_file(run.path("report.md")),
    }
    run.save("report.json", rep)
    run.log("report_built", {"report_md_sha256": rep["report_md_sha256"], "audit": audit})
    return rep


def verify(run):
    """Periksa integritas: rantai ledger, hash output paket, hash laporan, audit sitasi."""
    checks = []
    rows = read_jsonl(run.ledger_path)
    prev, ok = "0" * 64, True
    for i, e in enumerate(rows):
        h = sha256_text(prev + canonical_json({k: e[k] for k in ("seq", "ts", "event", "data", "prev")}))
        if e["prev"] != prev or e["hash"] != h or e["seq"] != i:
            ok = False
            checks.append({"check": "ledger", "ok": False, "detail": "rantai putus di entri %d" % i})
            break
        prev = e["hash"]
    if ok:
        checks.append({"check": "ledger", "ok": True, "detail": "%d entri" % len(rows)})
    bad = []
    for pid, rec in run.state["packets"].items():
        if rec["status"] == "done":
            path = run.packet_output_path(pid)
            if not os.path.exists(path) or sha256_file(path) != rec.get("output_sha256"):
                bad.append(pid)
    checks.append({"check": "output_paket", "ok": not bad, "detail": ("berubah atau hilang: " + ", ".join(bad)) if bad else "semua cocok"})
    rep = run.load("report.json")
    if run.state["phase"] == "selesai":
        same = rep is not None and os.path.exists(run.path("report.md")) and sha256_file(run.path("report.md")) == rep.get("report_md_sha256")
        checks.append({"check": "laporan", "ok": same, "detail": "report.md cocok dengan report.json" if same else "report.md berubah sejak dibuat"})
        if rep:
            a = rep["audit_sitasi"]
            clean = not a["tidak_ada"] and not a["dikeluarkan"]
            checks.append({"check": "sitasi", "ok": clean, "detail": "semua sitasi menunjuk sumber yang sah" if clean else
                           "tidak ada: %s; dikeluarkan: %s" % (a["tidak_ada"], a["dikeluarkan"])})
    if run.cfg["jenis"] == "analisis" and run.state.get("data_sha256"):
        copy = run.path("data", "masukan" + os.path.splitext(run.cfg["data"])[1].lower())
        same = os.path.exists(copy) and sha256_file(copy) == run.state["data_sha256"]
        checks.append({"check": "data", "ok": same, "detail": "salinan data cocok" if same else "salinan data berubah"})
    return {"ok": all(c["ok"] for c in checks), "checks": checks}
