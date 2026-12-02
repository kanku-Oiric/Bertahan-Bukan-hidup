# kantor-riset/ — sumber bersama Kantor Riset

Folder ini sumber kedua skill `kantor-riset-sosial` dan `kantor-riset-sains`. Skill di `.claude/skills/kantor-riset-*/` adalah hasil susun: **jangan diedit langsung**. Ubah sumber di sini, lalu jalankan:

```bash
python3 kantor-riset/build.py           # susun ulang kedua skill
python3 kantor-riset/build.py --check   # pastikan skill sama persis dengan sumber (dipakai CI)
```

| Lokasi | Isi |
|---|---|
| `shared/scripts/kantor.py` | CLI mesin (pengatur deterministik, tanpa LLM, hanya pustaka standar) |
| `shared/scripts/kr/` | state dan ledger (`store`), alur tahap (`pipeline`), paket (`packets`), validasi (`validate`), sumber (`sources`), statistik dan ukuran sampel (`stats`), laporan dan verifikasi (`report`), halaman kantor (`page`) |
| `shared/scripts/selftest.py` | uji end-to-end dengan agen sintetis |
| `shared/templates/` | paket kerja per tahap (`brief.md` … `revisi.md`) dan `kantor.html` |
| `shared/references/` | `alur.md`, `format.md` |
| `SKILL.template.md`, `README.template.md` | diisi per kantor dari `office.json` |
| `offices/<id>/office.json` | staf (karakter Gobyet, label, keahlian, animasi kerja), peran per tahap, tata letak meja, hierarki bukti, metode, etika |
| `preview/` | gambar kantor untuk README repo |

Sprite Gobyet disalin oleh `build.py` dari `.claude/skills/argument-battle-royale/assets/gobyet/` (hanya karakter dan state yang dipakai staf). Menambah kantor baru cukup dengan folder `offices/<id>/office.json` baru; `build.py` menyusunnya menjadi `.claude/skills/kantor-riset-<id>/`.

Uji browser halaman kantor: `node .github/scripts/e2e_kantor.js` (butuh Playwright).
