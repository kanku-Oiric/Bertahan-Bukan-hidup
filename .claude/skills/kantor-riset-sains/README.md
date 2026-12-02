# Kantor Riset Sains

*Hipotesis, data, dan bukti yang bisa diuji ulang.*

Skill Claude untuk riset bidang **ilmu alam, matematika, teknik, dan sains komputasi: fisika, kimia, biologi, kesehatan, ilmu bumi dan lingkungan, teknologi**. Permintaan Anda dikerjakan oleh tim agen AI yang masing-masing punya meja, keahlian, dan karakter Gobyet sendiri. Kerjanya bisa ditonton live di kantor pixel art: pegawai yang sedang bekerja memutar animasi kerjanya, umpan aktivitas menunjukkan siapa menemukan apa, dan laporan akhir tampil di halaman yang sama.

Ada dua kantor: **Kantor Riset Sains** (skill `kantor-riset-sains`) dan **Kantor Riset Sosial** (skill `kantor-riset-sosial`). Keduanya memakai mesin yang sama, dengan pegawai, hierarki bukti, metode, dan etika yang berbeda.

## Cara memakai

Di Claude Code (repositori ini), atau setelah zip skill diunggah ke Claude.ai:

```
/kantor-riset-sains Seberapa kuat bukti bahwa mikroplastik berbahaya bagi kesehatan manusia?
```

Contoh lain:

- Seberapa kuat bukti bahwa mikroplastik berbahaya bagi kesehatan manusia?
- Tinjau literatur tentang baterai natrium-ion sebagai pengganti litium-ion.
- Rancang eksperimen untuk menguji pengaruh suhu terhadap laju fotosintesis.

Untuk analisis data, lampirkan atau sebut berkasnya, mis. `/kantor-riset-sains Apa yang memengaruhi skor kepuasan? data=survei.csv`.

## Empat jenis keluaran

| Jenis | Isi laporan | Yang dikerjakan mesin |
|---|---|---|
| **Laporan riset bersumber** (`laporan`) | jawaban per sub-pertanyaan, sintesis, implikasi, daftar sumber | penggabungan sumber, audit sitasi, putaran review |
| **Tinjauan literatur** (`tinjauan`) | tema, konsensus, perdebatan, ringkasan studi, kesenjangan | sama seperti di atas |
| **Desain penelitian** (`desain`) | hipotesis, variabel, sampel, instrumen, prosedur, analisis, ancaman validitas, etika, jadwal | **ukuran sampel dihitung dengan rumus baku** (beda rerata, korelasi, proporsi) |
| **Analisis data** (`analisis`) | hasil, pembahasan, rekomendasi | **semua statistik dihitung dari data**: deskriptif, frekuensi, korelasi Pearson, Welch t / ANOVA, chi-kuadrat, regresi OLS, grafik SVG |

## Pegawai

| Staf | Gobyet | Keahlian | Tugas |
|---|---|---|---|
| Kepala Lab (`kepala`) | academic | filsafat dan metode ilmiah, perumusan masalah, sintesis dan penulisan laporan | brief riset, tulis draf, revisi |
| Pustakawan Riset (`metodolog`) | researcher | penelusuran literatur ilmiah, tinjauan sistematis, desain studi | peta literatur, cari sumber dan analisis sub-pertanyaan |
| Pemeriksa Sumber (`verifikator`) | detective | verifikasi sumber, kutipan, dan data | cek sumber |
| Ilmuwan Eksperimen (`ilmuwan`) | scientist | fisika, kimia, biologi, kesehatan; desain eksperimen laboratorium dan lapangan | cari sumber dan analisis sub-pertanyaan |
| Matematikawan & Statistikawan (`matematikawan`) | mathematician | matematika, statistik, pemodelan, analisis data dan ukuran sampel | rancang desain, hitung data, tafsir hasil, cari sumber dan analisis sub-pertanyaan |
| Insinyur (`insinyur`) | engineer | teknik dan teknologi terapan, energi, material, infrastruktur | cari sumber dan analisis sub-pertanyaan |
| Ilmuwan Komputasi (`komputasi`) | hacker | komputasi, simulasi, AI dan data skala besar | cari sumber dan analisis sub-pertanyaan |
| Pengulas (`pengulas`) | skeptic | telaah sejawat, reprodusibilitas, statistik yang keliru, klaim berlebihan | review |

## Yang dijaga mesin

- **Sumber nyata.** Sumber hanya masuk bila ditemukan agen lewat web, lengkap dengan URL dan kutipan kata per kata. Pemeriksa Sumber membuka ulang setiap sumber. Sumber yang kutipannya tidak cocok dikeluarkan, dan yang tidak bisa dibuka ditandai "belum terverifikasi" di laporan.
- **Sitasi sah.** Setiap `[S#]` di laporan harus menunjuk sumber di registri; `verify` memeriksa ini.
- **Angka dari mesin.** Statistik dan ukuran sampel dihitung oleh mesin. Angka berdesimal di tulisan agen yang tidak cocok dengan hasil hitung akan ditolak.
- **Data tetap lokal.** Untuk analisis data, agen hanya menerima profil kolom dan ringkasan hasil, bukan baris data mentah.
- **Review berlapis.** Pengulas memberi skor 1–5 pada tujuh kriteria. Masalah kritis atau mayor memicu revisi; masalah yang tersisa dicatat di laporan.
- **Jejak audit.** Ledger berantai-hash, hash setiap output paket, hash laporan, dan hash data.

## Hierarki bukti

1. meta-analisis dan tinjauan sistematis (mis. Cochrane, tinjauan berkala jurnal bereputasi)
2. eksperimen terkontrol dan uji klinis acak yang direplikasi
3. studi observasional besar dan data pengukuran instrumen resmi
4. artikel jurnal peer-review tunggal
5. laporan lembaga ilmiah (IPCC, WHO, badan standar, akademi sains)
6. preprint (belum ditelaah sejawat) dan prosiding
7. berita sains, siaran pers, dan opini

## Keterbatasan

- Kualitas riset bergantung pada sumber yang bisa diakses agen di web. Artikel berbayar sering hanya terbaca abstraknya.
- Hasilnya alat bantu riset, bukan pengganti telaah ahli atau tinjauan sistematis formal. Periksa sumber penting secara langsung sebelum dipakai untuk keputusan.
- Analisis data mendukung CSV, TSV, dan XLSX (lembar pertama), dengan analisis yang tersedia di atas; model lanjutan (multilevel, SEM, data panel) belum.

## Untuk pengembang

Skill ini disusun oleh `kantor-riset/build.py` dari sumber bersama di folder `kantor-riset/` di root repositori. Jangan edit salinannya di `.claude/skills/`. Uji: `python3 scripts/selftest.py`.
