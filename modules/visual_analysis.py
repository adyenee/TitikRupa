"""Analisis elemen visual, palet warna, dan karakter tata letak.

Kandidat region nonteks diidentifikasi melalui respons tepi, tekstur lokal,
dan saturasi. Kotak OCR dikeluarkan dari mask kandidat. Kontur yang tersisa
difilter berdasarkan ukuran, bentuk, area valid, dan kemiripan kotak. Fungsi
lain menghitung warna dominan, cakupan elemen, alignment, ruang kosong,
distribusi bobot visual, serta temuan heuristik.

POTONGAN KODE REPRESENTATIF
    candidate = (
        (edges > 0)
        | (local_std > 12.0)
        | ((sat > 72) & (local_std > 5.5))
    ).astype(np.uint8) * 255
    candidate = cv2.bitwise_and(candidate, valid)

Tepi, tekstur, atau saturasi membentuk kandidat aktivitas visual. Mask valid
mengurangi kemungkinan teks OCR terbaca sebagai ikon. Operasi morfologi
menghubungkan region berdekatan sebelum kontur dievaluasi.

Palet dominan diperoleh dengan k-means pada sampel piksel. Profil layout
menghitung cakupan union kotak, margin, pola alignment, jarak antarkotak, dan
bobot visual dari kontras, saturasi, serta tepi. Overlay membedakan kandidat
visual dan teks; heatmap menampilkan distribusi aktivitas visual relatif.

Kandidat region bukan pengenalan objek semantik. Foto, ornamen, tekstur, dan
bidang dekoratif dapat membentuk kotak kandidat. Status keseimbangan dan
harmoni warna merupakan ringkasan numerik, bukan penilaian estetika mutlak.
""

from __future__ import annotations

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont


def _hex(rgb) -> str:
    values = np.clip(np.asarray(rgb), 0, 255).astype(int)
    return "#{:02X}{:02X}{:02X}".format(*values.tolist())


def _iou(a: dict, b: dict) -> float:
    ax0, ay0, ax1, ay1 = a["x"], a["y"], a["x"] + a["w"], a["y"] + a["h"]
    bx0, by0, bx1, by1 = b["x"], b["y"], b["x"] + b["w"], b["y"] + b["h"]
    iw = max(0, min(ax1, bx1) - max(ax0, bx0))
    ih = max(0, min(ay1, by1) - max(ay0, by0))
    inter = iw * ih
    union = a["w"] * a["h"] + b["w"] * b["h"] - inter
    return inter / max(1, union)


def _font(size: int, bold: bool = False):
    paths = (
        ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "arialbd.ttf"]
        if bold else
        ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "arial.ttf"]
    )
    for path in paths:
        try:
            return ImageFont.truetype(path, size=max(9, size))
        except Exception:
            pass
    return ImageFont.load_default()


def detect_visual_elements(
    rgb_image: np.ndarray,
    text_boxes: list[dict] | None = None,
    max_side: int = 1200,
    max_elements: int = 36,
) -> list[dict]:
    """
    Find candidate non-text visual regions using edges, local texture and color.
    This is a computer-vision heuristic, not semantic object recognition.
    """
    if rgb_image is None or rgb_image.size == 0:
        return []

    h, w = rgb_image.shape[:2]
    scale = min(1.0, max_side / max(h, w))
    if scale < 1:
        small = cv2.resize(
            rgb_image,
            (max(1, int(w * scale)), max(1, int(h * scale))),
            interpolation=cv2.INTER_AREA,
        )
    else:
        small = rgb_image.copy()

    sh, sw = small.shape[:2]
    gray = cv2.cvtColor(small, cv2.COLOR_RGB2GRAY)
    hsv = cv2.cvtColor(small, cv2.COLOR_RGB2HSV)
    sat = hsv[:, :, 1].astype(np.float32)
    gray_f = gray.astype(np.float32)

    mean = cv2.blur(gray_f, (11, 11))
    mean2 = cv2.blur(gray_f * gray_f, (11, 11))
    local_std = np.sqrt(np.maximum(0.0, mean2 - mean * mean))
    edges = cv2.Canny(gray, 45, 135)

    # A valid mask keeps OCR lettering from being mistaken for separate icons.
    valid = np.ones((sh, sw), dtype=np.uint8) * 255
    for item in text_boxes or []:
        x0 = max(0, int((item["x"] - item["w"] * 0.18) * scale))
        y0 = max(0, int((item["y"] - item["h"] * 0.48) * scale))
        x1 = min(sw, int((item["x"] + item["w"] * 1.18) * scale))
        y1 = min(sh, int((item["y"] + item["h"] * 1.48) * scale))
        if x1 > x0 and y1 > y0:
            valid[y0:y1, x0:x1] = 0

    # Combine shape boundaries and textured/colorful regions.
    candidate = (
        (edges > 0)
        | (local_std > 12.0)
        | ((sat > 72) & (local_std > 5.5))
    ).astype(np.uint8) * 255
    candidate = cv2.bitwise_and(candidate, valid)

    close_size = max(7, int(min(sh, sw) * 0.012))
    if close_size % 2 == 0:
        close_size += 1
    close_kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (close_size, close_size))
    candidate = cv2.morphologyEx(candidate, cv2.MORPH_CLOSE, close_kernel, iterations=2)
    candidate = cv2.morphologyEx(
        candidate, cv2.MORPH_OPEN,
        cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3)),
    )

    contours, _ = cv2.findContours(candidate, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    candidates = []
    total_area = max(1, sh * sw)

    for contour in contours:
        x, y, bw, bh = cv2.boundingRect(contour)
        rect_area = bw * bh
        area_ratio = rect_area / total_area
        if area_ratio < 0.0018 or area_ratio > 1.0:
            continue
        if bw < max(18, int(sw * 0.035)) or bh < max(14, int(sh * 0.022)):
            continue

        region = valid[y:y+bh, x:x+bw]
        valid_ratio = float(np.count_nonzero(region)) / max(1, rect_area)
        if valid_ratio < 0.35:
            continue
        region_texture = float(np.mean(local_std[y:y+bh, x:x+bw]))
        region_edge_density = float(np.count_nonzero(edges[y:y+bh, x:x+bw]) / max(1, rect_area))
        if area_ratio > 0.68 and (region_texture < 9.0 or region_edge_density < 0.018):
            continue
        if bw > sw * 0.96 and bh > sh * 0.92 and region_texture < 9.0:
            continue

        contour_area = float(cv2.contourArea(contour))
        rectangularity = min(1.0, contour_area / max(1.0, rect_area))
        center_x = (x + bw / 2) / sw
        center_y = (y + bh / 2) / sh

        if area_ratio > 0.35:
            kind = "Latar / visual penuh"
        elif area_ratio < 0.008:
            kind = "Detail / ornamen"
        elif bw / max(1, bh) > 2.7:
            kind = "Bidang memanjang"
        elif rectangularity > 0.72:
            kind = "Shape / bidang"
        else:
            kind = "Kelompok visual"

        candidates.append({
            "x": int(x / scale),
            "y": int(y / scale),
            "w": int(bw / scale),
            "h": int(bh / scale),
            "area_percent": area_ratio * 100,
            "kind": kind,
            "confidence": round(min(0.93, 0.55 + rectangularity * 0.25 + min(area_ratio * 3, 0.12)), 2),
            "rectangularity": rectangularity,
            "center_x": center_x,
            "center_y": center_y,
        })

    # Remove near-duplicate / nested contours and keep the most useful regions.
    candidates.sort(key=lambda item: item["area_percent"], reverse=True)
    filtered = []
    for item in candidates:
        if any(_iou(item, kept) > 0.58 for kept in filtered):
            continue
        if any(
            kept.get("kind") != "Latar / visual penuh"
            and item["x"] >= kept["x"] and item["y"] >= kept["y"]
            and item["x"] + item["w"] <= kept["x"] + kept["w"]
            and item["y"] + item["h"] <= kept["y"] + kept["h"]
            and item["area_percent"] < kept["area_percent"] * 0.42
            for kept in filtered
        ):
            continue
        filtered.append(item)
        if len(filtered) >= max_elements:
            break

    filtered.sort(key=lambda item: (item["y"], item["x"]))
    for index, item in enumerate(filtered, start=1):
        item["id"] = index
    return filtered


def _hue_distance(a: float, b: float) -> float:
    delta = abs(a - b) % 360
    return min(delta, 360 - delta)


def palette_profile(rgb_image: np.ndarray, colors: int = 6) -> dict:
    """Estimate a compact dominant palette and broad hue relationship."""
    small = cv2.resize(rgb_image, (min(360, rgb_image.shape[1]), min(360, rgb_image.shape[0])),
                       interpolation=cv2.INTER_AREA)
    pixels = small.reshape(-1, 3).astype(np.float32)
    if len(pixels) > 22000:
        step = max(1, len(pixels) // 22000)
        pixels = pixels[::step]

    unique_count = len(np.unique(pixels.astype(np.uint8), axis=0))
    k = max(1, min(colors, unique_count, len(pixels)))
    if k == 1:
        centers = np.mean(pixels, axis=0, keepdims=True)
        labels = np.zeros((len(pixels), 1), dtype=np.int32)
    else:
        cv2.setRNGSeed(17)
        criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 35, 0.5)
        _, labels, centers = cv2.kmeans(
            pixels, k, None, criteria, 3, cv2.KMEANS_PP_CENTERS
        )
        labels = labels.reshape(-1)

    counts = np.bincount(labels, minlength=k)
    order = np.argsort(counts)[::-1]
    palette = []
    for index in order:
        rgb = np.clip(centers[index], 0, 255).astype(int)
        hsv_pixel = np.uint8([[rgb.tolist()]])
        hsv_value = cv2.cvtColor(hsv_pixel, cv2.COLOR_RGB2HSV)[0, 0]
        palette.append({
            "hex": _hex(rgb),
            "rgb": [int(v) for v in rgb],
            "share_percent": float(counts[index] / max(1, len(labels)) * 100),
            "hue": float(int(hsv_value[0]) * 2),
            "saturation": float(hsv_value[1] / 255),
            "value": float(hsv_value[2] / 255),
        })

    meaningful = [
        p for p in palette
        if p["saturation"] >= 0.18 and p["share_percent"] >= 4
    ]
    hues = [p["hue"] for p in meaningful]
    avg_saturation = float(np.mean([p["saturation"] for p in palette])) if palette else 0.0

    if avg_saturation < 0.16 or len(hues) < 2:
        harmony = "Netral / monokromatik"
        harmony_note = "Warna cenderung netral atau didominasi satu keluarga hue."
    else:
        pair_distances = [_hue_distance(hues[i], hues[j])
                          for i in range(len(hues)) for j in range(i + 1, len(hues))]
        if max(pair_distances, default=0) <= 24:
            harmony = "Monokromatik"
            harmony_note = "Warna dominan berada pada keluarga hue yang berdekatan."
        elif any(150 <= distance <= 210 for distance in pair_distances):
            harmony = "Komplementer / kontras"
            harmony_note = "Ada pasangan hue yang berjauhan; kontras warna dapat terasa kuat."
        else:
            sorted_hues = sorted(hues)
            gaps = [
                (sorted_hues[(i + 1) % len(sorted_hues)] - sorted_hues[i]) % 360
                for i in range(len(sorted_hues))
            ]
            arc = 360 - max(gaps) if gaps else 0
            if arc <= 65:
                harmony = "Analog"
                harmony_note = "Warna dominan berdekatan pada roda warna sehingga cenderung terasa menyatu."
            elif len(hues) >= 3 and all(75 <= gap <= 165 for gap in sorted(gaps)[:3]):
                harmony = "Triadik / beragam"
                harmony_note = "Palet memuat beberapa kelompok hue yang memberi variasi visual."
            else:
                harmony = "Campuran"
                harmony_note = "Hubungan hue cukup beragam; cek apakah ada warna aksen yang terlalu bersaing."

    significant_count = sum(p["share_percent"] >= 5 for p in palette)
    avg_brightness = float(np.mean([p["value"] for p in palette])) if palette else 0.0
    return {
        "colors": palette,
        "harmony": harmony,
        "harmony_note": harmony_note,
        "average_saturation": avg_saturation,
        "average_brightness": avg_brightness,
        "significant_color_count": significant_count,
    }


def _max_cluster(values: list[float], tolerance: float) -> int:
    if not values:
        return 0
    ordered = sorted(values)
    best = 1
    left = 0
    for right in range(len(ordered)):
        while ordered[right] - ordered[left] > tolerance:
            left += 1
        best = max(best, right - left + 1)
    return best


def _box_union_coverage(boxes: list[dict], width: int, height: int, grid_size: int = 420) -> float:
    if not boxes:
        return 0.0
    sx = grid_size / max(1, width)
    sy = grid_size / max(1, height)
    mask = np.zeros((max(1, int(height * sy)), grid_size), dtype=np.uint8)
    for box in boxes:
        x0 = max(0, int(box["x"] * sx))
        y0 = max(0, int(box["y"] * sy))
        x1 = min(grid_size, int((box["x"] + box["w"]) * sx))
        y1 = min(mask.shape[0], int((box["y"] + box["h"]) * sy))
        if x1 > x0 and y1 > y0:
            mask[y0:y1, x0:x1] = 1
    return float(mask.mean() * 100)


def layout_profile(
    rgb_image: np.ndarray,
    text_boxes: list[dict] | None,
    visual_elements: list[dict] | None,
) -> dict:
    h, w = rgb_image.shape[:2]
    text_boxes = text_boxes or []
    visual_elements = visual_elements or []
    combined = []
    for item in text_boxes:
        combined.append({
            "x": item["x"], "y": item["y"], "w": item["w"], "h": item["h"], "kind": "Teks"
        })
    for item in visual_elements:
        combined.append({
            "x": item["x"], "y": item["y"], "w": item["w"], "h": item["h"], "kind": "Visual"
        })

    coverage = _box_union_coverage(combined, w, h)
    whitespace = max(0.0, 100 - coverage)

    if combined:
        left = min(item["x"] for item in combined)
        top = min(item["y"] for item in combined)
        right = max(item["x"] + item["w"] for item in combined)
        bottom = max(item["y"] + item["h"] for item in combined)
        margins = {
            "Kiri": left / w * 100,
            "Atas": top / h * 100,
            "Kanan": max(0, w - right) / w * 100,
            "Bawah": max(0, h - bottom) / h * 100,
        }
    else:
        margins = {"Kiri": 0.0, "Atas": 0.0, "Kanan": 0.0, "Bawah": 0.0}

    alignment = {"left": 0, "center": 0, "right": 0}
    if len(combined) >= 3:
        alignment["left"] = _max_cluster([b["x"] / w for b in combined], 0.025)
        alignment["center"] = _max_cluster([(b["x"] + b["w"] / 2) / w for b in combined], 0.025)
        alignment["right"] = _max_cluster([(b["x"] + b["w"]) / w for b in combined], 0.025)
    best_alignment = max(alignment, key=alignment.get)
    alignment_count = alignment[best_alignment]
    alignment_share = alignment_count / max(1, len(combined))
    if len(combined) < 3:
        alignment_status = "Belum cukup elemen"
    elif alignment_share >= 0.58:
        alignment_status = "Pola alignment terlihat"
    else:
        alignment_status = "Alignment beragam"

    # Estimate visual weight from contrast, saturation and edge activity.
    scale = min(1.0, 420 / max(h, w))
    small = cv2.resize(rgb_image, (max(1, int(w * scale)), max(1, int(h * scale))),
                       interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(small, cv2.COLOR_RGB2GRAY).astype(np.float32)
    hsv = cv2.cvtColor(small, cv2.COLOR_RGB2HSV)
    sat = hsv[:, :, 1].astype(np.float32)
    edges = cv2.Canny(gray.astype(np.uint8), 50, 140).astype(np.float32) / 255
    contrast = np.abs(gray - np.median(gray))
    weight = 0.48 * contrast + 0.30 * sat + 0.22 * edges * 255
    weight = cv2.GaussianBlur(weight, (9, 9), 0)
    total_weight = float(weight.sum())
    if total_weight > 1e-6:
        yy, xx = np.indices(weight.shape)
        center_x = float((weight * (xx + 0.5)).sum() / total_weight / weight.shape[1])
        center_y = float((weight * (yy + 0.5)).sum() / total_weight / weight.shape[0])
        left_mass = float(weight[:, :weight.shape[1]//2].sum() / total_weight * 100)
        right_mass = 100 - left_mass
        top_mass = float(weight[:weight.shape[0]//2, :].sum() / total_weight * 100)
        bottom_mass = 100 - top_mass
    else:
        center_x = center_y = 0.5
        left_mass = right_mass = top_mass = bottom_mass = 50.0

    horizontal_balance = abs(left_mass - right_mass)
    vertical_balance = abs(top_mass - bottom_mass)
    if horizontal_balance < 12 and vertical_balance < 12:
        balance_status = "Relatif seimbang"
    elif horizontal_balance >= vertical_balance:
        balance_status = "Bobot visual cenderung kiri" if left_mass > right_mass else "Bobot visual cenderung kanan"
    else:
        balance_status = "Bobot visual cenderung atas" if top_mass > bottom_mass else "Bobot visual cenderung bawah"

    visual_area = sum(item["area_percent"] for item in visual_elements)
    largest_visual = max((item["area_percent"] for item in visual_elements), default=0.0)
    median_visual = float(np.median([item["area_percent"] for item in visual_elements])) if visual_elements else 0.0
    size_ratio = largest_visual / max(0.01, median_visual) if visual_elements else 0.0

    # Approximate spacing between boxes that share a row or column.
    gaps = []
    for i, first in enumerate(combined):
        for second in combined[i + 1:]:
            ax0, ay0 = first["x"], first["y"]
            ax1, ay1 = ax0 + first["w"], ay0 + first["h"]
            bx0, by0 = second["x"], second["y"]
            bx1, by1 = bx0 + second["w"], by0 + second["h"]
            overlap_y = max(0, min(ay1, by1) - max(ay0, by0))
            overlap_x = max(0, min(ax1, bx1) - max(ax0, bx0))
            if overlap_y >= 0.30 * min(first["h"], second["h"]):
                gap_x = max(bx0 - ax1, ax0 - bx1, 0)
                if gap_x > 0:
                    gaps.append(gap_x / max(1, w) * 100)
            if overlap_x >= 0.30 * min(first["w"], second["w"]):
                gap_y = max(by0 - ay1, ay0 - by1, 0)
                if gap_y > 0:
                    gaps.append(gap_y / max(1, h) * 100)
    if len(gaps) >= 3:
        mean_gap = float(np.mean(gaps))
        spacing_cv = float(np.std(gaps) / max(0.01, mean_gap))
        spacing_status = "Jarak relatif konsisten" if spacing_cv <= 0.45 else "Jarak cukup bervariasi"
    elif gaps:
        mean_gap = float(np.mean(gaps))
        spacing_cv = None
        spacing_status = "Belum cukup pasangan untuk dibandingkan"
    else:
        mean_gap = None
        spacing_cv = None
        spacing_status = "Belum dapat diukur"

    return {
        "element_count": len(combined),
        "text_count": len(text_boxes),
        "visual_count": len(visual_elements),
        "content_coverage_percent": coverage,
        "whitespace_percent": whitespace,
        "margins": margins,
        "min_margin_percent": min(margins.values()) if combined else 100.0,
        "alignment": alignment,
        "best_alignment": best_alignment,
        "alignment_share_percent": alignment_share * 100,
        "alignment_status": alignment_status,
        "visual_center_x": center_x,
        "visual_center_y": center_y,
        "left_weight_percent": left_mass,
        "right_weight_percent": right_mass,
        "top_weight_percent": top_mass,
        "bottom_weight_percent": bottom_mass,
        "horizontal_balance_delta": horizontal_balance,
        "vertical_balance_delta": vertical_balance,
        "balance_status": balance_status,
        "visual_area_sum_percent": visual_area,
        "largest_visual_percent": largest_visual,
        "median_visual_percent": median_visual,
        "largest_to_median_visual_ratio": size_ratio,
        "mean_spacing_percent": mean_gap,
        "spacing_variation": spacing_cv,
        "spacing_status": spacing_status,
        "edge_density_percent": float(np.count_nonzero(edges) / max(1, edges.size) * 100),
    }


def design_findings(
    aspect: dict,
    layout: dict,
    palette: dict,
    text_boxes: list[dict] | None = None,
) -> list[dict]:
    findings = []
    text_boxes = text_boxes or []

    if aspect and aspect.get("delta_percent", 0) > 4:
        findings.append({
            "level": "Perlu ditinjau",
            "category": "Proporsi",
            "title": "Rasio kanvas berbeda dari media tujuan",
            "detail": (
                f"Perbedaan rasio sekitar {aspect['delta_percent']:.1f}%. "
                f"Jika desain diisi penuh, sekitar {aspect['crop_percent']:.1f}% area pada sisi "
                f"{aspect['crop_axis']} berpotensi terpotong."
            ),
            "action": "Sesuaikan ukuran artboard dengan media akhir, lalu tata ulang elemen penting. Hindari meregangkan gambar.",
        })

    if layout.get("min_margin_percent", 100) < 2:
        findings.append({
            "level": "Prioritas tinggi",
            "category": "Safe area",
            "title": "Ada elemen yang sangat dekat dengan tepi",
            "detail": f"Margin terdekat dari gabungan kotak teks dan kandidat elemen visual sekitar {layout['min_margin_percent']:.1f}%.",
            "action": "Periksa apakah elemen memang sengaja dibuat bleed. Jika bukan, geser ke area aman agar tidak terasa sesak atau terpotong.",
        })
    elif layout.get("min_margin_percent", 100) < 4:
        findings.append({
            "level": "Perlu ditinjau",
            "category": "Safe area",
            "title": "Margin konten relatif sempit",
            "detail": f"Margin minimum sekitar {layout['min_margin_percent']:.1f}% dari dimensi kanvas.",
            "action": "Tinjau jarak elemen terhadap tepi dan sisakan ruang sesuai media serta kebutuhan cetak.",
        })

    if layout.get("horizontal_balance_delta", 0) > 25 or layout.get("vertical_balance_delta", 0) > 25:
        findings.append({
            "level": "Perlu ditinjau",
            "category": "Keseimbangan",
            "title": "Bobot visual cenderung terkonsentrasi pada satu sisi",
            "detail": (
                f"Selisih estimasi bobot kiri-kanan {layout['horizontal_balance_delta']:.1f} poin dan "
                f"atas-bawah {layout['vertical_balance_delta']:.1f} poin. Ini mengukur distribusi kontras, warna, dan tepi, "
                "bukan penilaian estetika mutlak."
            ),
            "action": "Periksa apakah fokus utama memang sengaja ditempatkan di sisi tersebut. Jika terasa berat, seimbangkan dengan ruang kosong, ukuran elemen, atau aksen di sisi berlawanan.",
        })

    if layout.get("element_count", 0) >= 5 and layout.get("alignment_share_percent", 100) < 42:
        findings.append({
            "level": "Perlu ditinjau",
            "category": "Alignment",
            "title": "Belum terlihat satu pola alignment yang dominan",
            "detail": (
                f"Pola tepi atau pusat terkuat hanya mencakup sekitar {layout['alignment_share_percent']:.0f}% "
                "dari kandidat elemen yang ditemukan."
            ),
            "action": "Pilih garis bantu utama (kiri, tengah, atau kanan) untuk kelompok elemen yang saling berkaitan. Jangan memaksakan semua elemen harus sejajar.",
        })

    if layout.get("spacing_variation") is not None and layout.get("spacing_variation", 0) > 0.85 and layout.get("element_count", 0) >= 5:
        findings.append({
            "level": "Kontekstual",
            "category": "Jarak antarelemen",
            "title": "Jarak antarelemen terlihat cukup bervariasi",
            "detail": (
                f"Variasi jarak terukur sekitar {layout['spacing_variation']:.2f} dibanding rata-ratanya. "
                "Perbedaan jarak bisa disengaja untuk memisahkan kelompok informasi."
            ),
            "action": "Periksa jarak pada elemen yang memiliki fungsi serupa. Gunakan jarak yang konsisten dalam satu kelompok dan jarak lebih besar untuk memisahkan kelompok berbeda.",
        })

    if palette.get("significant_color_count", 0) >= 5 and palette.get("average_saturation", 0) > 0.48:
        findings.append({
            "level": "Kontekstual",
            "category": "Warna",
            "title": "Warna aksen cukup beragam dan jenuh",
            "detail": (
                f"Terdeteksi {palette['significant_color_count']} kelompok warna signifikan dengan saturasi rata-rata "
                f"{palette['average_saturation']*100:.0f}%. Banyak warna kuat dapat membuat fokus saling bersaing."
            ),
            "action": "Tentukan satu warna utama, satu warna pendukung, dan satu aksen. Pertahankan warna lain hanya jika memiliki fungsi informasi.",
        })

    weak_text = [
        item for item in text_boxes
        if item.get("contrast", {}).get("ratio") is not None
        and item["contrast"]["ratio"] < 4.5
    ]
    if weak_text:
        findings.append({
            "level": "Perlu ditinjau",
            "category": "Keterbacaan",
            "title": "Ada tulisan dengan estimasi kontras rendah",
            "detail": f"{len(weak_text)} dari {len(text_boxes)} baris teks memiliki estimasi kontras lokal di bawah 4,5:1.",
            "action": "Perkuat perbedaan warna teks dan latar, atau tambahkan bidang solid/semi-transparan di belakang tulisan. Periksa manual jika latarnya berupa foto atau gradasi.",
        })

    if not findings:
        findings.append({
            "level": "Info",
            "category": "Ringkasan",
            "title": "Belum ada anomali visual yang kuat dari indikator otomatis",
            "detail": "Indikator awal tidak menemukan kondisi yang melewati ambang pemeriksaan. Ini bukan berarti desain pasti sempurna.",
            "action": "Lakukan pemeriksaan akhir terhadap tujuan komunikasi, keterbacaan, konsistensi gaya, dan kesesuaian dengan audiens.",
        })
    return findings


def draw_analysis_overlay(
    image: Image.Image,
    text_boxes: list[dict] | None = None,
    visual_elements: list[dict] | None = None,
    show_numbers: bool = True,
) -> Image.Image:
    """Create a numbered pointing map for OCR text and candidate visual regions."""
    canvas = image.copy().convert("RGB")
    draw = ImageDraw.Draw(canvas)
    scale = min(1.0, 1800 / max(canvas.size))
    if scale < 1:
        canvas = canvas.resize((int(canvas.width * scale), int(canvas.height * scale)), Image.Resampling.LANCZOS)
        draw = ImageDraw.Draw(canvas)

    line = max(2, int(min(canvas.size) * 0.0022))
    font = _font(max(12, int(min(canvas.size) * 0.015)), bold=True)
    text_boxes = text_boxes or []
    visual_elements = visual_elements or []

    # Visual regions are purple; text regions are teal.
    for index, item in enumerate(visual_elements, start=1):
        x0, y0 = int(item["x"] * scale), int(item["y"] * scale)
        x1 = int((item["x"] + item["w"]) * scale)
        y1 = int((item["y"] + item["h"]) * scale)
        color = (130, 85, 210)
        draw.rectangle((x0, y0, x1, y1), outline=color, width=line)
        if show_numbers:
            label = f"V{index}"
            bbox = draw.textbbox((0, 0), label, font=font)
            tw, th = bbox[2] + 10, bbox[3] + 7
            ly = max(0, y0 - th)
            draw.rounded_rectangle((x0, ly, x0 + tw, ly + th), radius=5, fill=color)
            draw.text((x0 + 5, ly + 2), label, font=font, fill="white")

    for index, item in enumerate(text_boxes, start=1):
        x0, y0 = int(item["x"] * scale), int(item["y"] * scale)
        x1 = int((item["x"] + item["w"]) * scale)
        y1 = int((item["y"] + item["h"]) * scale)
        ratio = item.get("contrast", {}).get("ratio")
        if item.get("confidence", 1) < 0.55 or ratio is None:
            color = (220, 151, 40)
        elif ratio < 4.5:
            color = (205, 70, 75)
        else:
            color = (20, 150, 155)
        draw.rectangle((x0, y0, x1, y1), outline=color, width=line)
        if show_numbers:
            label = f"T{index}"
            bbox = draw.textbbox((0, 0), label, font=font)
            tw, th = bbox[2] + 10, bbox[3] + 7
            ly = max(0, y0 - th)
            draw.rounded_rectangle((x0, ly, x0 + tw, ly + th), radius=5, fill=color)
            draw.text((x0 + 5, ly + 2), label, font=font, fill="white")

    return canvas


def make_palette_image(palette: dict, width: int = 1200, height: int = 300) -> Image.Image:
    colors = palette.get("colors", [])
    canvas = Image.new("RGB", (width, height), "#F5F7FA")
    draw = ImageDraw.Draw(canvas)
    if not colors:
        draw.text((30, 30), "Palet warna tidak tersedia", fill="#27364B", font=_font(22, True))
        return canvas

    gap = 14
    top = 20
    bottom = 92
    usable_w = width - 2 * gap
    swatch_w = max(1, (usable_w - gap * (len(colors)-1)) // len(colors))
    for i, item in enumerate(colors):
        x0 = gap + i * (swatch_w + gap)
        x1 = x0 + swatch_w
        draw.rounded_rectangle((x0, top, x1, height-bottom), radius=15, fill=item["hex"])
        draw.text((x0+2, height-bottom+12), item["hex"], fill="#1F2A3A", font=_font(18, True))
        draw.text((x0+2, height-bottom+40), f"{item['share_percent']:.1f}%", fill="#68778B", font=_font(15))
    return canvas


def make_weight_heatmap(rgb_image: np.ndarray, alpha: float = 0.42) -> Image.Image:
    h, w = rgb_image.shape[:2]
    scale = min(1.0, 700 / max(h, w))
    small = cv2.resize(rgb_image, (max(1, int(w*scale)), max(1, int(h*scale))),
                       interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(small, cv2.COLOR_RGB2GRAY).astype(np.float32)
    hsv = cv2.cvtColor(small, cv2.COLOR_RGB2HSV)
    sat = hsv[:, :, 1].astype(np.float32)
    edges = cv2.Canny(gray.astype(np.uint8), 50, 140).astype(np.float32) / 255
    weight = 0.48 * np.abs(gray - np.median(gray)) + 0.30 * sat + 0.22 * edges * 255
    weight = cv2.GaussianBlur(weight, (11, 11), 0)
    norm = cv2.normalize(weight, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
    heat = cv2.applyColorMap(norm, cv2.COLORMAP_TURBO)
    heat = cv2.cvtColor(heat, cv2.COLOR_BGR2RGB)
    overlay = cv2.addWeighted(small, 1 - alpha, heat, alpha, 0)
    return Image.fromarray(overlay)
