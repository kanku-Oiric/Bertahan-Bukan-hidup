# Alur kerja Kantor Riset

Mesin (`scripts/kantor.py`) menjalankan state machine berikut. Setiap tahap membuat paket kerja untuk staf yang sesuai. Tahap berikutnya dimulai saat tidak ada paket pending di tahap itu.

| Tahap | Staf (lihat `office.json` → `peran`) | Paket | Keputusan mesin |
|---|---|---|---|
| `brief` | kepala | 1 | Brief gagal → **terblokir** (`retry`). Untuk analisis data, mesin lebih dulu menyalin data ke `data/` dan membuat `data_profil.json`. |
| `cari` | spesialis tiap sub-pertanyaan | 1 per sub-pertanyaan | Sumber digabung ke `sources.json` (dedup DOI/URL/judul). Tanpa sumber sama sekali → **terblokir**. |
| `cek` | pemeriksa sumber | 1 per 6–10 sumber | Status: terverifikasi, sebagian (temuan tak cocok dibuang), tidak_cocok (dikeluarkan), tidak_dapat_diakses (dipakai dengan tanda). Tak ada sumber terpakai → **terblokir**. |
| `hitung` | analis data (mesin) | 0 | Hanya untuk `analisis`: menjalankan `rencana_analisis` dari brief → `hasil_analisis.json` + `grafik/*.svg`. |
| `analisis` | spesialis | 1 per spesialis | Hanya `laporan`. Semua gagal → terblokir; sebagian gagal → dicatat. |
| `peta` | metodolog | 1 | Hanya `tinjauan`. Gagal → penulis bekerja dari sumber (dicatat). |
| `desain` | metodolog | 1 | Hanya `desain`. Mesin menghitung ukuran sampel → `ukuran_sampel.json`. Gagal → terblokir. |
| `tafsir` | analis data | 1 | Hanya `analisis`. Angka berdesimal harus cocok dengan hasil hitung. Gagal → penulis memakai hasil mentah. |
| `tulis` | kepala | 1 | Draf → `draf.json`. Gagal → terblokir. |
| `review` | pengulas | 1 per putaran | Revisi bila ada masalah kritis/mayor atau rerata skor < 3,5, dan batas putaran (`kedalaman`) belum habis. |
| `revisi` | kepala | 1 per putaran | Harus menanggapi setiap masalah kritis/mayor. Setelah revisi selalu ada review lagi. |
| `selesai` | — | 0 | `report.md` + `report.json` disusun mesin. |

`cari` dan `cek` dilewati bila `bukti=internal`. Untuk `analisis`, keduanya hanya berjalan bila `konteks=ya`.

## Checkpoint dan kegagalan

- Semua state ada di `state.json` di direktori run. `next` idempoten: aman dijalankan kapan saja.
- Output yang gagal validasi dipindah ke `output.rejected.N.json` dan paketnya diulang dengan daftar galat. Setelah 3 kali, paket ditinggalkan.
- `abandon` meninggalkan paket secara eksplisit. Fallback dan dampaknya tercatat sebagai `flags` dan peringatan di laporan.
- `retry` membuka lagi paket yang ditinggalkan di tahap yang terblokir.

## Integritas

`ledger.jsonl` mencatat setiap kejadian dengan hash berantai. `verify` memeriksa rantai itu, hash setiap output paket, hash `report.md`, keabsahan semua sitasi, dan hash salinan data.
