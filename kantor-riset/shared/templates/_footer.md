
## Data masukan

```json
{{DATA}}
```

## Format keluaran

Tulis **hanya JSON valid** (UTF-8) ke:

`{{OUTPUT_PATH}}`

Bentuknya seperti contoh ini. Isi dengan hasil kerja Anda sendiri; `packet_id` dan `input_hash` harus persis sama.

```json
{{OUTPUT_EXAMPLE}}
```

## Protokol

1. Tulis JSON ke path di atas.
2. Jalankan: `{{CHECK_CMD}}`
3. Bila hasilnya bukan `OK`, perbaiki sesuai pesan galat, lalu jalankan lagi sampai `OK`.
4. Jangan menjalankan `next` atau perintah mesin lain, dan jangan mengubah berkas lain.
5. Balas tepat satu baris: `{{PACKET_ID}}: OK` atau `{{PACKET_ID}}: GAGAL — alasan singkat`.
