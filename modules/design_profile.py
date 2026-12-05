"""Profil media, komposisi, hierarki, dan kesiapan keluaran desain.

PRESETS menyimpan format kanvas digital dan ukuran fisik cetak. Fungsi profil
membandingkan rasio sumber dengan target, memperkirakan area crop/ruang sisa,
menghitung effective PPI, merangkum cakupan kotak teks, dan mengelompokkan
ukuran teks. Rekomendasi media dihasilkan dari ambang heuristik yang eksplisit.

POTONGAN KODE REPRESENTATIF
    actual = image_width / max(1, image_height)
    target = target_width / max(1e-9, target_height)
    delta = abs(actual - target) / target * 100.0

Perbedaan rasio dinyatakan sebagai persentase relatif terhadap format target.
Pada profil cetak, jumlah piksel dibagi ukuran fisik dalam inci untuk
memperkirakan effective PPI.

Cakupan kotak teks dihitung sebagai luas gabungan agar area tumpang tindih
tidak dihitung dua kali. Hierarki teks menggunakan pengelompokan deterministik
pada log tinggi kotak OCR. Aktivitas visual dihitung dari tekstur lokal, tepi,
dan saturasi di luar area teks; hasilnya merupakan proksi kompleksitas, bukan
segmentasi semantik foto, ilustrasi, atau ornamen.
"""


from __future__ import annotations

import numpy as np


PRESETS = {
    "Poster cetak 60 × 80 cm": {
        "mode": "print", "width_cm": 60.0, "height_cm": 80.0,
        "note": "Poster vertikal 3:4"
    },
    "A4 portrait": {
        "mode": "print", "width_cm": 21.0, "height_cm": 29.7,
        "note": "Dokumen / poster kecil ISO A4"
    },
    "A3 portrait": {
        "mode": "print", "width_cm": 29.7, "height_cm": 42.0,
        "note": "Poster cetak ISO A3"
    },
    "A2 portrait": {
        "mode": "print", "width_cm": 42.0, "height_cm": 59.4,
        "note": "Poster cetak ISO A2"
    },
    "Instagram feed 4:5": {
        "mode": "digital", "width_px": 1080, "height_px": 1350,
        "note": "Kanvas vertikal 4:5"
    },
    "Instagram square 1:1": {
        "mode": "digital", "width_px": 1080, "height_px": 1080,
        "note": "Kanvas persegi"
    },
    "Story / Reels 9:16": {
        "mode": "digital", "width_px": 1080, "height_px": 1920,
        "note": "Kanvas vertikal 9:16"
    },
    "Presentasi 16:9": {
        "mode": "digital", "width_px": 1920, "height_px": 1080,
        "note": "Layar widescreen"
    },
}


def ratio_text(ratio: float) -> str:
    if ratio <= 0:
        return "—"
    # A more readable rounded ratio with width represented as 1.
    return f"1:{1 / ratio:.2f}" if ratio < 1 else f"{ratio:.2f}:1"


def aspect_profile(image_width: int, image_height: int, target_width: float, target_height: float):
    actual = image_width / max(1, image_height)
    target = target_width / max(1e-9, target_height)
    delta = abs(actual - target) / target * 100.0

    if delta <= 1.0:
        status = "Sesuai"
        message = "Rasio kanvas hampir sama dengan format tujuan. Tidak diperlukan crop besar karena perbedaan proporsi."
    elif delta <= 4.0:
        status = "Hampir sesuai"
        message = "Ada sedikit perbedaan proporsi. Periksa margin atau lakukan crop kecil sebelum ekspor."
    else:
        status = "Perlu penyesuaian"
        message = "Proporsi kanvas berbeda cukup jauh. Jika dipaksa memenuhi format tujuan, sebagian area bisa terpotong atau muncul ruang kosong."

    # Fraction of image lost when filling target without stretching.
    source_ratio = actual
    target_ratio = target
    if source_ratio > target_ratio:
        # Source is wider: horizontal content is cropped.
        crop_fraction = 1.0 - (target_ratio / source_ratio)
        letterbox_fraction = 0.0
        crop_axis = "kiri/kanan"
    elif source_ratio < target_ratio:
        # Source is taller/narrower: vertical content is cropped.
        crop_fraction = 1.0 - (source_ratio / target_ratio)
        letterbox_fraction = 0.0
        crop_axis = "atas/bawah"
    else:
        crop_fraction = 0.0
        letterbox_fraction = 0.0
        crop_axis = "tidak ada"

    # If contained rather than cropped, calculate approximate unused target area.
    if source_ratio > target_ratio:
        contain_unused = 1.0 - (target_ratio / source_ratio)
    elif source_ratio < target_ratio:
        contain_unused = 1.0 - (source_ratio / target_ratio)
    else:
        contain_unused = 0.0

    return {
        "actual_ratio": actual,
        "target_ratio": target,
        "delta_percent": delta,
        "status": status,
        "message": message,
        "crop_percent": crop_fraction * 100.0,
        "crop_axis": crop_axis,
        "contain_unused_percent": contain_unused * 100.0,
    }


def effective_ppi(
    image_width: int,
    image_height: int,
    width_cm: float,
    height_cm: float,
    target_ppi: int = 300,
    fit_mode: str = "cover",
) -> dict:
    if width_cm <= 0 or height_cm <= 0:
        raise ValueError("Ukuran cetak harus lebih besar dari nol.")
    if target_ppi <= 0:
        raise ValueError("Target PPI harus lebih besar dari nol.")

    width_in = width_cm / 2.54
    height_in = height_cm / 2.54
    ppi_width = image_width / width_in
    ppi_height = image_height / height_in

    source_ratio = image_width / max(1, image_height)
    target_ratio = width_cm / height_cm

    if abs(source_ratio - target_ratio) <= 1e-9:
        ppi_effective = ppi_width
    elif fit_mode == "contain":
        # Fit without cropping: the limiting dimension is the one that reaches
        # the target boundary first; the whole artwork remains visible.
        ppi_effective = ppi_height if source_ratio < target_ratio else ppi_width
    else:
        # Cover/crop: choose the scaling that fills the target canvas.
        ppi_effective = ppi_width if source_ratio < target_ratio else ppi_height

    required_width = round(width_in * target_ppi)
    required_height = round(height_in * target_ppi)

    if ppi_effective >= target_ppi:
        status = f"Memenuhi acuan {target_ppi} PPI"
        message = (
            f"Resolusi efektif sekitar {ppi_effective:.1f} PPI dan memenuhi target "
            f"{target_ppi} PPI pada ukuran fisik yang dipilih."
        )
    elif ppi_effective >= target_ppi * 0.8:
        status = "Mendekati target PPI"
        message = (
            f"Resolusi efektif sekitar {ppi_effective:.1f} PPI, sedikit di bawah target "
            f"{target_ppi} PPI. Untuk poster besar, hasil masih dapat dipertimbangkan "
            "bergantung jarak baca dan ketentuan percetakan."
        )
    elif ppi_effective >= target_ppi * 0.5:
        status = "Perlu mempertimbangkan jarak baca"
        message = (
            f"Resolusi efektif sekitar {ppi_effective:.1f} PPI, cukup jauh di bawah target "
            f"{target_ppi} PPI. Diskusikan jarak baca dan spesifikasi file dengan percetakan."
        )
    else:
        status = "Risiko pecah / kurang tajam"
        message = (
            f"Resolusi efektif sekitar {ppi_effective:.1f} PPI, jauh di bawah target "
            f"{target_ppi} PPI untuk ukuran cetak ini. Pertimbangkan sumber gambar "
            "beresolusi lebih tinggi atau ukuran cetak yang lebih kecil."
        )

    return {
        "ppi_width": ppi_width,
        "ppi_height": ppi_height,
        "ppi_effective": ppi_effective,
        "target_ppi": target_ppi,
        "fit_mode": fit_mode,
        "status": status,
        "message": message,
        "required_width": required_width,
        "required_height": required_height,
        "width_shortfall_percent": max(0.0, (required_width - image_width) / required_width * 100.0),
        "height_shortfall_percent": max(0.0, (required_height - image_height) / required_height * 100.0),
    }


def _rect_union_area(rectangles: list[tuple[int, int, int, int]]) -> int:
    """Exact union area for axis-aligned bounding rectangles using x-sweep."""
    if not rectangles:
        return 0

    xs = sorted({x for x0, _, x1, _ in rectangles for x in (x0, x1)})
    total = 0
    for i in range(len(xs) - 1):
        x_left, x_right = xs[i], xs[i + 1]
        if x_right <= x_left:
            continue
        intervals = []
        mid_x = (x_left + x_right) / 2
        for x0, y0, x1, y1 in rectangles:
            if x0 <= mid_x < x1:
                intervals.append((y0, y1))
        if not intervals:
            continue
        intervals.sort()
        covered_y = 0
        current_start, current_end = intervals[0]
        for y_start, y_end in intervals[1:]:
            if y_start <= current_end:
                current_end = max(current_end, y_end)
            else:
                covered_y += current_end - current_start
                current_start, current_end = y_start, y_end
        covered_y += current_end - current_start
        total += int((x_right - x_left) * covered_y)
    return total


def composition_profile(detections: list[dict], image_width: int, image_height: int) -> dict:
    image_area = max(1, image_width * image_height)
    rects = []
    for d in detections:
        x0 = max(0, int(d["x"]))
        y0 = max(0, int(d["y"]))
        x1 = min(image_width, int(d["x"] + d["w"]))
        y1 = min(image_height, int(d["y"] + d["h"]))
        if x1 > x0 and y1 > y0:
            rects.append((x0, y0, x1, y1))

    text_box_area = _rect_union_area(rects)
    text_coverage = min(100.0, text_box_area / image_area * 100.0)
    other_coverage = max(0.0, 100.0 - text_coverage)

    if text_coverage > 0 and other_coverage > 0:
        text_to_other = text_coverage / other_coverage
        ratio_text_other = f"1:{(other_coverage / text_coverage):.1f}"
    else:
        ratio_text_other = "—"

    if rects:
        left = min(r[0] for r in rects)
        top = min(r[1] for r in rects)
        right = max(r[2] for r in rects)
        bottom = max(r[3] for r in rects)
        margins = {
            "Kiri": left / image_width * 100,
            "Atas": top / image_height * 100,
            "Kanan": (image_width - right) / image_width * 100,
            "Bawah": (image_height - bottom) / image_height * 100,
        }
        min_margin = min(margins.values())
    else:
        margins = {"Kiri": 0, "Atas": 0, "Kanan": 0, "Bawah": 0}
        min_margin = 0

    vertical_count = [0, 0, 0]
    horizontal_count = [0, 0, 0]
    for d in detections:
        cy = (d["y"] + d["h"] / 2) / image_height
        cx = (d["x"] + d["w"] / 2) / image_width
        vertical_count[min(2, int(cy * 3))] += 1
        horizontal_count[min(2, int(cx * 3))] += 1

    vertical_names = ["Atas", "Tengah", "Bawah"]
    horizontal_names = ["Kiri", "Tengah", "Kanan"]

    return {
        "text_box_area_px": text_box_area,
        "text_coverage_percent": text_coverage,
        "non_text_percent": other_coverage,
        "text_to_nontext_ratio": ratio_text_other,
        "margins": margins,
        "min_margin_percent": min_margin,
        "vertical_distribution": dict(zip(vertical_names, vertical_count)),
        "horizontal_distribution": dict(zip(horizontal_names, horizontal_count)),
    }


def hierarchy_profile(detections: list[dict]) -> dict:
    if not detections:
        return {"groups": [], "title_body_ratio": None, "subtitle_body_ratio": None}

    heights = np.asarray([max(1, d["h"]) for d in detections], dtype=float)
    log_heights = np.log(heights)

    unique_n = len(np.unique(heights))
    k = min(3, unique_n, len(heights))
    if k <= 1:
        labels = np.zeros(len(heights), dtype=int)
    else:
        # Quantile initialization and deterministic 1-D k-means.
        quantiles = np.linspace(0.15, 0.85, k)
        centers = np.quantile(log_heights, quantiles)
        for _ in range(30):
            distances = np.abs(log_heights[:, None] - centers[None, :])
            new_labels = np.argmin(distances, axis=1)
            new_centers = centers.copy()
            for j in range(k):
                members = log_heights[new_labels == j]
                if len(members):
                    new_centers[j] = members.mean()
            if np.allclose(new_centers, centers):
                labels = new_labels
                break
            centers = new_centers
            labels = new_labels

    raw_groups = []
    for label in sorted(set(labels.tolist()), key=lambda l: float(np.median(heights[labels == l])), reverse=True):
        members_idx = np.where(labels == label)[0].tolist()
        member_heights = heights[labels == label]
        raw_groups.append({
            "indices": members_idx,
            "count": len(members_idx),
            "median_height": float(np.median(member_heights)),
            "min_height": float(np.min(member_heights)),
            "max_height": float(np.max(member_heights)),
        })

    role_names = ["Teks terbesar", "Teks menengah", "Teks kecil"]
    for i, group in enumerate(raw_groups):
        group["label"] = role_names[min(i, 2)]
        group["share_percent"] = group["count"] / len(detections) * 100

    largest = raw_groups[0]["median_height"] if raw_groups else None
    smallest = raw_groups[-1]["median_height"] if raw_groups else None
    middle = raw_groups[1]["median_height"] if len(raw_groups) >= 3 else None

    title_body = largest / smallest if smallest else None
    subtitle_body = middle / smallest if middle and smallest else None

    if title_body is None:
        status = "Belum cukup variasi ukuran"
    elif title_body >= 2.5:
        status = "Kontras ukuran kuat"
    elif title_body >= 1.6:
        status = "Kontras ukuran sedang"
    else:
        status = "Ukuran antarlevel berdekatan"

    return {
        "groups": raw_groups,
        "title_body_ratio": title_body,
        "subtitle_body_ratio": subtitle_body,
        "status": status,
        "message": (
            "Perbandingan ini menunjukkan skala relatif berdasarkan tinggi kotak OCR. "
            "Sistem belum memahami fungsi teks secara semantik; logo, label, atau teks dekoratif bisa menjadi kelompok terbesar."
        ),
    }


def layout_recommendations(
    aspect: dict,
    composition: dict,
    hierarchy: dict,
    dpi: dict | None,
    output_mode: str,
) -> list[dict]:
    findings = []

    if aspect["delta_percent"] > 4:
        findings.append({
            "level": "Prioritas tinggi",
            "title": "Rasio kanvas belum cocok dengan media tujuan",
            "detail": (
                f"Rasio desain {aspect['actual_ratio']:.3f}, sedangkan target "
                f"{aspect['target_ratio']:.3f}. Jika memakai mode crop/fill, sekitar "
                f"{aspect['crop_percent']:.1f}% bidang pada sumbu {aspect['crop_axis']} "
                "berpotensi terpotong. Atur ulang artboard atau geser elemen penting menjauhi area crop."
            )
        })
    elif aspect["delta_percent"] > 1:
        findings.append({
            "level": "Perlu diperiksa",
            "title": "Rasio hampir sesuai",
            "detail": (
                f"Perbedaan rasio {aspect['delta_percent']:.1f}%. Periksa apakah ruang kosong "
                "atau crop ringan masih dapat diterima."
            )
        })
    else:
        findings.append({
            "level": "Sesuai",
            "title": "Rasio kanvas sesuai",
            "detail": "Proporsi desain hampir sama dengan format tujuan yang dipilih."
        })

    if composition["min_margin_percent"] < 2:
        findings.append({
            "level": "Prioritas tinggi",
            "title": "Ada teks terlalu dekat dengan tepi",
            "detail": (
                f"Jarak aman terdekat hanya {composition['min_margin_percent']:.1f}% dari sisi kanvas. "
                "Sisakan margin lebih lebar agar teks tidak terlihat sesak atau terpotong saat dicetak."
            )
        })
    elif composition["min_margin_percent"] < 4:
        findings.append({
            "level": "Perlu diperiksa",
            "title": "Margin teks relatif sempit",
            "detail": (
                f"Margin minimum sekitar {composition['min_margin_percent']:.1f}%. "
                "Tinjau kembali area tepi, terutama jika desain akan dipotong saat produksi."
            )
        })

    if hierarchy.get("title_body_ratio") is not None and hierarchy["title_body_ratio"] < 1.6:
        findings.append({
            "level": "Perlu diperiksa",
            "title": "Perbedaan skala teks belum terlalu kuat",
            "detail": (
                f"Kelompok teks terbesar hanya sekitar {hierarchy['title_body_ratio']:.1f}× "
                "tinggi kelompok teks terkecil. Pastikan judul utama mudah ditemukan. "
                "Angka ini adalah heuristik, bukan rasio desain wajib."
            )
        })

    text_share = composition["text_coverage_percent"]
    if text_share > 35:
        findings.append({
            "level": "Perlu diperiksa",
            "title": "Area kotak teks cukup dominan",
            "detail": (
                f"Kotak OCR menempati sekitar {text_share:.1f}% kanvas. "
                "Periksa apakah poster terasa padat dan apakah informasi bisa diringkas. "
                "Ini bukan batas universal; infografis memang bisa lebih padat teks."
            )
        })
    elif text_share < 4:
        findings.append({
            "level": "Kontekstual",
            "title": "Area kotak teks relatif sedikit",
            "detail": (
                f"Kotak OCR menempati sekitar {text_share:.1f}% kanvas. "
                "Pastikan pesan utama dan informasi penting tetap cukup jelas."
            )
        })

    if output_mode == "print" and dpi:
        ppi = dpi["ppi_effective"]
        target_ppi = dpi.get("target_ppi", 300)
        if ppi < target_ppi * 0.5:
            findings.append({
                "level": "Prioritas tinggi",
                "title": "Resolusi efektif perlu ditinjau",
                "detail": (
                    f"Resolusi efektif sekitar {ppi:.0f} PPI, jauh di bawah target {target_ppi} PPI "
                    "untuk ukuran fisik yang dipilih. Gunakan file sumber beresolusi lebih tinggi "
                    "atau pertimbangkan ukuran cetak yang lebih kecil."
                )
            })
        elif ppi < target_ppi * 0.8:
            findings.append({
                "level": "Perlu diperiksa",
                "title": "Resolusi berada di bawah target PPI",
                "detail": (
                    f"Resolusi efektif sekitar {ppi:.0f} PPI, masih cukup jauh dari target {target_ppi} PPI. "
                    "Pertimbangkan ukuran cetak atau spesifikasi yang disetujui percetakan."
                )
            })
        elif ppi < target_ppi:
            findings.append({
                "level": "Hampir memenuhi",
                "title": "Resolusi mendekati target PPI",
                "detail": (
                    f"Resolusi efektif sekitar {ppi:.0f} PPI, mendekati target {target_ppi} PPI. "
                    "Untuk poster besar, hasil dapat tetap layak bergantung jarak baca dan ketentuan percetakan."
                )
            })
        else:
            findings.append({
                "level": "Sesuai",
                "title": "Resolusi efektif memenuhi target",
                "detail": f"Resolusi efektif sekitar {ppi:.0f} PPI pada ukuran cetak yang dipilih, memenuhi target {target_ppi} PPI."
            })

    return findings


def visual_content_profile(rgb_image: np.ndarray, detections: list[dict]) -> dict:
    """
    Estimate non-text visual activity from local texture, edges and saturation.
    This is a visual-complexity proxy, NOT semantic photo/illustration segmentation.
    """
    try:
        import cv2
    except ImportError:
        return {
            "visual_activity_percent": None,
            "plain_nontext_percent": None,
            "confidence": "Tidak tersedia",
        }

    h, w = rgb_image.shape[:2]
    scale = min(1.0, 320.0 / max(w, h))
    small = cv2.resize(
        rgb_image,
        (max(1, int(w * scale)), max(1, int(h * scale))),
        interpolation=cv2.INTER_AREA,
    )
    sh, sw = small.shape[:2]

    valid = np.ones((sh, sw), dtype=np.uint8) * 255
    # Expand each OCR box slightly, excluding letters and nearby anti-aliasing.
    for d in detections:
        x0 = max(0, int((d["x"] - d["w"] * 0.16) * scale))
        y0 = max(0, int((d["y"] - d["h"] * 0.40) * scale))
        x1 = min(sw, int((d["x"] + d["w"] * 1.16) * scale))
        y1 = min(sh, int((d["y"] + d["h"] * 1.40) * scale))
        if x1 > x0 and y1 > y0:
            valid[y0:y1, x0:x1] = 0

    gray = cv2.cvtColor(small, cv2.COLOR_RGB2GRAY).astype(np.float32)
    hsv = cv2.cvtColor(small, cv2.COLOR_RGB2HSV)
    saturation = hsv[:, :, 1].astype(np.float32)

    mean = cv2.blur(gray, (9, 9))
    mean2 = cv2.blur(gray * gray, (9, 9))
    local_std = np.sqrt(np.maximum(0.0, mean2 - mean * mean))
    edges = cv2.Canny(gray.astype(np.uint8), 60, 150)

    # Flag textured or edge-rich patches outside OCR boxes.
    candidate = (
        (local_std > 11.0)
        | (edges > 0)
        | ((saturation > 70) & (local_std > 6.0))
    ).astype(np.uint8) * 255

    candidate = cv2.bitwise_and(candidate, valid)
    kernel = np.ones((3, 3), np.uint8)
    candidate = cv2.morphologyEx(candidate, cv2.MORPH_OPEN, kernel)

    valid_pixels = int(np.count_nonzero(valid))
    visual_pixels = int(np.count_nonzero(candidate))
    if valid_pixels == 0:
        visual_percent = 0.0
    else:
        visual_percent = visual_pixels / valid_pixels * 100.0

    total_pixels = max(1, sh * sw)
    visual_canvas_percent = visual_pixels / total_pixels * 100.0
    excluded_text_percent = np.count_nonzero(valid == 0) / total_pixels * 100.0
    plain_nontext_percent = max(
        0.0,
        100.0 - visual_canvas_percent - excluded_text_percent,
    )

    return {
        "visual_activity_percent": visual_canvas_percent,
        "plain_nontext_percent": plain_nontext_percent,
        "excluded_text_and_padding_percent": excluded_text_percent,
        "confidence": "Eksploratif",
    }
