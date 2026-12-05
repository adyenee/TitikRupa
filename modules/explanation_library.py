"""Pustaka penjelasan metrik dan temuan analisis TitikRupa.

METRIC_GUIDE menyimpan nama indikator, makna, alasan, dan konteks tindak lanjut
dalam bahasa yang konsisten. Data ini dipakai antarmuka dan laporan agar satu
metrik memiliki penjelasan yang sama di berbagai bagian.

POTONGAN KODE REPRESENTATIF
    guide = METRIC_GUIDE.get(key, fallback_explanation)
    return guide

area_priority memeriksa confidence OCR, tinggi teks pratinjau, dan estimasi
kontras. finding_action menghubungkan judul temuan umum ke uraian tindak lanjut.
Ambang dan saran merupakan panduan heuristik; interpretasinya tetap bergantung
pada fungsi elemen, konteks media, tujuan komunikasi, dan keputusan desain.
"""

METRIC_GUIDE = {
    "aspect": {
        "name": "Rasio kanvas",
        "meaning": "Perbandingan lebar dan tinggi desain. Rasio menentukan bentuk kanvas, bukan kualitas desain.",
        "why": "Rasio yang berbeda dari media tujuan dapat membuat desain terpotong atau menyisakan ruang kosong saat dipasang.",
        "action": "Sesuaikan ukuran artboard dengan media tujuan. Atur ulang posisi elemen penting; jangan meregangkan gambar karena bentuk objek bisa berubah.",
    },
    "text_coverage": {
        "name": "Cakupan kotak teks",
        "meaning": "Perkiraan luas gabungan kotak yang mengelilingi tulisan yang dikenali OCR dibandingkan seluruh kanvas.",
        "why": "Angka tinggi dapat menandakan informasi padat. Namun ini bukan luas tinta huruf dan bukan berarti area sisanya seluruhnya foto.",
        "action": "Periksa apakah banyak informasi bisa diringkas. Pertahankan hanya informasi yang membantu pembaca memahami pesan utama.",
    },
    "balance": {
        "name": "Distribusi bobot visual",
        "meaning": "Perkiraan distribusi kontras, saturasi, dan aktivitas tepi pada area kiri-kanan serta atas-bawah kanvas.",
        "why": "Distribusi membantu menunjukkan bagian yang paling menarik perhatian. Ketidaksimetrian bisa menjadi pilihan komposisi yang disengaja.",
        "action": "Periksa heatmap dan tentukan apakah sisi yang lebih berat memang menjadi fokus utama. Ubah ukuran atau posisi hanya jika keseimbangan tidak mendukung pesan desain.",
    },
    "alignment": {
        "name": "Pola alignment",
        "meaning": "Perkiraan kedekatan tepi kiri, pusat, atau tepi kanan dari kotak elemen yang terdeteksi.",
        "why": "Alignment dapat membantu mengelompokkan informasi dan menciptakan ritme visual yang lebih teratur.",
        "action": "Pilih garis bantu yang sesuai untuk elemen yang saling terkait. Jangan memaksa elemen dekoratif atau kelompok berbeda mengikuti satu garis yang sama.",
    },
    "spacing": {
        "name": "Jarak antarelemen",
        "meaning": "Jarak antarbounding box yang berada pada baris atau kolom berdekatan.",
        "why": "Jarak yang konsisten di dalam satu kelompok dan lebih lebar antar kelompok membantu pembaca memahami hubungan informasi.",
        "action": "Bandingkan jarak elemen yang memiliki fungsi serupa. Samakan jarak dalam kelompok dan gunakan ruang lebih besar untuk memisahkan kelompok berbeda.",
    },
    "color": {
        "name": "Palet dan hubungan warna",
        "meaning": "Kelompok warna dominan, persentase kemunculan, saturasi, dan hubungan hue yang diperkirakan dari kanvas.",
        "why": "Warna dapat membangun identitas dan hierarki. Banyak warna jenuh yang saling bersaing dapat mengalihkan fokus, tetapi kebutuhan warna tetap bergantung pada konteks.",
        "action": "Tentukan fungsi warna utama, pendukung, dan aksen. Cocokkan dengan identitas visual dan periksa kontras pada teks yang penting.",
    },
    "whitespace": {
        "name": "Ruang kosong",
        "meaning": "Perkiraan area kanvas yang tidak termasuk cakupan elemen teks dan visual yang terdeteksi.",
        "why": "Ruang kosong memberi jeda visual dan membantu mengelompokkan konten. Hasilnya bergantung pada deteksi elemen dan bukan penilaian bahwa sebuah desain terlalu kosong atau padat.",
        "action": "Periksa apakah ruang kosong memisahkan kelompok informasi dan membantu fokus. Jangan mengisi area kosong hanya demi membuat kanvas penuh.",
    },
    "visual_activity": {
        "name": "Aktivitas visual",
        "meaning": "Perkiraan area di luar kotak teks yang memiliki banyak tepi, tekstur, atau warna.",
        "why": "Area yang sangat ramai dapat bersaing dengan tulisan. Hasil juga bisa dipengaruhi ornamen dan latar bertekstur.",
        "action": "Jika latar mengganggu teks, sederhanakan ornamen di sekitar tulisan atau tambahkan bidang solid/semi-transparan sebagai alas teks.",
    },
    "hierarchy": {
        "name": "Rasio hierarki teks",
        "meaning": "Perbandingan tinggi kotak teks terbesar dengan kelompok teks terkecil yang ditemukan OCR.",
        "why": "Perbedaan ukuran membantu pembaca mengenali informasi utama lebih dahulu. Tetapi ukuran terbesar belum tentu judul; bisa jadi logo atau dekorasi.",
        "action": "Tentukan satu judul utama. Buat judul lebih menonjol daripada subjudul dan isi melalui ukuran, ketebalan, posisi, atau ruang kosong.",
    },
    "margin": {
        "name": "Margin teks",
        "meaning": "Jarak kotak teks terluar dari batas kanvas, dinyatakan sebagai persentase dimensi gambar.",
        "why": "Teks yang terlalu dekat tepi berisiko terlihat sesak atau terpotong ketika desain dicetak dan diproses.",
        "action": "Geser teks ke dalam dan sisakan area aman. Untuk cetak, ikuti bleed dan safe area yang ditentukan percetakan.",
    },
    "ppi": {
        "name": "Effective PPI",
        "meaning": "Jumlah piksel gambar per inci pada ukuran cetak yang kamu pilih. Ini dihitung dari dimensi piksel dan ukuran fisik.",
        "why": "Semakin rendah PPI, semakin sedikit detail piksel yang tersedia pada ukuran cetak tersebut. Metadata DPI yang tertanam saja tidak menjamin kualitas cetak.",
        "action": "Jika PPI kurang, gunakan file sumber dengan piksel lebih banyak atau cetak pada ukuran lebih kecil. Jangan sekadar mengubah angka DPI tanpa menambah detail gambar.",
    },
    "contrast": {
        "name": "Estimasi kontras lokal",
        "meaning": "Perkiraan perbedaan terang-gelap antara teks dan area latar tepat di sekitarnya.",
        "why": "Kontras rendah membuat tulisan lebih sulit dibaca, terutama pada layar kecil atau kondisi cahaya terang. Foto, bayangan, outline, dan gradasi membuat estimasi kurang pasti.",
        "action": "Gelapkan teks atau cerahkan latar. Jika latar ramai, tempatkan teks di atas bidang warna yang lebih rata.",
    },
    "display_size": {
        "name": "Tinggi teks pada pratinjau",
        "meaning": "Perkiraan tinggi kotak teks setelah gambar diperkecil ke lebar pratinjau yang dipilih.",
        "why": "Teks yang terlihat kecil pada ukuran tampil tertentu mungkin sulit dibaca dari jarak normal, tetapi label dan catatan memang bisa lebih kecil dari judul.",
        "action": "Perbesar teks yang membawa pesan penting. Untuk keterangan pendukung, ringkas kalimat dan hindari menumpuk terlalu banyak baris.",
    },
}

def explain(key: str) -> dict:
    return METRIC_GUIDE.get(key, {
        "name": "Temuan desain",
        "meaning": "Indikator ini merupakan petunjuk awal dari analisis otomatis.",
        "why": "Hasil otomatis perlu dibaca bersama tujuan dan konteks desain.",
        "action": "Periksa area yang ditandai dan tentukan apakah perubahan benar-benar diperlukan.",
    })


def area_priority(text: str, confidence: float, contrast_ratio, display_height: float, role: str):
    """Return understandable, actionable area findings for one OCR region."""
    if role == "Dekoratif / abaikan":
        return [{
            "priority": "Dilewati",
            "title": "Area ditandai sebagai dekoratif",
            "meaning": "Tulisan ini tidak diperlakukan sebagai informasi yang harus dibaca.",
            "action": "Tidak perlu mengubah ukuran atau kontrasnya kecuali memang ingin menjadikannya informasi penting.",
        }]

    findings = []
    if confidence < 0.65:
        findings.append({
            "priority": "Verifikasi",
            "title": "Periksa hasil pembacaan tulisan",
            "meaning": f"OCR hanya cukup yakin sekitar {confidence:.0%}. Huruf bisa salah dikenali karena ukuran, bentuk font, atau latar.",
            "action": "Bandingkan teks hasil OCR dengan poster asli dan koreksi teks jika perlu. Jangan membuat keputusan desain berdasarkan teks yang salah.",
        })

    if role == "Judul / teks besar":
        size_threshold = 18
    else:
        size_threshold = 14

    if display_height < size_threshold:
        findings.append({
            "priority": "Perlu ditinjau",
            "title": "Tulisan berpotensi sulit dibaca pada pratinjau",
            "meaning": f"Tinggi kotak teks diperkirakan {display_height:.1f} px pada lebar pratinjau yang dipilih. "
                       f"Untuk fungsi {role.lower()}, ukuran ini mungkin terlalu kecil.",
            "action": "Jika informasi ini penting, perbesar ukuran huruf atau ringkas kalimat. Jika hanya catatan kecil, pastikan tetap terbaca saat dilihat pada perangkat/ukuran cetak sebenarnya.",
        })

    if contrast_ratio is not None and contrast_ratio < 4.5:
        findings.append({
            "priority": "Perlu ditinjau",
            "title": "Warna teks dan latar mungkin terlalu mirip",
            "meaning": f"Estimasi kontras sekitar {contrast_ratio:.2f}:1. Nilai ini di bawah patokan 4.5:1 yang sering dipakai untuk teks normal pada konten digital.",
            "action": "Coba gunakan warna teks yang lebih gelap atau latar yang lebih terang. Jika ada foto/gradasi, letakkan bidang solid di belakang teks lalu periksa ulang secara visual.",
        })

    if not findings:
        findings.append({
            "priority": "Tidak ada peringatan kuat",
            "title": "Belum ditemukan masalah otomatis yang menonjol",
            "meaning": "Area ini tidak melewati indikator peringatan yang digunakan aplikasi.",
            "action": "Tetap periksa apakah teks sesuai fungsi, urutan baca, dan konteks desain. Tidak adanya peringatan bukan sertifikat bahwa desain pasti baik.",
        })
    return findings


def finding_action(finding: dict) -> str:
    title = finding.get("title", "")
    detail = finding.get("detail", "")
    # Map global design findings to a concrete next step.
    if "Rasio" in title:
        return "Buka file sumber, ubah ukuran artboard ke format tujuan, lalu tata ulang elemen yang mendekati tepi."
    if "Resolusi" in title:
        return "Ekspor ulang dari file sumber pada dimensi piksel lebih besar, atau sepakati ukuran cetak yang lebih kecil dengan percetakan."
    if "Margin" in title:
        return "Geser teks/logo ke area dalam kanvas dan sisakan safe area sesuai kebutuhan produksi."
    if "hierarki" in title.lower() or "skala teks" in title.lower():
        return "Pilih satu pesan utama, jadikan judul paling menonjol, lalu turunkan ukuran subjudul dan isi secara konsisten."
    if "kotak teks" in title.lower() or "padat" in title.lower():
        return "Ringkas informasi berulang, ubah paragraf panjang menjadi poin, dan sisakan ruang antar kelompok informasi."
    return "Periksa bagian yang disebutkan, lakukan satu perubahan, lalu unggah ulang desain untuk membandingkan hasil."
