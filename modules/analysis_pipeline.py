"""Orkestrasi analisis desain TitikRupa.

Modul ini menghubungkan komponen OCR, pengukuran keterbacaan, profil media,
analisis elemen visual, palet warna, dan penyusunan temuan menjadi satu hasil
analisis halaman. Fokusnya adalah menggabungkan keluaran tiap komponen, bukan
menjalankan satu algoritma computer vision tunggal.

ALUR IMPLEMENTASI
    Gambar dikonversi ke RGB, kemudian teks dideteksi oleh OCR. Setiap baris
    teks diperkaya dengan estimasi kontras lokal, tinggi tampilan, label ukuran,
    dan status keandalan. Deteksi yang memenuhi kriteria keandalan digunakan
    sebagai masukan profil komposisi dan layout agar kotak OCR yang meragukan
    tidak mendominasi pengukuran.

    Profil rasio kanvas, komposisi, hierarki, layout, dan warna dihitung secara
    terpisah. Pada mode cetak, effective PPI turut dihitung berdasarkan ukuran
    fisik. Temuan dari analisis visual dan kesiapan media kemudian digabungkan
    ke dalam satu struktur hasil.

POTONGAN KODE REPRESENTATIF
    rgb = np.asarray(image.convert("RGB"), dtype=np.uint8)
    raw_text = detect_text(rgb)
    review_detections = [item for item in detections if item["is_reliable"]]
    layout = layout_profile(rgb, review_detections, visual_elements)

    Potongan tersebut memperlihatkan aliran data utama: citra menjadi masukan
    OCR, hasil OCR disaring berdasarkan keandalan, lalu dipakai bersama
    kandidat elemen visual untuk menghitung profil tata letak.

KELUARAN
    analyze_page mengembalikan dimensi dan mode media, status OCR, deteksi teks
    dan visual, profil komposisi/hierarki/layout/palet, daftar temuan, ringkasan,
    serta representasi PNG dalam Base64 untuk citra asli, overlay, palet, dan
    heatmap. Estimasi otomatis tetap memiliki batas sesuai karakter gambar.
"""

from __future__ import annotations

import base64
import io
from typing import Any

import numpy as np
from PIL import Image

from modules.design_analysis import estimate_local_contrast, displayed_text_height, classify_text_size, recommendations_for_item
from modules.design_profile import PRESETS, aspect_profile, composition_profile, effective_ppi, hierarchy_profile, layout_recommendations
from modules.explanation_library import explain, finding_action
from modules.ocr_engine import detect_text
from modules.visual_analysis import (
    detect_visual_elements, palette_profile, layout_profile, design_findings,
    draw_analysis_overlay, make_palette_image, make_weight_heatmap,
)


def png_b64(image: Image.Image | np.ndarray) -> str:
    """Mengubah objek gambar atau array NumPy menjadi string PNG Base64.

    Data gambar diserialisasi ke buffer memori sebagai PNG terkompresi, lalu
    byte hasilnya dikodekan Base64 agar dapat disimpan di struktur hasil.
    """
    if isinstance(image, np.ndarray):
        image = Image.fromarray(image.astype(np.uint8))
    buff = io.BytesIO()
    image.save(buff, format="PNG", optimize=True)
    return base64.b64encode(buff.getvalue()).decode("ascii")


def analyze_page(
    image: Image.Image,
    target_preset: str = "Instagram feed 4:5",
    output_mode: str = "digital",
    print_width_cm: float = 60.0,
    print_height_cm: float = 80.0,
    target_ppi: int = 300,
) -> dict[str, Any]:
    """Menggabungkan seluruh tahap analisis menjadi satu struktur hasil.

    Target preset menentukan dimensi media digital atau ukuran fisik cetak.
    OCR menghasilkan kotak teks; metrik keterbacaan ditambahkan per baris.
    Deteksi yang lolos kriteria keandalan menjadi masukan analisis visual dan
    layout. Seluruh profil dan temuan akhirnya dikemas bersama gambar overlay.
    """
    image = image.convert("RGB")
    rgb = np.asarray(image, dtype=np.uint8)
    height, width = rgb.shape[:2]
    preset = PRESETS.get(target_preset, PRESETS["Instagram feed 4:5"])
    if preset.get("mode") == "print":
        target_w, target_h = preset["width_cm"], preset["height_cm"]
    else:
        target_w, target_h = preset["width_px"], preset["height_px"]

    ocr_status = "RapidOCR"
    try:
        raw_text = detect_text(rgb)
        if raw_text and raw_text[0].get("ocr_engine"):
            ocr_status = raw_text[0]["ocr_engine"]
    except Exception as exc:
        raw_text = []
        ocr_status = f"Tidak tersedia: {str(exc)[:100]}"

    detections = []
    for item in raw_text:
        row = dict(item)
        row["contrast"] = estimate_local_contrast(rgb, row)
        row["display_height"] = displayed_text_height(row, width)
        row["size_label"], row["size_priority"] = classify_text_size(row["display_height"])
        area_percent = (row["w"] * row["h"]) / max(1, width * height) * 100
        row["is_reliable"] = bool(row["confidence"] >= 0.55 and area_percent <= 12.0 and row["h"] <= height * 0.20)
        row["review_guidance"] = recommendations_for_item(
            row, row["contrast"], row["display_height"], "Teks isi", 360
        )
        detections.append(row)

    # Low-confidence, canvas-sized OCR regions are kept visible for manual
    # verification, but excluded from layout masks to avoid hiding artwork.
    review_detections = [item for item in detections if item["is_reliable"]]
    for point_id, item in enumerate(review_detections, start=1):
        item["point_id"] = point_id
    visual_elements = detect_visual_elements(rgb, review_detections)
    aspect = aspect_profile(width, height, target_w, target_h)
    composition = composition_profile(review_detections, width, height)
    hierarchy = hierarchy_profile(review_detections)
    layout = layout_profile(rgb, review_detections, visual_elements)
    palette = palette_profile(rgb)
    dpi = None
    if output_mode == "print":
        dpi = effective_ppi(width, height, print_width_cm, print_height_cm, target_ppi, "cover")
    findings = design_findings(aspect, layout, palette, review_detections)
    for item in layout_recommendations(aspect, composition, hierarchy, dpi, output_mode):
        findings.append({
            "level": item.get("level", "Perlu ditinjau"),
            "category": "Kesiapan media",
            "title": item.get("title", "Pemeriksaan desain"),
            "detail": item.get("detail", ""),
            "action": item.get("detail", "Periksa kembali file sumber."),
        })
    if dpi:
        findings.append({
            "level": "Sesuai" if dpi["ppi_effective"] >= target_ppi else "Perlu ditinjau",
            "category": "Resolusi cetak",
            "title": "Effective PPI",
            "detail": dpi["message"],
            "action": "Gunakan sumber beresolusi lebih tinggi atau sesuaikan ukuran cetak jika PPI berada di bawah kebutuhan produksi.",
        })

    overlay = draw_analysis_overlay(image, review_detections, visual_elements)
    palette_img = make_palette_image(palette)
    heatmap = make_weight_heatmap(rgb)
    priority_count = sum(1 for f in findings if f.get("level") in {"Prioritas tinggi", "Tinggi"})
    review_count = sum(1 for f in findings if f.get("level") in {"Perlu ditinjau", "Perlu diperiksa", "Perlu diperiksa", "Perlu ditinjau"})

    return {
        "width": width, "height": height, "target_preset": target_preset,
        "source_ratio": width / max(1, height), "aspect": aspect,
        "output_mode": output_mode, "dpi": dpi,
        "ocr_status": ocr_status, "text_count": len(detections), "reliable_text_count": len(review_detections), "visual_count": len(visual_elements),
        "detections": detections, "reliable_detections": review_detections, "visual_elements": visual_elements,
        "composition": composition, "hierarchy": hierarchy, "layout": layout,
        "palette": palette, "findings": findings,
        "priority_count": priority_count, "review_count": review_count,
        "summary": {
            "balance": layout["balance_status"],
            "alignment": layout["alignment_status"],
            "whitespace_percent": layout["whitespace_percent"],
            "text_coverage_percent": composition["text_coverage_percent"],
            "color_harmony": palette["harmony"],
            "aspect_status": aspect["status"],
            "ocr_status": ocr_status, "reliable_text_count": len(review_detections),
        },
        "images": {
            "original": png_b64(image),
            "pointing": png_b64(overlay),
            "palette": png_b64(palette_img),
            "heatmap": png_b64(heatmap),
        },
    }


def explain_finding(finding: dict) -> dict:
    """Memetakan temuan analisis ke penjelasan metrik yang sesuai.

    Kategori dan judul temuan dicocokkan dengan kunci pada METRIC_GUIDE.
    Penjelasan makna dan alasan berasal dari pustaka, sedangkan tindakan
    memprioritaskan saran yang sudah melekat pada temuan.
    """
    category = str(finding.get("category", "")).lower()
    title = str(finding.get("title", "")).lower()
    key = "aspect"
    if "warna" in category or "warna" in title:
        key = "color"
    elif "keseimbangan" in category or "bobot" in title:
        key = "balance"
    elif "alignment" in category or "alignment" in title:
        key = "alignment"
    elif "jarak" in category or "spacing" in title:
        key = "spacing"
    elif "margin" in title or "safe area" in title:
        key = "margin"
    elif "kontras" in title or "keterbacaan" in title:
        key = "contrast"
    elif "hierarki" in title or "tipografi" in category:
        key = "hierarchy"
    elif "ruang kosong" in title or "whitespace" in title:
        key = "whitespace"
    elif "ppi" in title or "resolusi" in title:
        key = "ppi"
    guide = explain(key)
    return {"meaning": guide["meaning"], "why": guide["why"], "action": finding.get("action") or guide["action"] or finding_action(finding)}
