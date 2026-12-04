# Matriks Cakupan Modul Computer Vision — TitikRupa 2.3

| Bab | Implementasi fitur praktis di aplikasi | Operasi pembelajaran lanjutan yang tetap tersedia |
|---|---|---|
| 02 — Dasar citra digital | **HD Upscale** (Lanczos4 1.5×–4×), pemeriksaan ukuran dan interpolasi | Grayscale, quantization, sampling/aliasing, interpolation, pixel neighbourhood, pixel arithmetic, logical operations, geometric transform |
| 03 — Transformasi intensitas | **Auto Enhance** (contrast stretch lokal, CLAHE, sharpening ringan) | Negative, log/gamma, contrast stretch, threshold global/Otsu/adaptive/iterative, histogram equalization/matching, local enhancement, bit-plane, mean/min/max/median/Gaussian, Laplacian, unsharp, high-boost, Sobel/Prewitt/Roberts |
| 04 — Domain frekuensi | **Frequency Cleanup** (low-pass blend untuk mengurangi grain/noise frekuensi tinggi) | 2D FFT, zero-padding, LPF, HPF, band-pass/reject, notch, frequency Laplacian, frequency unsharp/high-boost, homomorphic |
| 06 — Pemrosesan warna | **Color Balance Assist** (gray-world balance + vibrance ringan) | RGB, CMY/CMYK, HSI/HSV/YCbCr, pseudocolor, gray-to-color, intensity slicing, color complement/adjust/segment/slice/smooth/sharpen/edges, JPEG chroma |
| 09 — Morfologi citra | **Rapikan Scan & Logo** (median denoise + opening/closing pada luminans) | Erosion, dilation, opening, closing, gradient, hit-or-miss, boundary extraction, hole filling, connected components, convex hull, skeleton/thinning/thickening/pruning, reconstruction, grayscale morphology, top-hat/black-hat |
| 10 — Segmentasi citra | **Quick Background Cutout** (GrabCut, PNG transparan; perlu pemeriksaan manual) | Point/line/edge detection, Canny, LoG, Hough, thresholding, region growing, split-merge, watershed, motion/frame difference |
| 11 — Representasi & deskripsi | **Layout & Visual Center Guide** (rule of thirds, kandidat region, perkiraan pusat perhatian) | Region/boundary descriptors, Freeman chain code, polygon approximation, shape signature, Fourier descriptors, Hu moments, PCA shape, GLCM texture, topology, convex deficiency, medial skeleton |

## Catatan implementasi

- Fitur praktis adalah preset yang menjalankan operasi Computer Vision pada halaman aktif; pengguna masih dapat membuka Lab Lanjutan untuk mengubah parameter.
- HD Upscale menggunakan interpolasi Lanczos4, bukan model super-resolution AI. Output memiliki lebih banyak piksel, tetapi tidak menjamin detail baru.
- Frequency Cleanup adalah low-pass blend pada kanal luminans. Efektif untuk noise/grain tertentu, tetapi dapat melembutkan detail halus.
- Color Balance Assist menggunakan asumsi gray-world. Warna hangat/dingin yang disengaja mungkin ikut berubah.
- Rapikan Scan & Logo menggunakan median dan operasi morfologi pada luminans. Periksa detail tipis setelah pemrosesan.
- Quick Background Cutout menggunakan GrabCut berbasis rectangle, bukan pengenalan objek semantik. Paling sesuai untuk objek utama di depan latar sederhana.
- Layout & Visual Center Guide menghitung perkiraan pusat perhatian dari kontras/tekstur dan menggambar grid/region. Ini adalah panduan bantu, bukan keputusan desain otomatis.
- Semua hasil ditampilkan sebagai preview, bisa dibandingkan dengan sumber, dan diunduh sebagai PNG terpisah.
