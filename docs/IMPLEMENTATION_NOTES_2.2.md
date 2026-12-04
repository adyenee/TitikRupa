# Implementation Notes — TitikRupa 2.2

## Basis pengembangan

- Mesin fitur berasal dari paket `TitikRupa_2.0_v2.0.zip`: `server.py`, `modules/`, renderer, OCR, analysis pipeline, CV catalog, report, tests, dan legacy Streamlit app.
- Paket `TitikRupa_2.0.zip` dipakai sebagai referensi visual. Yang diadopsi hanya pola antarmuka editorial Ivory/Obsidian, kanvas, inspector, lens dock, dan komponen visual; server serta pipeline dari paket referensi tidak menggantikan mesin fitur dasar.
- File `static/legacy_app.js` dan `static/legacy_app.css` menyimpan UI lama sebagai referensi; keduanya tidak dimuat oleh aplikasi baru.

## Integrasi CV

- `GET /api/meta` menyediakan preset media dan katalog tujuh bab.
- `GET /api/session/{id}?page=n` mengembalikan audit desain dan `cv_snapshot` tujuh bab. Snapshot dihasilkan dari thumbnail halaman agar tidak memproses resolusi penuh untuk semua diagnostik.
- `POST /api/session/{id}/cv` menjalankan operasi katalog pada halaman aktif. Sumber citra berasal dari session audit, bukan upload ulang.
- `GET /api/session/{id}/crop` mengembalikan potongan area untuk inspeksi T#/V#.
- `GET /api/session/{id}/export/{fmt}` mendukung PDF, CSV, JSON, dan ZIP.

## Temuan dan fokus kanvas

Temuan desain tidak semuanya memiliki koordinat langsung. Frontend memetakan temuan ke kandidat T#/V# berdasarkan kategori (misalnya kontras ke teks dengan kontras terendah, margin ke elemen terdekat tepi, warna ke area visual terbesar). Jika tidak ada kandidat yang relevan, UI menggunakan pointing/heatmap sebagai bukti global. Ini adalah pemetaan bantuan inspeksi, bukan klaim bahwa algoritma menemukan penyebab semantik secara pasti.

## Pengujian

- `python -m pytest -q`: 29 passed.
- `node --check static/app.js`: passed.
- `python -m compileall -q .`: passed.
- TestClient: health/meta, upload PNG, audit response, tujuh CV snapshot, CV FFT, crop, export PDF/CSV/JSON/ZIP, invalid operation JSON.
- Chromium browser automation attempted but blocked by `ERR_BLOCKED_BY_ADMINISTRATOR` for localhost in the build environment; Windows browser end-to-end must be confirmed after launch.
