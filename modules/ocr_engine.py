"""Deteksi teks pada citra menggunakan OCR dengan pemetaan koordinat.

RapidOCR menjadi mesin utama dan diinisialisasi sekali melalui cache. Gambar
berukuran besar diperkecil sesuai batas sisi maksimum sebelum inferensi, lalu
koordinat poligon dikembalikan ke sistem koordinat gambar sumber. Tesseract
menjadi jalur alternatif bila RapidOCR tidak tersedia atau gagal.

POTONGAN KODE REPRESENTATIF
    scale = min(1.0, float(max_side) / max(original_w, original_h))
    output = engine(bgr)
    points = points / scale

Setiap baris teks menyimpan isi, confidence, poligon, kotak pembatas, dan
informasi mesin OCR bila tersedia. OCR dapat keliru pada font dekoratif, teks
kecil, perspektif, latar ramai, atau kontras rendah. Confidence merupakan skor
mesin, bukan verifikasi kebenaran isi tulisan.
"""


from __future__ import annotations

from functools import lru_cache
from typing import Any

import cv2
import numpy as np


@lru_cache(maxsize=1)
def get_ocr_engine():
    """Load RapidOCR once and reuse it during the Streamlit session."""
    try:
        from rapidocr import RapidOCR
    except ImportError as exc:
        raise RuntimeError(
            "RapidOCR belum terpasang. Jalankan: python -m pip install -r requirements.txt"
        ) from exc
    return RapidOCR()


def _to_list(value: Any):
    if value is None:
        return []
    if hasattr(value, "tolist"):
        return value.tolist()
    return list(value)


def detect_text(rgb_image: np.ndarray, max_side: int = 2200) -> list[dict]:
    """
    Detect text lines with RapidOCR.
    Output coordinates are mapped back to the original image.
    """
    if rgb_image is None or rgb_image.size == 0:
        return []

    original_h, original_w = rgb_image.shape[:2]
    scale = min(1.0, float(max_side) / max(original_w, original_h))

    if scale < 1.0:
        work = cv2.resize(
            rgb_image,
            (max(1, int(original_w * scale)), max(1, int(original_h * scale))),
            interpolation=cv2.INTER_AREA,
        )
    else:
        work = rgb_image.copy()

    bgr = cv2.cvtColor(work, cv2.COLOR_RGB2BGR)
    try:
        engine = get_ocr_engine()
        output = engine(bgr)
        polygons = _to_list(getattr(output, "boxes", None))
        texts = _to_list(getattr(output, "txts", None))
        scores = _to_list(getattr(output, "scores", None))
    except Exception:
        # Optional fallback: Tesseract is useful on systems where RapidOCR's
        # ONNX runtime is not installed. It still requires the Tesseract binary.
        try:
            import pytesseract
            from pytesseract import Output
            data = pytesseract.image_to_data(work, output_type=Output.DICT, config="--psm 11")
            detections = []
            for i, text in enumerate(data.get("text", [])):
                text = str(text).strip()
                if not text:
                    continue
                x, y = int(data["left"][i]), int(data["top"][i])
                bw, bh = int(data["width"][i]), int(data["height"][i])
                confidence = max(0.0, float(data["conf"][i]) / 100.0)
                if scale < 1.0:
                    x, y, bw, bh = [int(round(v / scale)) for v in (x, y, bw, bh)]
                detections.append({"text": text, "confidence": confidence,
                                   "polygon": [[x,y],[x+bw,y],[x+bw,y+bh],[x,y+bh]],
                                   "x": x, "y": y, "w": max(1,bw), "h": max(1,bh),
                                   "ocr_engine": "Tesseract fallback"})
            detections.sort(key=lambda item: (int(item["y"] / max(1, original_h * 0.018)), item["x"]))
            return detections
        except Exception as exc:
            raise RuntimeError(
                "OCR tidak tersedia. Pasang RapidOCR/ONNX Runtime atau Tesseract + pytesseract."
            ) from exc

    detections = []
    for index, polygon in enumerate(polygons):
        if index >= len(texts):
            break

        text = str(texts[index]).strip()
        if not text:
            continue

        points = np.asarray(polygon, dtype=np.float32).reshape(-1, 2)
        if points.shape[0] < 4:
            continue

        if scale < 1.0:
            points = points / scale

        points[:, 0] = np.clip(points[:, 0], 0, original_w - 1)
        points[:, 1] = np.clip(points[:, 1], 0, original_h - 1)

        x1 = int(np.floor(points[:, 0].min()))
        y1 = int(np.floor(points[:, 1].min()))
        x2 = int(np.ceil(points[:, 0].max()))
        y2 = int(np.ceil(points[:, 1].max()))

        width = max(1, x2 - x1)
        height = max(1, y2 - y1)

        try:
            confidence = float(scores[index]) if index < len(scores) else 0.0
        except (TypeError, ValueError):
            confidence = 0.0

        detections.append({
            "text": text,
            "confidence": confidence,
            "polygon": points.astype(int).tolist(),
            "x": x1,
            "y": y1,
            "w": width,
            "h": height,
        })

    # Sort by reading position: top-to-bottom, then left-to-right.
    detections.sort(key=lambda item: (
        int(item["y"] / max(1, original_h * 0.018)),
        item["x"]
    ))
    return detections
