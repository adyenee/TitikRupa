# TitikRupa 2.3 — Catatan Implementasi dan Verifikasi

## Perubahan yang dibuat

1. Perbaikan auto-zoom temuan: koordinat target dihitung dalam sistem koordinat lokal wrapper sebelum transformasi. Formula pan tidak lagi mengalikan offset awal wrapper dengan skala, sehingga target tetap berada di tengah viewport.
2. Zoom maksimum manual dinaikkan menjadi 350%; Fit menghapus transform dan mengembalikan scroll ke awal.
3. Tujuh preset fitur praktis dipetakan ke bab modul:
   - 02: `upscale_hd`
   - 03: `auto_enhance`
   - 04: `frequency_cleanup`
   - 06: `auto_color_balance`
   - 09: `artwork_cleanup`
   - 10: `background_remove`
   - 11: `layout_guide`
4. Saran perbaikan pada Ringkasan memilih alat berdasarkan kata kunci kategori/temuan audit. Pengguna tetap diminta meninjau hasil; tidak ada klaim bahwa semua rekomendasi selalu tepat.
5. Output CV mempunyai preview, rekomendasi kontekstual, tombol lihat di kanvas, perbandingan slider asli/hasil, dan unduh PNG.
6. Lens dock sekarang menampilkan mode audit dan shortcut tindakan praktis; teknik akademik lengkap tetap tersedia pada Lab CV Lanjutan.
7. Background Cutout mengembalikan PNG RGBA transparan; fungsi final `run_operation` mempertahankan kanal alpha untuk operasi ini.
8. Launcher memilih port kosong 8000–8010 untuk menghindari konflik dengan server TitikRupa versi lama.

## Batasan yang sengaja dinyatakan

- HD Upscale adalah Lanczos4 interpolation, bukan AI super-resolution.
- Frequency Cleanup mengurangi frekuensi tinggi pada luminans dan dapat melembutkan detail.
- Color Balance Assist memakai gray-world assumption; warna desain yang disengaja dapat berubah.
- Artwork Cleanup lebih sesuai untuk scan/line-art daripada poster bertekstur kompleks.
- Background Cutout memakai GrabCut dengan rectangle awal; hasil dapat keliru pada latar kompleks, objek berambut, bayangan, atau objek yang menyentuh tepi.
- Layout Guide menghitung pusat visual aproksimatif dari kontras dan saturasi, bukan penilaian semantik atau estetika.

## Pemeriksaan teknis yang harus dijalankan pada build ini

- `python -m compileall -q .`
- `node --check static/app.js`
- `python -m pytest -q` — 31/31 lulus pada build final
- Test tambahan tiap fitur praktis: output dimensions, channel count, valid metrics, dan operasi RGBA cutout.
- API integration tests untuk upload PNG, fetch audit, CV output, crop, serta export.
- ZIP integrity test.

Pengujian visual browser tetap perlu dilakukan pada komputer Windows pengguna karena ukuran viewport, rendering font, dan interaksi klik/scroll bergantung pada browser lokal.
\n\n## Status build final\n\n- Python compileall: lulus.\n- Node JavaScript syntax check: lulus.\n- Pytest: 31/31 lulus.\n- API health dan metadata smoke test: lulus.\n- Browser Chromium end-to-end: tidak dapat dijalankan karena navigasi localhost diblokir oleh kebijakan lingkungan pembuat; lakukan pemeriksaan visual di browser Windows.\n