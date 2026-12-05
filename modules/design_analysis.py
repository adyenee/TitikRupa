
"""Pengukuran keterbacaan dan hierarki teks pada desain.

Modul ini mengolah hasil kotak OCR menjadi indikator yang berhubungan dengan
keterbacaan. Kontras lokal diperkirakan dari warna median area di luar kotak
teks dan piksel di dalam kotak yang paling berbeda luminansinya. Tinggi teks
juga diproyeksikan ke lebar pratinjau tertentu, kemudian dikelompokkan ke
kategori ukuran.

POTONGAN KODE REPRESENTATIF
    bg_rgb = np.median(ring_pixels, axis=0)
    bg_lum = float(relative_luminance(bg_rgb))
    differences = np.abs(core_lum - bg_lum)
    cutoff = float(np.percentile(differences, 85))

Area luar kotak OCR menjadi perkiraan warna latar. Piksel di dalam kotak yang
memiliki perbedaan luminans lebih besar dipakai sebagai perkiraan foreground.
Rasio kontras dihitung dari luminans relatif sRGB yang telah dikonversi ke
ruang linear.

CATATAN INTERPRETASI
    Foto, gradasi, bayangan, outline, dan tekstur dapat mengganggu asumsi
    foreground-background. Karena itu hasil kontras diberi tingkat keandalan.
    Klasifikasi ukuran dan hierarki merupakan heuristik pratinjau, bukan standar
    tipografi universal atau pemahaman semantik atas fungsi teks.
"""

from __future__ import annotations

import numpy as np


def _srgb_to_linear(channel: np.ndarray) -> np.ndarray:
    """Mengubah kanal sRGB terenkode menjadi intensitas linear."""
    channel = np.asarray(channel, dtype=np.float64) / 255.0
    return np.where(
        channel <= 0.04045,
        channel / 12.92,
        ((channel + 0.055) / 1.055) ** 2.4,
    )


def relative_luminance(rgb: np.ndarray) -> np.ndarray:
    """Menghitung luminans relatif dengan bobot kanal merah, hijau, dan biru."""
    linear = _srgb_to_linear(np.asarray(rgb, dtype=np.float64))
    return (
        0.2126 * linear[..., 0]
        + 0.7152 * linear[..., 1]
        + 0.0722 * linear[..., 2]
    )


def contrast_ratio(lum_a: float, lum_b: float) -> float:
    """Menghitung rasio luminans antara warna yang lebih terang dan lebih gelap."""
    lighter = max(float(lum_a), float(lum_b))
    darker = min(float(lum_a), float(lum_b))
    return (lighter + 0.05) / (darker + 0.05)


def _rgb_hex(rgb_values) -> str:
    values = np.clip(np.asarray(rgb_values), 0, 255).astype(int)
    return "#{:02X}{:02X}{:02X}".format(*values.tolist())


def estimate_local_contrast(
    rgb_image: np.ndarray,
    box: dict,
    padding_ratio: float = 0.45,
) -> dict:
    """
    Estimate local text/background contrast from a raster crop.

    The median color in an expanded outer ring is treated as a background
    estimate. The most luminance-different pixels inside the OCR box are
    treated as likely foreground. This is intentionally labelled as an
    estimate because photographs, gradients, shadows and outlines can
    invalidate the assumption.
    """
    """Memperkirakan kontras teks terhadap latar di sekitar kotak OCR.

    Area luar kotak menjadi kandidat latar, sedangkan piksel bagian dalam yang
    berbeda luminans paling besar menjadi kandidat teks. Variasi warna pada
    cincin latar digunakan sebagai indikator keandalan estimasi.
    """
    image_h, image_w = rgb_image.shape[:2]
    x, y, w, h = box["x"], box["y"], box["w"], box["h"]

    pad_x = max(5, int(w * padding_ratio))
    pad_y = max(5, int(h * padding_ratio))
    x0, y0 = max(0, x - pad_x), max(0, y - pad_y)
    x1, y1 = min(image_w, x + w + pad_x), min(image_h, y + h + pad_y)

    crop = rgb_image[y0:y1, x0:x1].astype(np.uint8)
    if crop.size == 0:
        return {"ratio": None, "foreground": None, "background": None, "reliability": "Rendah"}

    # The OCR box is the inner text region; use its center as likely text pixels.
    ix0 = max(0, x - x0)
    iy0 = max(0, y - y0)
    ix1 = min(crop.shape[1], x + w - x0)
    iy1 = min(crop.shape[0], y + h - y0)
    core = crop[iy0:iy1, ix0:ix1]

    if core.size == 0 or min(core.shape[:2]) < 2:
        return {"ratio": None, "foreground": None, "background": None, "reliability": "Rendah"}

    # Build an outer ring while excluding the central OCR rectangle.
    yy, xx = np.indices(crop.shape[:2])
    ring_mask = np.ones(crop.shape[:2], dtype=bool)
    ring_mask[iy0:iy1, ix0:ix1] = False
    ring_pixels = crop[ring_mask]

    if ring_pixels.shape[0] < 10:
        # Very tight OCR boxes: use the crop border as a fallback.
        border = np.concatenate([
            crop[0, :, :], crop[-1, :, :],
            crop[:, 0, :], crop[:, -1, :]
        ], axis=0)
        ring_pixels = border

    bg_rgb = np.median(ring_pixels, axis=0)
    bg_lum = float(relative_luminance(bg_rgb))

    core_lum = relative_luminance(core).reshape(-1)
    core_rgb = core.reshape(-1, 3)

    differences = np.abs(core_lum - bg_lum)
    if differences.size < 5 or float(np.percentile(differences, 90)) < 0.025:
        return {
            "ratio": None,
            "foreground": None,
            "background": _rgb_hex(bg_rgb),
            "reliability": "Rendah",
        }

    # Use the 15% of inner pixels that differ most from the estimated background.
    cutoff = float(np.percentile(differences, 85))
    foreground_pixels = core_rgb[differences >= cutoff]
    if foreground_pixels.shape[0] < 3:
        return {
            "ratio": None,
            "foreground": None,
            "background": _rgb_hex(bg_rgb),
            "reliability": "Rendah",
        }

    fg_rgb = np.median(foreground_pixels, axis=0)
    fg_lum = float(relative_luminance(fg_rgb))
    ratio = contrast_ratio(fg_lum, bg_lum)

    # A noisy/varied background ring makes the estimate less trustworthy.
    ring_lum = relative_luminance(ring_pixels)
    ring_spread = float(np.percentile(ring_lum, 90) - np.percentile(ring_lum, 10))
    reliability = "Sedang" if ring_spread <= 0.18 else "Rendah"

    return {
        "ratio": float(ratio),
        "foreground": _rgb_hex(fg_rgb),
        "background": _rgb_hex(bg_rgb),
        "reliability": reliability,
    }


def displayed_text_height(box: dict, image_width: int, target_display_width: int = 360) -> float:
    """Memproyeksikan tinggi kotak OCR ke ukuran lebar pratinjau tertentu."""
    if image_width <= 0:
        return 0.0
    return float(box["h"]) * float(target_display_width) / float(image_width)


def classify_text_size(display_height: float) -> tuple[str, str]:
    """Mengelompokkan tinggi teks pratinjau ke label dan tingkat prioritas heuristik."""
    """
    Practical preview heuristic, not a typography standard.
    Values refer to detected line-box height after scaling to display width.
    """
    if display_height < 12:
        return "Sangat kecil", "high"
    if display_height < 16:
        return "Kecil", "medium"
    if display_height < 22:
        return "Cukup", "low"
    return "Relatif besar", "low"


def analyze_hierarchy(items: list[dict], image_height: int) -> dict:
    """Membandingkan tinggi kotak teks terbesar dengan tinggi median deteksi.

    Rasio ukuran dan posisi vertikal kandidat terbesar menjadi indikator awal
    hierarki; fungsi ini tidak mengetahui makna semantik setiap baris teks.
    """
    if not items:
        return {
            "candidate_index": None,
            "ratio": None,
            "status": "Belum dapat dinilai",
            "message": "OCR belum menemukan teks yang dapat dibandingkan."
        }

    heights = np.array([max(1, item["h"]) for item in items], dtype=float)
    largest_index = int(np.argmax(heights))
    median_height = float(np.median(heights))
    ratio = float(heights[largest_index] / max(1.0, median_height))
    candidate = items[largest_index]
    top_position = candidate["y"] / max(1, image_height)

    if ratio < 1.25:
        status = "Perlu ditinjau"
        message = (
            "Ukuran baris teks terbesar belum jauh berbeda dari ukuran tipikal teks lain. "
            "Judul mungkin belum cukup menonjol hanya melalui ukuran."
        )
    else:
        status = "Ada pembeda ukuran"
        message = (
            "Ada perbedaan ukuran antara teks terbesar dan teks tipikal. "
            "Ini membantu membangun hierarki, tetapi warna, ketebalan, posisi, dan jarak belum dinilai."
        )

    if top_position > 0.55:
        message += " Kandidat teks terbesar berada di area bawah; pastikan memang itu informasi utama yang ingin ditonjolkan."

    return {
        "candidate_index": largest_index,
        "ratio": ratio,
        "status": status,
        "message": message,
    }


def recommendations_for_item(
    item: dict,
    contrast: dict,
    display_height: float,
    role: str = "Teks isi",
    display_width: int = 360,
) -> list[dict]:
    """Menyusun temuan per baris berdasarkan confidence, ukuran, dan kontras.

    Ambang ukuran mengikuti lebar pratinjau, sedangkan ambang kontras berbeda
    untuk teks besar dan teks isi. Keluaran berupa daftar temuan terstruktur.
    """
    suggestions = []

    if item["confidence"] < 0.55:
        suggestions.append({
            "priority": "Periksa",
            "title": "Hasil pembacaan teks perlu dikonfirmasi",
            "body": "OCR kurang yakin membaca baris ini. Periksa apakah teks yang dikenali sudah sama dengan tulisan pada desain."
        })

    size_label, _ = classify_text_size(display_height)
    if display_height < 16:
        suggestions.append({
            "priority": "Tinggi",
            "title": f"Ukuran teks tampak {size_label.lower()} pada pratinjau layar",
            "body": (
                f"Pada simulasi lebar {display_width} px, baris ini diperkirakan tampil kurang dari 16 piksel. "
                "Perbesar teks, ringkas kalimat, atau pecah informasi menjadi beberapa poin."
            )
        })

    ratio = contrast.get("ratio")
    if role != "Dekoratif / abaikan" and ratio is not None:
        threshold = 3.0 if role == "Judul / teks besar" else 4.5
        if ratio < threshold:
            suggestions.append({
                "priority": "Tinggi" if ratio < 3.0 else "Sedang",
                "title": "Perbedaan warna teks dan latar perlu diperkuat",
                "body": (
                    f"Estimasi kontras lokal sekitar {ratio:.2f}:1, di bawah patokan "
                    f"{threshold:.1f}:1 yang dipilih. Coba gelapkan teks, cerahkan latar, "
                    "atau tambahkan bidang warna solid di belakang tulisan."
                )
            })
        elif contrast.get("reliability") == "Rendah":
            suggestions.append({
                "priority": "Perlu konfirmasi",
                "title": "Latar di sekitar teks cukup bervariasi",
                "body": "Estimasi warna lokal kurang stabil karena latar memiliki variasi. Periksa area ini secara visual atau ukur pasangan warna langsung dari file desain."
            })
    elif role != "Dekoratif / abaikan" and ratio is None:
        suggestions.append({
            "priority": "Perlu konfirmasi",
            "title": "Kontras lokal belum dapat dihitung dengan cukup yakin",
            "body": "Latar mungkin berupa foto, gradasi, atau tekstur. Periksa apakah huruf tetap jelas pada semua bagian di belakangnya."
        })

    if len(item["text"]) > 55:
        suggestions.append({
            "priority": "Sedang",
            "title": "Baris teks cukup panjang",
            "body": "Pertimbangkan memecah informasi panjang menjadi beberapa poin atau subjudul supaya lebih mudah dipindai."
        })

    if not suggestions and role != "Dekoratif / abaikan":
        suggestions.append({
            "priority": "Info",
            "title": "Belum ada masalah otomatis yang menonjol",
            "body": "Pertahankan tampilan ini, tetapi tetap periksa keterbacaan pada ukuran tampilan sebenarnya dan mintalah orang lain mencoba membacanya."
        })

    return suggestions
