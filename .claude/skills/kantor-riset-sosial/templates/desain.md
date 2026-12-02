## Tugas: rancang desain penelitian

Rancang penelitian yang menjawab pertanyaan riset di brief, berdasar sumber di data masukan dan praktik baik bidang kantor ini.

- `tujuan`, `pendekatan` (`kuantitatif`, `kualitatif`, atau `campuran`), `desain` (mis. eksperimen acak, kuasi-eksperimen, survei potong-lintang, kohort, studi kasus, etnografi).
- `hipotesis`: untuk pendekatan kuantitatif atau campuran minimal satu. Setiap butir: `id` (H1, ...), `teks`, `arah` (`positif`, `negatif`, `beda`, atau `tidak_berarah`).
- `variabel`: setiap butir `nama`, `peran` (`independen`, `dependen`, `kontrol`, `moderator`, `mediator`), `definisi_operasional`, `skala` (`nominal`, `ordinal`, `interval`, `rasio`). Untuk kualitatif boleh berisi fokus kajian dengan `peran` `fokus` dan `skala` `kualitatif`.
- `populasi` dan `teknik_sampel`.
- `ukuran_sampel`: **jangan menghitung sendiri.** Isi parameternya; mesin kantor yang menghitung dengan rumus baku.
  - `uji`: salah satu dari {{UJI_SAMPEL}}.
  - `effect_size`: Cohen's d untuk `beda_dua_rerata`, r untuk `korelasi`; `null` untuk uji lain.
  - `p1`, `p2`: proporsi yang diharapkan (untuk uji proporsi); `margin`: margin galat untuk `proporsi_satu`; `populasi_n`: ukuran populasi bila terbatas (boleh `null`).
  - `alpha` (biasanya 0,05), `power` (biasanya 0,8), `atrisi` (perkiraan proporsi responden yang hilang, 0–0,6).
  - `alasan`: dari mana nilai efek atau proporsi itu diambil, dengan sitasi `[S#]` bila dari sumber.
- `instrumen`: setiap butir `nama`, `mengukur`, `sumber` (id sumber bila instrumen sudah tervalidasi di literatur, boleh kosong), `catatan`.
- `prosedur`: langkah pengumpulan data, berurutan.
- `rencana_analisis`: uji atau teknik analisis yang dipakai untuk setiap hipotesis atau fokus.
- `ancaman_validitas`: setiap butir `ancaman` dan `mitigasi` (validitas internal, eksternal, konstruk, statistik).
- `etika`: persetujuan, kerahasiaan, risiko, populasi rentan, izin komite etik.
- `jadwal`: setiap butir `tahap` dan `durasi`.

Tulis sitasi sebagai `[S#]` dan hanya pakai id yang ada di data masukan.
