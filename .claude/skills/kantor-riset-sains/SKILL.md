---
name: kantor-riset-sains
description: 'Menjalankan Kantor Riset Sains, tim agen AI yang meriset bidang ilmu alam, matematika, teknik, dan sains komputasi: fisika, kimia, biologi, kesehatan, ilmu bumi dan lingkungan, teknologi. Kantor ini merumuskan pertanyaan, mencari dan memeriksa sumber di web, menganalisis, menulis, dan mereview sampai jadi laporan riset bersumber, tinjauan literatur, desain penelitian, atau analisis data (CSV/XLSX). Kerja tim tampil live sebagai kantor pixel art berisi pegawai Gobyet. Gunakan skill ini setiap kali pengguna memanggil /kantor-riset-sains, atau meminta riset, kajian, tinjauan pustaka, proposal atau desain penelitian, maupun analisis data di bidang tersebut, meskipun kata "kantor" tidak disebut. Untuk bidang ilmu sosial dan humaniora terapan: sosiologi, psikologi, ekonomi, sejarah, hukum dan kebijakan publik, gunakan kantor-riset-sosial.'
---

# Kantor Riset Sains

*Hipotesis, data, dan bukti yang bisa diuji ulang.*

Kantor Riset Sains adalah tim agen AI yang mengerjakan riset bidang **ilmu alam, matematika, teknik, dan sains komputasi: fisika, kimia, biologi, kesehatan, ilmu bumi dan lingkungan, teknologi**. Setiap pegawai punya meja dan keahlian sendiri, dan pekerjaannya tampil sebagai kantor pixel art berisi karakter Gobyet.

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

## Arsitektur: pengatur deterministik + agen pekerja

- **Mesin** (`scripts/kantor.py`, Python standar tanpa dependensi) adalah pengatur. Tugasnya: menyimpan state dan checkpoint, membagi tugas ke staf, menggabungkan dan menghapus sumber ganda, memvalidasi setiap keluaran, menghitung statistik dan ukuran sampel, memutuskan perlu revisi atau tidak, menyusun laporan, dan mencatat ledger berantai-hash. Mesin **tidak pernah** memanggil LLM.
- **Anda (orkestrator)** menjalankan mesin dan membagikan paket kerja.
- **Agen pekerja** (subagent, atau Anda sendiri bila subagent tidak ada) mengerjakan satu **paket**: `packet.md` mandiri menjadi `output.json`. Agen memeriksa sendiri keluarannya dengan perintah `check` di paket itu.

Alur kerja:

```
PERMINTAAN → BRIEF → CARI SUMBER (web, per sub-pertanyaan) → CEK SUMBER → KERJA INTI → TULIS DRAF → REVIEW ⇄ REVISI → LAPORAN
                                                              │
         laporan: analisis spesialis · tinjauan: peta literatur · desain: rancangan + ukuran sampel (dihitung mesin)
         analisis data: HITUNG (statistik oleh mesin) → tafsir
```

Prinsip yang ditegakkan mesin:

- Sitasi `[S#]` hanya boleh menunjuk sumber yang benar-benar ditemukan dan lolos pemeriksaan.
- Sumber yang kutipannya tidak cocok dikeluarkan dari laporan.
- Semua angka statistik dan ukuran sampel dihitung mesin. Angka berdesimal yang ditulis agen tetapi tidak ada di hasil hitung akan ditolak.
- Data mentah pengguna tidak dikirim ke agen. Agen hanya menerima profil kolom dan ringkasan hasil hitung.

## Lokasi skrip

`SKILL_DIR` adalah direktori tempat file ini berada (pada instalasi proyek: `.claude/skills/kantor-riset-sains`). Semua perintah memakai:

```bash
KR="python3 SKILL_DIR/scripts/kantor.py"   # ganti SKILL_DIR dengan path sebenarnya
```

## 1. Baca permintaan

Ambil permintaan riset dari argumen pemanggilan (teks setelah `/kantor-riset-sains`) atau dari pesan pengguna. Tentukan `jenis` dari permintaan itu:

| Permintaan | `jenis` |
|---|---|
| pertanyaan yang perlu dijawab dengan bukti ("apa dampak…", "seberapa kuat bukti…") | `laporan` (bawaan) |
| "tinjauan literatur", "tinjauan pustaka", "state of the art", "apa kata penelitian tentang…" | `tinjauan` |
| "rancang penelitian", "proposal", "metodologi", "desain studi", "berapa sampel yang dibutuhkan" | `desain` |
| pengguna memberi berkas data (`.csv`, `.tsv`, `.xlsx`) untuk dianalisis | `analisis` dengan `data=PATH` |

Parameter opsional, ditulis `key=value` dan diteruskan apa adanya ke `init`:

| Parameter | Bawaan | Keterangan |
|---|---|---|
| `jenis` | `laporan` (atau `analisis` bila ada `data`) | `laporan` \| `tinjauan` \| `desain` \| `analisis` |
| `data` | — | path berkas data untuk `analisis` |
| `kedalaman` | `standar` | `ringkas` (2–3 sub-pertanyaan, 1 revisi) \| `standar` (3–5) \| `mendalam` (4–6, sampai 2 revisi) |
| `bukti` | `web` | `web` (cari dan periksa sumber di web) \| `internal` (tanpa web dan tanpa sitasi; hanya bila web tidak tersedia atau diminta) |
| `konteks` | `tidak` | `ya`: analisis data juga mencari literatur pembanding |
| `bahasa` | `id` | bahasa isi laporan (`id`/`en`) |
| `max_parallel` | `4` | agen paralel maksimum |
| `output_dir` | `kantor-riset-runs/<kantor>-<slug>-<hash>` | direktori run |
| `resume` | `true` | lanjutkan run yang sama bila sudah ada |

Bila permintaan terlalu kabur untuk diriset (mis. satu kata), ajukan **satu** pertanyaan klarifikasi. Bila permintaan jelas termasuk bidang Kantor Riset Sosial, sarankan `kantor-riset-sosial` dalam satu kalimat, tetapi tetap kerjakan bila pengguna memintanya di sini. Selain itu langsung mulai, tanpa menanyakan parameter opsional.

## 2. Mulai atau lanjutkan

```bash
$KR init "PERMINTAAN" [key=value ...]
```

Output memuat `run_dir`. Bila `resumed: true`, Anda melanjutkan dari checkpoint terakhir. Run yang ada bisa dicari dengan `$KR list-runs`. Beri tahu pengguna dalam satu kalimat siapa saja yang mulai bekerja dan apa jenis keluarannya.

## 3. Kantor live

Siapkan halaman kantor tepat setelah `next` pertama. Pilih **satu** jalur sesuai tool yang Anda punya:

**A. Tool `Artifact` tersedia** (aplikasi Claude desktop atau web, sesi cloud). Ini jalur utama.

1. Jalankan `$KR live --run RUN_DIR`. Outputnya memuat `artifact_page`, `capabilities`, `icon`, dan `description`.
2. Terbitkan `artifact_page` dengan tool `Artifact` memakai `capabilities`, `icon`, dan `description` itu. Terbitkan `kantor-artifact.html`, bukan `kantor.html`.
3. Catat alamatnya: `$KR live --run RUN_DIR --url URL_ARTIFACT`.
4. Beri tahu pengguna satu kalimat bahwa kantor terbuka di panel samping dan pegawainya bekerja live.
5. Setiap kali `next` mengembalikan `kantor.live.push: true` dan `kantor.live.url` terisi, tulis dokumen live dengan tool `ArtifactData` (muat lewat ToolSearch `select:ArtifactData` bila masih tertunda): `action: "set"`, `url` = `kantor.live.url`, `collection` = `kantor.live.collection`, `doc_id` = `kantor.live.doc_id`, `file_path` = `kantor.live.file`. Tulisan pertama tanpa `if_version`. Tulisan berikutnya memakai `if_version` = `version` dari hasil sebelumnya. Bila ditolak karena versi berbeda, ulangi sekali dengan versi yang disebut penolakan itu. Jangan membaca isi file itu ke konteks.
6. Bila `ArtifactData` tidak ada, terbitkan ulang artifact yang sama paling banyak sekali per tahap.
7. Kegagalan menerbitkan tidak boleh menghentikan riset. Sebutkan sekali, lalu lanjutkan.

**B. Claude Code berjalan di komputer pengguna tanpa tool `Artifact`.** Beri path `RUN_DIR/kantor.html` untuk dibuka di browser. Halaman itu memuat ulang sendiri selama run berjalan.

**C. Selain itu** (mis. chat Claude.ai). Katakan sekali bahwa kantor akan ditampilkan di akhir, lalu serahkan `kantor.html` bersama laporan.

## 4. Loop kerja

Ulangi sampai `action` = `done`:

```bash
$KR next --run RUN_DIR
```

- `action: "execute_packets"`: kerjakan setiap item `packets` (lihat bawah). Item dengan `last_errors` adalah percobaan ulang, jadi pastikan agen membaca galat itu.
- `action: "blocked"`: baca `blocked.reason` dan `blocked.hint`, jelaskan ke pengguna, lalu ikuti petunjuknya (sering `$KR retry --run RUN_DIR`).
- `action: "done"`: lanjut ke §5.

Hanya orkestrator yang menjalankan `next`. Setelah setiap gelombang, beri pengguna satu baris progres dari `progress`, ditambah satu kejadian menarik dari `kantor.feed` bila ada (mis. "Sosiolog menemukan 7 sumber untuk Q2").

### Membagikan paket

**Jalur paralel (tool Agent tersedia).** Kirim sampai `max_parallel` panggilan Agent **dalam satu pesan**, satu paket per agent, dengan `subagent_type: "kantor-riset-worker"`. Bila tipe itu tidak ada, pakai `general-purpose`. Paket `cari` dan `cek` butuh WebSearch dan WebFetch, jadi jangan memakai tipe agent yang tidak punya keduanya. Prompt untuk setiap agent:

```
Kerjakan paket kerja Kantor Riset Sains.
Baca seluruh file: PACKET_PATH
Ikuti "Protokol" di dalamnya persis: tulis JSON valid ke OUTPUT_PATH, lalu jalankan
perintah check yang tertera sampai hasilnya OK. Jangan menjalankan `next` dan jangan mengubah file lain.
Balas hanya satu baris: "PACKET_ID: OK" atau "PACKET_ID: GAGAL — alasan".
```

Jangan membaca `packet.md` sendiri saat mendelegasikan; cukup teruskan path-nya. Setelah semua agent dalam satu gelombang selesai, jalankan `next` lagi.

**Jalur berurutan (tanpa subagent).** Untuk setiap paket: baca `packet_path`, kerjakan sendiri dengan standar yang sama, tulis `output_path`, jalankan `check` sampai `OK`, lalu lanjut. Karena semua state ada di disk, pekerjaan aman bila konteks dipadatkan: cukup jalankan `next` lagi.

**Standar kerja (berlaku untuk agen mana pun):**

- Jangan mengarang sumber, kutipan, URL, angka, atau hasil uji. Jangan menyalin output paket lain.
- Bila paket benar-benar tidak bisa dikerjakan (mis. web tidak tersedia), tinggalkan secara eksplisit: `$KR abandon --run RUN_DIR --packet ID --reason "..."`. Mesin memakai fallback yang tercatat di laporan.
- Output yang gagal validasi 3 kali otomatis ditinggalkan.

## 5. Selesai

Saat `action: "done"`:

1. Jalankan `$KR verify --run RUN_DIR` dan pastikan `ok: true`. Bila gagal, laporkan pemeriksaan yang gagal apa adanya.
2. Baca bagian awal `report.md` (judul, ringkasan eksekutif, peringatan), bukan seluruh file. Sampaikan:
   - judul dan jawaban singkat atas pertanyaan riset, dengan tingkat kekuatan buktinya;
   - skor review terakhir dan peringatan di `summary.peringatan` (mis. sumber belum terverifikasi, masalah review yang tersisa);
   - path `report.md` dan `report.json`; untuk analisis data juga folder `grafik/`.
3. Bila lingkungan bisa memberi berkas ke pengguna, serahkan `report.md`. Perbarui halaman kantor sekali lagi (jalur A langkah 5) supaya hasil akhirnya tampil.
4. Jangan menyebut temuan "terbukti" bila laporan menilainya sedang atau lemah. Ikuti bahasa kekuatan bukti di laporan.

## Hierarki bukti kantor ini

1. meta-analisis dan tinjauan sistematis (mis. Cochrane, tinjauan berkala jurnal bereputasi)
2. eksperimen terkontrol dan uji klinis acak yang direplikasi
3. studi observasional besar dan data pengukuran instrumen resmi
4. artikel jurnal peer-review tunggal
5. laporan lembaga ilmiah (IPCC, WHO, badan standar, akademi sains)
6. preprint (belum ditelaah sejawat) dan prosiding
7. berita sains, siaran pers, dan opini

## Perintah lain

| Perintah | Fungsi |
|---|---|
| `$KR status --run DIR` | Ringkasan progres dan kejadian terakhir |
| `$KR check --run DIR --packet ID` | Validasi output satu paket |
| `$KR retry --run DIR` | Buka lagi paket yang ditinggalkan di tahap yang terblokir |
| `$KR report --run DIR` | Bangun ulang laporan |
| `$KR verify --run DIR` | Verifikasi integritas (ledger, output paket, laporan, sitasi, data) |
| `$KR page --run DIR` / `--demo` | Tulis ulang `kantor.html`, atau halaman contoh tanpa run |
| `$KR live --run DIR [--url URL]` | Siapkan halaman Artifact live |
| `python3 SKILL_DIR/scripts/selftest.py` | Uji mesin end-to-end dengan agen sintetis |

## Referensi

- `references/alur.md`: setiap tahap, aturan keputusan, fallback, dan checkpoint.
- `references/format.md`: format keluaran setiap jenis paket.
- `office.json`: staf, peran, hierarki bukti, metode, dan etika kantor ini.
- `README.md`: dokumentasi untuk manusia, dengan contoh.
