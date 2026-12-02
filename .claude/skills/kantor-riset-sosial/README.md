# Kantor Riset Sosial

*Manusia, masyarakat, dan kebijakan — dengan bukti.*

Skill Claude untuk riset bidang **ilmu sosial dan humaniora terapan: sosiologi, psikologi, ekonomi, sejarah, hukum dan kebijakan publik**. Permintaan Anda dikerjakan oleh tim agen AI yang masing-masing punya meja, keahlian, dan karakter Gobyet sendiri. Kerjanya bisa ditonton live di kantor pixel art: pegawai yang sedang bekerja memutar animasi kerjanya, umpan aktivitas menunjukkan siapa menemukan apa, dan laporan akhir tampil di halaman yang sama.

Ada dua kantor: **Kantor Riset Sosial** (skill `kantor-riset-sosial`) dan **Kantor Riset Sains** (skill `kantor-riset-sains`). Keduanya memakai mesin yang sama, dengan pegawai, hierarki bukti, metode, dan etika yang berbeda.

## Cara memakai

Di Claude Code (repositori ini), atau setelah zip skill diunggah ke Claude.ai:

```
/kantor-riset-sosial Apa dampak media sosial terhadap kesehatan mental remaja di Indonesia?
```

Contoh lain:

- Apa dampak media sosial terhadap kesehatan mental remaja di Indonesia?
- Tinjau literatur tentang bantuan langsung tunai dan kemiskinan.
- Rancang penelitian tentang pengaruh kerja jarak jauh terhadap keseimbangan kerja-hidup.

Untuk analisis data, lampirkan atau sebut berkasnya, mis. `/kantor-riset-sosial Apa yang memengaruhi skor kepuasan? data=survei.csv`.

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
| Kepala Kantor (`kepala`) | philosopher | teori sosial, perumusan masalah, sintesis dan penulisan laporan | brief riset, tulis draf, revisi |
| Metodolog (`metodolog`) | researcher | metodologi penelitian sosial, tinjauan literatur, desain studi | peta literatur, rancang desain, cari sumber dan analisis sub-pertanyaan |
| Pemeriksa Sumber (`verifikator`) | detective | verifikasi sumber dan kutipan, cek fakta | cek sumber |
| Sosiolog (`sosiolog`) | sociologist | struktur sosial, jaringan, ketimpangan, budaya, kelompok dan institusi | cari sumber dan analisis sub-pertanyaan |
| Psikolog (`psikolog`) | psychologist | perilaku, kognisi, emosi, kesehatan mental, psikologi sosial | cari sumber dan analisis sub-pertanyaan |
| Ekonom (`ekonom`) | economist | ekonomi, pasar tenaga kerja, kemiskinan, kebijakan fiskal, analisis data kuantitatif | hitung data, tafsir hasil, cari sumber dan analisis sub-pertanyaan |
| Sejarawan (`sejarawan`) | historian | sejarah sosial dan politik, arsip, perubahan jangka panjang | cari sumber dan analisis sub-pertanyaan |
| Ahli Hukum & Kebijakan (`ahli_hukum`) | lawyer | hukum, regulasi, kebijakan publik, hak asasi | cari sumber dan analisis sub-pertanyaan |
| Pengulas (`pengulas`) | skeptic | telaah sejawat, logika argumen, bias dan kualitas bukti | review |

## Yang dijaga mesin

- **Sumber nyata.** Sumber hanya masuk bila ditemukan agen lewat web, lengkap dengan URL dan kutipan kata per kata. Pemeriksa Sumber membuka ulang setiap sumber. Sumber yang kutipannya tidak cocok dikeluarkan, dan yang tidak bisa dibuka ditandai "belum terverifikasi" di laporan.
- **Sitasi sah.** Setiap `[S#]` di laporan harus menunjuk sumber di registri; `verify` memeriksa ini.
- **Angka dari mesin.** Statistik dan ukuran sampel dihitung oleh mesin. Angka berdesimal di tulisan agen yang tidak cocok dengan hasil hitung akan ditolak.
- **Data tetap lokal.** Untuk analisis data, agen hanya menerima profil kolom dan ringkasan hasil, bukan baris data mentah.
- **Review berlapis.** Pengulas memberi skor 1–5 pada tujuh kriteria. Masalah kritis atau mayor memicu revisi; masalah yang tersisa dicatat di laporan.
- **Jejak audit.** Ledger berantai-hash, hash setiap output paket, hash laporan, dan hash data.

## Hierarki bukti

1. meta-analisis dan tinjauan sistematis
2. eksperimen acak (RCT) dan eksperimen lapangan
3. studi kuasi-eksperimen dan longitudinal/panel
4. survei representatif berskala besar dan data administratif resmi
5. studi kualitatif mendalam (etnografi, wawancara) dan studi kasus
6. laporan lembaga (pemerintah, organisasi internasional, lembaga riset)
7. opini ahli, berita, dan esai

## Keterbatasan

- Kualitas riset bergantung pada sumber yang bisa diakses agen di web. Artikel berbayar sering hanya terbaca abstraknya.
- Hasilnya alat bantu riset, bukan pengganti telaah ahli atau tinjauan sistematis formal. Periksa sumber penting secara langsung sebelum dipakai untuk keputusan.
- Analisis data mendukung CSV, TSV, dan XLSX (lembar pertama), dengan analisis yang tersedia di atas; model lanjutan (multilevel, SEM, data panel) belum.

## Untuk pengembang

Skill ini disusun oleh `kantor-riset/build.py` dari sumber bersama di folder `kantor-riset/` di root repositori. Jangan edit salinannya di `.claude/skills/`. Uji: `python3 scripts/selftest.py`.
