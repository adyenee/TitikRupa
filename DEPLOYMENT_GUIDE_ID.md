# Panduan Deployment TitikRupa 2.4 (Vercel + Render)

## Arsitektur
- Vercel menyajikan frontend statis dari folder `public/`.
- Render menjalankan backend FastAPI, OCR, OpenCV, ONNX Runtime, dan ekspor dokumen.
- Tampilan dan fitur TitikRupa 2.4 dipertahankan. Frontend mengirim request ke URL API yang diatur pada `public/static/config.js`.

## A. Deploy backend Render
1. Ekstrak ZIP lalu unggah seluruh folder ke repository GitHub.
2. Buka Render Dashboard → New → Blueprint.
3. Pilih repository GitHub tersebut. Render membaca `render.yaml` dan `Dockerfile`.
4. Deploy service `titikrupa-api`.
5. Tunggu status Live, lalu buka `https://URL-RENDER-KAMU/api/health`. Harus mengembalikan status `ok`.

## B. Sambungkan frontend ke backend
1. Salin URL service Render (tanpa `/api/health`).
2. Buka `public/static/config.js`.
3. Isi URL sebenarnya, contoh:
   `window.TITIKRUPA_API_BASE = "https://nama-service.onrender.com";`
4. Simpan lalu commit dan push ke GitHub.

## C. Deploy frontend Vercel
1. Buka Vercel → Add New → Project → Import repository GitHub.
2. Framework Preset: Other.
3. Root Directory: `./`.
4. Build Command dan Install Command: kosong/tidak digunakan.
5. Output Directory: `public`.
6. Deploy. Buka URL Vercel yang diberikan.

## D. Pemeriksaan
- Halaman depan dan preset media termuat.
- Unggah PNG/JPG dan jalankan audit.
- Klik `Lihat T#/V#` untuk memeriksa auto-zoom dan fokus.
- Buka panduan dan tur interaktif.
- Coba rekomendasi kontekstual dan satu alat CV.
- Coba ekspor PDF/CSV/JSON/ZIP.

## Catatan penting
- ZIP ini belum live; publikasi membutuhkan akun GitHub, Render, dan Vercel milik pengguna.
- Render Free dapat tidur setelah tidak aktif. Permintaan pertama setelah tidur bisa lambat.
- Session TitikRupa masih disimpan di RAM backend. Restart/tidur dapat menghapus sesi aktif; unggah ulang file jika sesi hilang.
- Konfigurasi Render membatasi maksimal 12 halaman dan 2 sesi aktif untuk mengurangi tekanan memori. OCR dan CV tetap cukup berat untuk instance gratis; bila proses gagal karena memori, gunakan instance berkapasitas lebih besar.
- Backend menjalankan satu worker karena session store belum dipindah ke database.
- Konversi Office menggunakan LibreOffice yang dipasang dalam Docker image.
- Untuk keamanan produksi, setelah domain Vercel tetap, ubah `CORS_ALLOW_ORIGINS` di Render dari `*` menjadi domain Vercel.
- Dependency dipasang pada server Linux. `.venv` Windows sengaja tidak disertakan.

## Menjalankan lokal
Gunakan `START_WINDOWS.bat` seperti biasa. Untuk mode lokal, `static/config.js` kosong sehingga API menggunakan same-origin `/api`.
