## Tugas: cari sumber untuk satu sub-pertanyaan

Cari **{{SUMBER_MIN}}–{{SUMBER_MAX}} sumber** yang paling kuat dan relevan untuk sub-pertanyaan **{{SUB_ID}}** di data masukan. Ikuti `kriteria_sumber` dari brief dan hierarki bukti kantor.

Untuk setiap sumber:

- `judul`, `penulis` (teks; nama penulis atau lembaga), `tahun` (bilangan, atau `null` bila memang tidak ada), `penerbit` (jurnal, penerbit, atau lembaga).
- `jenis`: salah satu dari {{JENIS_SUMBER}}.
- `url` (wajib, `https://...` yang Anda buka) dan `doi` bila ada (boleh `null`).
- `temuan`: 1–5 butir. Setiap butir: `klaim` (temuan dengan kata-kata Anda), `kutipan` (salinan kata per kata dari sumber, maksimal 400 karakter, yang mendukung klaim itu), dan `lokasi` (halaman, bagian, tabel, atau paragraf).
- `metode`: desain studi dan sampel bila sumber itu studi empiris (mis. "survei nasional, n = 12.000"); kosongkan bila bukan.
- `relevansi`: mengapa sumber ini menjawab sub-pertanyaan.
- `catatan_kualitas`: kekuatan dan kelemahan sumber (peer-review, ukuran sampel, konflik kepentingan, usia data).
- `diakses`: `true` bila Anda membuka halamannya.

Juga isi `kueri` (kueri pencarian yang Anda pakai) dan `kesenjangan` (apa yang tidak Anda temukan atau bukti yang masih tipis).

Jangan mencantumkan sumber yang tidak Anda buka. Bila sumber yang layak lebih sedikit dari batas minimal, cantumkan yang ada saja dan jelaskan di `kesenjangan`.
