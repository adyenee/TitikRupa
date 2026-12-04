# Audit Teknis TitikRupa 1.1 dan Arah Perbaikan 2.0

## 1. Ruang lingkup

Audit dilakukan dengan membandingkan tujuh PDF materi Computer Vision (Bab 2, 3, 4, 6, 9, 10, dan 11) terhadap source code TitikRupa 1.1. Pemeriksaan meliputi struktur proyek, pipeline analisis, antarmuka, renderer, OCR, visual analysis, laporan, dan unit test yang disertakan.

## 2. Ringkasan keputusan

**TitikRupa 1.1 sudah memiliki fondasi evaluator desain yang berguna, tetapi belum dapat dinyatakan mencakup keseluruhan materi Computer Vision.** Versi 1.1 terutama berfokus pada pemeriksaan desain tingkat aplikasi: OCR, kandidat elemen visual, proporsi, whitespace, alignment, visual balance, palet, kontras teks, hierarki, PPI, review deck, dan ekspor.

Kesenjangan utamanya bukan karena pipeline audit desain tidak berfungsi, melainkan karena sebagian besar algoritma yang diajarkan dalam modul belum tersedia sebagai alat praktik yang dapat dipilih dan diuji pengguna. Contohnya, filter frekuensi, model warna, morfologi, segmentasi region, dan deskriptor bentuk/tekstur belum diekspos sebagai fitur lab.

## 3. Temuan pada TitikRupa 1.1

### A. Fondasi yang sudah baik

- Renderer mendukung gambar raster, PDF, PPTX, dan sejumlah format Office/OpenDocument melalui LibreOffice.
- OCR menghasilkan bounding box teks dan confidence untuk analisis keterbacaan serta hierarki.
- Deteksi elemen visual menggunakan tepi, tekstur lokal, warna, dan operasi morfologi sebagai heuristik kandidat non-teks.
- Analisis layout menghitung cakupan konten, whitespace, margin, alignment, distribusi bobot visual, kepadatan tepi, dan jarak antarkotak.
- Analisis warna mengelompokkan warna dominan dan memberi interpretasi hubungan hue.
- Ada pemeriksaan kontras lokal, kelompok tinggi teks, rasio kanvas, effective PPI, review lintas halaman, dan ekspor PNG/CSV/PDF/ZIP.
- Batasan sistem telah dijelaskan secara cukup hati-hati: kandidat visual bukan pengenalan objek semantik dan indikator desain bukan aturan estetika mutlak.

### B. Kesenjangan terhadap materi

| Bab | Kondisi versi 1.1 | Kesenjangan utama |
|---|---|---|
| 02 — Digital Image Fundamentals | Dasar pembacaan gambar dan rasio file tersedia | Belum ada praktik sampling, kuantisasi, interpolasi, relasi N4/N8, operasi aritmetika/logika, dan transformasi geometri |
| 03 — Intensity Transformations | Ada beberapa pengukuran intensitas/ketajaman dan Canny internal | Belum ada panel eksperimen negative, log, gamma, contrast stretch, histogram equalization/specification, bit-plane, mean/median/Gaussian, Laplacian, unsharp/high-boost, Roberts/Prewitt/Sobel |
| 04 — Frequency Domain | Belum ada fitur domain frekuensi | DFT/FFT, spektrum, padding/wraparound, LPF/HPF, band-reject/notch, dan homomorphic filtering belum tersedia |
| 06 — Color Image Processing | Palet warna, harmoni, dan kontras lokal sudah ada | Belum ada pemilihan RGB/CMY(K)/HSI/HSV/YCbCr, pseudocolor, intensity slicing, koreksi warna, color slicing/segmentation, color edge, noise filter, dan chroma subsampling |
| 09 — Morphological Processing | Opening/closing digunakan internal pada deteksi kandidat visual | Belum tersedia sebagai alat yang dapat dipilih: erosion/dilation, hit-or-miss, boundary/hole filling, connected components, hull, thinning/thickening, skeleton/pruning, reconstruction, grayscale morphology |
| 10 — Image Segmentation | Canny digunakan internal untuk analisis tepi/visual weight | Belum ada lab point/line/edge, Otsu/adaptive/iterative threshold, region growing, split-merge, watershed, Hough, dan frame difference |
| 11 — Representation & Description | Bounding box dan ukuran area kandidat digunakan untuk layout | Belum ada chain code, polygon approximation, signature, Fourier descriptors, shape/region descriptors, Euler number, GLCM/texture statistics, Hu moments, dan PCA |

### C. Antarmuka dan pengalaman pengguna

- Antarmuka 1.1 masih dibangun di atas Streamlit. Walaupun sudah memiliki landing page, kartu metrik, tab, dan expander, sebagian besar interaksi tetap berupa komponen form, tabel, dan tombol Streamlit.
- Kanvas pointing merupakan preview anotasi. Pemilihan area dilakukan melalui dropdown/selector; klik koordinat langsung pada kanvas belum tersedia.
- Analisis dan panduan cukup informatif, tetapi pengguna perlu membaca beberapa panel teks untuk menemukan tindakan yang relevan.
- Fitur evaluasi desain belum dipisahkan secara tegas dari ruang praktik algoritma Computer Vision.

### D. Pengujian versi 1.1

Unit test yang disertakan pada versi 1.1 dijalankan kembali sebagai bagian dari suite versi 2.0: **17 pengujian lama lulus**. Versi 2.0 menambahkan 5 pengujian untuk katalog/operasi CV dan pemeriksaan bentuk; total saat pengujian akhir adalah **22 dari 22 pengujian lulus**. Pengujian mencakup perhitungan kontras/hierarki, rasio dan PPI, rekomendasi, deteksi kandidat visual, layout, palet, overlay, heatmap, serta operasi CV lintas bab.

Catatan: lulusnya unit test tersebut membuktikan fungsi-fungsi yang diuji, bukan bahwa seluruh aplikasi sudah diverifikasi melalui browser. Catatan implementasi 1.1 juga menyebut runtime Streamlit/OCR belum diuji langsung di browser pada lingkungan pembuatannya.

## 4. Perubahan yang dibangun pada versi 2.0

### A. Arsitektur

- Antarmuka utama dipindahkan dari Streamlit ke custom frontend HTML/CSS/JavaScript.
- FastAPI menjadi backend untuk upload, rendering dokumen, audit desain, operasi CV, dan ekspor.
- Source code versi 1.1 tetap dipertahankan sebagai `legacy_streamlit_app.py` beserta modul analisis yang dipakai ulang.

### B. Evaluator desain

- Alur upload terpisah dari panel pengaturan target media.
- Overview dengan metrik inti, pointing canvas, daftar temuan yang dapat dipilih, dan tindakan perbaikan.
- Panel terpisah untuk komposisi, warna/kontras, tipografi, halaman/deck, dan ekspor.
- Status OCR dan metadata renderer ditampilkan agar pengguna mengetahui apakah semua pengukuran tersedia.

### C. Computer Vision Lab

- Menambahkan katalog praktik interaktif untuk teknik dari tujuh bab.
- Mendukung parameter seperti interpolation, threshold, gamma, kernel, structuring element, frequency radius, hue, seed coordinate, dan frame pembanding.
- Hasil operasi ditampilkan berdampingan dengan sumber dan dapat diunduh.
- Menambahkan catatan konsep per bab agar hasil eksperimen terhubung dengan materi.

## 5. Verifikasi versi 2.0

- `python -m unittest discover -s tests -v`: **22/22 passed**.
- `python -m compileall -q .`: berhasil.
- `node --check static/app.js`: berhasil.
- API FastAPI diuji melalui TestClient: health, HTML, CSS/JS statis, upload gambar, upload PDF multi-halaman, pemilihan halaman, export ZIP, dan operasi CV.
- Katalog berisi **94 operasi unik** pada tujuh bab. Semua operasi katalog diuji dengan citra sintetis; tidak ada operasi yang gagal pada smoke test algoritma.
- Preview HTML/CSS statis diperiksa pada desktop. Pengujian browser end-to-end live tidak dapat diselesaikan di lingkungan audit karena akses browser ke server lokal diblokir oleh administrator; API dan JavaScript tetap diuji terpisah.

## 6. Batasan yang tetap harus dipahami

Versi 2.0 memperluas cakupan teknik, tetapi tidak mengubah semua materi teoretis menjadi algoritma produksi penuh. Beberapa teknik adalah implementasi eksploratif dengan asumsi yang dinyatakan dalam README dan coverage matrix. Contohnya:

- Persepsi visual manusia, spektrum elektromagnetik, dan prinsip sensor dibahas sebagai konsep pembelajaran, bukan simulasi perangkat sensor.
- Region split-merge memakai quadtree variance split dan penggabungan region bertetangga berdasarkan perbedaan rerata.
- Watershed memakai marker otomatis dari threshold dan distance transform, bukan editor marker manual.
- Hit-or-miss memakai pola structuring element bawaan.
- Skeleton pruning menggunakan pendekatan pemangkasan cabang pendek.
- FFT/DFT menggunakan implementasi NumPy untuk demonstrasi.
- Pengenalan semantik objek (logo/foto/ikon/ilustrasi) belum menjadi tujuan sistem.

## 7. Kesimpulan audit

TitikRupa 1.1 layak dipandang sebagai **prototype design evaluator**, bukan implementasi lengkap seluruh modul Computer Vision. Versi 2.0 menutup kesenjangan utama dengan memisahkan Design Evaluator dan Computer Vision Lab, serta menyediakan praktik algoritma yang dapat dipilih. Untuk penggunaan akademik, hasil CV Lab sebaiknya dipahami sebagai demonstrasi dan eksplorasi metode; penilaian akhir tetap memerlukan verifikasi visual dan interpretasi manusia.

## 8. Pembaruan integrasi dan verifikasi versi 2.2

Versi 2.2 dibangun ulang dari paket fitur utama `TitikRupa_2.0_v2.0.zip`. Paket `TitikRupa_2.0.zip` yang dikirim sebagai referensi dipakai untuk bahasa visual antarmuka (editorial Ivory/Obsidian, kanvas besar, inspector, dan lens dock), bukan sebagai pengganti pipeline atau modul fitur utama.

### Integrasi Computer Vision ke dalam Design Audit

- Halaman audit kini menampilkan tujuh snapshot visual CV otomatis: kuantisasi, histogram equalization, FFT spectrum, pemisahan HSV, morphological gradient, watershed, dan GLCM texture.
- Pengguna dapat menjalankan semua operasi katalog pada halaman audit yang sedang aktif melalui tab 7 Bab CV; file tidak perlu diunggah ulang.
- Lens dock menyediakan shortcut visual ke Pointing, Heatmap, Grid, Squint/LPF, FFT, Otsu, Hough, Morphology, Color Model, dan Enhancement.
- Temuan yang dapat dipetakan ke kandidat elemen mengarahkan fokus kanvas ke T#/V#; temuan global menggunakan pointing atau heatmap sebagai bukti pendukung.
- Quick Start Guide disediakan pada pembukaan pertama dan dapat dipanggil kembali.

### API tambahan

- `GET /api/meta`: preset media dan katalog operasi CV.
- `POST /api/session/{id}/cv`: menjalankan teknik CV pada halaman audit aktif.
- `GET /api/session/{id}/crop`: crop elemen T#/V# untuk inspector.
- `GET /api/session/{id}/export/{fmt}`: ekspor PDF, CSV, JSON, dan ZIP.

### Verifikasi versi 2.2

- `python -m pytest -q`: **29/29 passed**.
- `node --check static/app.js`: passed.
- `python -m py_compile server.py`: passed.
- API TestClient: health/meta, upload PNG, audit result, tujuh snapshot CV, FFT operation pada halaman aktif, crop, ekspor PDF/CSV/JSON/ZIP, dan respons JSON terstruktur untuk operasi tidak dikenal.
- Upload PDF dua halaman dan pemuatan CV snapshot untuk kedua halaman: passed.
- Pemeriksaan DOM statis: seluruh 92 ID yang dirujuk JavaScript tersedia pada HTML; tidak ada ID statis duplikat.
- Chromium browser automation dicoba, tetapi akses ke `localhost` diblokir oleh kebijakan administrator (`ERR_BLOCKED_BY_ADMINISTRATOR`). Karena itu pengujian browser end-to-end pada Windows pengguna tetap diperlukan.

### Catatan interpretasi

Indeks ringkasan pada UI adalah indikator heuristik yang diturunkan dari metrik layout, keterbacaan, hierarki, dan kecocokan format. Ia bukan skor estetika objektif. Pemetaan temuan ke elemen T#/V# juga merupakan bantuan inspeksi berbasis kategori; temuan global tidak dipaksakan menunjuk kotak elemen.
