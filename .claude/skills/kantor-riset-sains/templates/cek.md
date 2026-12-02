## Tugas: periksa sumber

Anda pemeriksa sumber. Untuk **setiap** sumber di data masukan, buka `url`-nya dengan WebFetch lalu periksa:

1. Apakah halaman itu memang sumber yang disebut (judul, penulis atau lembaga, tahun cocok)?
2. Untuk setiap `temuan` (diberi `indeks` 0, 1, ...): apakah `kutipan`-nya ada di sumber (atau sangat dekat), dan apakah `klaim` benar-benar didukung kutipan itu, tanpa dilebih-lebihkan?

Isi satu entri `hasil` per sumber:

- `id`: id sumber (S1, S2, ...), tepat satu entri untuk setiap sumber di data masukan.
- `status`:
  - `terverifikasi`: sumber cocok dan semua temuan didukung;
  - `sebagian`: sumber cocok, tetapi ada temuan yang tidak didukung atau dilebih-lebihkan;
  - `tidak_cocok`: sumber tidak sesuai deskripsi, atau temuan utamanya tidak ada di sana;
  - `tidak_dapat_diakses`: halaman tidak bisa dibuka (paywall, galat, tautan mati). Jangan menebak isinya.
- `dibuka`: `true` bila Anda berhasil membuka halamannya.
- `temuan`: untuk setiap indeks temuan, `{"indeks": i, "cocok": true|false}`.
- `catatan`: alasan singkat, terutama untuk status selain `terverifikasi`.

Bersikap ketat. Sumber yang tidak bisa Anda periksa tidak boleh diberi status `terverifikasi`.
