# Format keluaran paket

Setiap `output.json` wajib memuat `packet_id` dan `input_hash` persis seperti di paketnya. Paket sendiri memuat contoh lengkap; ringkasan di bawah untuk rujukan.

| Paket | Kunci utama |
|---|---|
| `brief` | `judul`, `pertanyaan_riset`, `lingkup`, `di_luar_lingkup[]`, `istilah_kunci[{istilah, definisi}]`, `sub_pertanyaan[{id Q#, teks, spesialis, kata_kunci[]}]`, `kriteria_sumber`, `catatan_etika`; untuk analisis juga `rencana_analisis[{id A#, jenis, variabel[], kelompok, alasan}]` |
| `cari` | `sumber[{judul, penulis, tahun, penerbit, jenis, url, doi, temuan[{klaim, kutipan ≤ 400 karakter, lokasi}], metode, relevansi, catatan_kualitas, diakses}]`, `kueri[]`, `kesenjangan` |
| `cek` | `hasil[{id S#, status, dibuka, temuan[{indeks, cocok}], catatan}]`, satu per sumber |
| `analisis` | `jawaban[{sub, ringkasan, poin[{teks, sumber[], kekuatan}], ketidakpastian}]`, `catatan_lintas` |
| `peta` | `tema[]`, `konsensus[]`, `perdebatan[{isu, posisi[≥ 2]}]`, `studi[]`, `kesenjangan[]` |
| `desain` | `tujuan`, `pendekatan`, `desain`, `hipotesis[]`, `variabel[]`, `populasi`, `teknik_sampel`, `ukuran_sampel{uji, effect_size, p1, p2, margin, populasi_n, alpha, power, atrisi, alasan}`, `instrumen[]`, `prosedur[]`, `rencana_analisis[]`, `ancaman_validitas[]`, `etika[]`, `jadwal[]` |
| `tafsir` | `temuan[{analisis A#, ringkasan, makna, keterbatasan}]`, `kesimpulan`, `saran_lanjutan[]` |
| `tulis` | `judul`, `ringkasan_eksekutif`, `bagian[{judul, isi}]` (3–10), `keterbatasan[]`, `kesimpulan` |
| `review` | `skor{relevansi, dukungan_bukti, ketepatan_sitasi, metodologi, keseimbangan, kejelasan, kejujuran_keterbatasan}` (1–5), `masalah[{id M#, lokasi, masalah, tingkat, saran}]`, `keputusan_pengulas`, `catatan` |
| `revisi` | seperti `tulis`, ditambah `tanggapan[{id, status diperbaiki/ditolak, penjelasan}]` untuk setiap masalah kritis/mayor |

## Jenis analisis data (`rencana_analisis.jenis`)

| Jenis | Variabel | Keluaran mesin |
|---|---|---|
| `deskriptif` | 1–10 numerik | n, rerata, SD, median, Q1, Q3, min, maks; histogram |
| `frekuensi` | 1–10 kategorik | jumlah dan persen; grafik batang |
| `korelasi` | 2–6 numerik | Pearson r, r², t, df, p, IK 95% (Fisher z) per pasangan; diagram sebar |
| `beda_rerata` | 1 numerik + `kelompok` kategorik | Welch t, df, p, Cohen's d (2 kelompok) atau ANOVA satu arah F, p, η²; grafik rerata |
| `tabulasi_silang` | 2 kategorik | tabel, χ², df, p, Cramér's V, peringatan frekuensi harapan < 5 |
| `regresi` | 1 terikat + 1–5 prediktor numerik | koefisien, SE, t, p, R², R² disesuaikan, F |

## Uji ukuran sampel (`desain.ukuran_sampel.uji`)

`beda_dua_rerata` (Cohen's d, dengan koreksi Guenther), `korelasi` (r, transformasi Fisher), `proporsi_satu` (p dan margin galat, koreksi populasi terbatas opsional), `beda_dua_proporsi` (p₁, p₂), `kualitatif` (tidak dihitung; saturasi). Semua menerima `alpha`, `power`, dan `atrisi`.
