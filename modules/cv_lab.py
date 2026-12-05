"""CATATAN IMPLEMENTASI MATERI
---------------------------
Bab 02 — Dasar Citra Digital
    Implementasi mencakup grayscale, kuantisasi, sampling, interpolasi, operasi piksel, 
    logika biner, dan geometri. Preset HD Upscale memakai interpolasi Lanczos4 serta 
    sharpening opsional.

Bab 03 — Transformasi Intensitas dan Filter Spasial
    Intensitas diolah melalui transformasi negatif, log, gamma, peregangan
    kontras, threshold, histogram, dan filter spasial. Auto Enhance bekerja
    pada kanal luminans LAB: peregangan persentil, CLAHE, lalu sharpening ringan.

Bab 04 — Domain Frekuensi
    FFT 2D memindahkan representasi citra ke spektrum frekuensi. Filter LPF, HPF,
    band, dan notch membentuk mask spektrum sebelum inverse FFT. Preset Frequency
    Cleanup memakai Gaussian low-pass pada luminans dan mencampurkan hasilnya
    dengan citra awal; noise halus dapat berkurang, tetapi detail kecil juga
    berpotensi melembut.

Bab 06 — Pemrosesan Citra Warna
    Implementasi mencakup representasi RGB, CMY, HSI, HSV, YCbCr, pseudocolor,
    slicing, segmentasi warna, dan operasi kanal. Color Balance Assist memakai
    asumsi gray-world: rerata kanal RGB diseimbangkan, lalu vibrance diatur
    melalui kanal saturasi HSV. Cast warna yang disengaja dapat ikut berubah.

Bab 09 — Morfologi Citra
    Operasi biner dan grayscale menggunakan structuring element, antara lain
    erosi, dilasi, opening, closing, gradient, pengisian lubang, komponen
    terhubung, convex hull, skeleton, thinning, thickening, dan pruning.
    Preset Rapikan Scan & Logo menerapkan median, opening, dan closing pada
    luminans LAB, kemudian mencampurkan hasil sesuai kekuatan pemrosesan.

Bab 10 — Segmentasi Citra
    Fitur mencakup deteksi tepi, Hough, thresholding, region growing,
    split-merge, watershed, dan perbandingan dua frame. Quick Background Cutout
    memakai GrabCut dengan rectangle awal, perapian mask morfologi, dan
    Gaussian feather pada kanal alpha. Metode ini bukan pengenalan objek semantik.

Bab 11 — Representasi dan Deskripsi
    Kontur dan region diringkas melalui luas, perimeter, circularity, solidity,
    chain code, pendekatan poligon, radial signature, Fourier descriptors,
    Hu moments, PCA, GLCM, topologi, dan skeleton. Layout Guide menggabungkan
    rule of thirds, respons tepi, tekstur/kontras, saturasi, dan pusat saliency
    sebagai petunjuk visual, bukan keputusan komposisi otomatis.

POTONGAN KODE REPRESENTATIF
----------------------------
    gray = _gray(rgb)
    spectrum = np.fft.fftshift(np.fft.fft2(gray.astype(np.float32)))
    mag = 20 * np.log1p(np.abs(spectrum))

    Potongan tersebut menggambarkan transformasi citra grayscale ke domain
    frekuensi. FFT 2D menghasilkan spektrum kompleks, fftshift memusatkan
    komponen frekuensi rendah, dan magnitudo logaritmik membentuk representasi
    yang dapat divisualisasikan.

    out, metrics = run_operation(rgb, operation, params)
    Struktur keluaran memisahkan citra hasil dari metrik pengukuran. Metrik
    dapat memuat parameter algoritma, dimensi, energi frekuensi, geometri,
    statistik tekstur, atau jumlah region sesuai operasi yang dipilih.

CATATAN UMUM
------------
Modul menggunakan OpenCV, NumPy, dan Pillow. Setiap operasi menghasilkan citra
keluaran beserta metrik numerik yang menjelaskan prosesnya. Pemrosesan bersifat
klasik dan berbasis piksel/kontur, bukan pemahaman semantik atas isi gambar.
Interpretasi tetap bergantung pada karakter gambar dan tujuan penggunaannya.
"""
from __future__ import annotations

import io
import math
from typing import Any

import cv2
import numpy as np
from PIL import Image


def _gray(rgb: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY) if rgb.ndim == 3 else rgb.copy()


def _rgb(image: np.ndarray) -> np.ndarray:
    if image.ndim == 2:
        return cv2.cvtColor(image.astype(np.uint8), cv2.COLOR_GRAY2RGB)
    if image.shape[2] == 4:
        image = image[:, :, :3]
    return np.clip(image, 0, 255).astype(np.uint8)


def _u8(image: np.ndarray) -> np.ndarray:
    return np.clip(np.rint(image), 0, 255).astype(np.uint8)


def _kernel(size: int, shape: str = "ellipse") -> np.ndarray:
    size = int(np.clip(size, 1, 51))
    if size % 2 == 0:
        size += 1
    shape_code = {
        "rect": cv2.MORPH_RECT,
        "cross": cv2.MORPH_CROSS,
        "ellipse": cv2.MORPH_ELLIPSE,
    }.get(shape, cv2.MORPH_ELLIPSE)
    return cv2.getStructuringElement(shape_code, (size, size))


def _binary(gray: np.ndarray, threshold: int = 127, method: str = "otsu") -> np.ndarray:
    if method == "otsu":
        _, mask = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    else:
        _, mask = cv2.threshold(gray, int(np.clip(threshold, 0, 255)), 255, cv2.THRESH_BINARY)
    # Prefer the smaller foreground for object/shape operations.
    if np.mean(mask > 0) > 0.55:
        mask = cv2.bitwise_not(mask)
    return mask


def _skeleton(binary: np.ndarray, kernel: np.ndarray | None = None) -> np.ndarray:
    img = binary.copy()
    kernel = kernel if kernel is not None else cv2.getStructuringElement(cv2.MORPH_CROSS, (3, 3))
    skel = np.zeros_like(img)
    limit = max(img.shape) + 2
    for _ in range(limit):
        if cv2.countNonZero(img) == 0:
            break
        eroded = cv2.erode(img, kernel)
        opened = cv2.dilate(eroded, kernel)
        residue = cv2.subtract(img, opened)
        skel = cv2.bitwise_or(skel, residue)
        img = eroded
    return skel




def _zhang_suen_thin(binary: np.ndarray) -> np.ndarray:
    """Vectorised Zhang-Suen thinning for a binary foreground mask."""
    img = (binary > 0).astype(np.uint8)
    changed = True
    rounds = 0
    while changed and rounds < 150:
        changed = False; rounds += 1
        for phase in (0, 1):
            p = np.pad(img, 1, mode="constant")
            p2, p3, p4 = p[:-2,1:-1], p[:-2,2:], p[1:-1,2:]
            p5, p6, p7 = p[2:,2:], p[2:,1:-1], p[2:,:-2]
            p8, p9 = p[1:-1,:-2], p[:-2,:-2]
            center = p[1:-1,1:-1]
            neighbors = [p2,p3,p4,p5,p6,p7,p8,p9]
            count = sum(neighbors)
            seq = neighbors + [p2]
            transitions = sum(((seq[i] == 0) & (seq[i+1] == 1)).astype(np.uint8) for i in range(8))
            condition = (center == 1) & (count >= 2) & (count <= 6) & (transitions == 1)
            if phase == 0:
                condition &= (p2*p4*p6 == 0) & (p4*p6*p8 == 0)
            else:
                condition &= (p2*p4*p8 == 0) & (p2*p6*p8 == 0)
            if np.any(condition):
                center[condition] = 0; changed = True
            img = p[1:-1,1:-1]
    return (img * 255).astype(np.uint8)


def _prune_skeleton(skeleton: np.ndarray, max_branch: int = 8) -> tuple[np.ndarray, int]:
    sk = (skeleton > 0).astype(np.uint8)
    h, w = sk.shape
    removed = 0
    # Trace short endpoint-to-junction spurs. Long branches are retained.
    for _ in range(2):
        padded = np.pad(sk, 1)
        neighbors = np.zeros_like(sk, dtype=np.uint8)
        for dy in (-1,0,1):
            for dx in (-1,0,1):
                if dx or dy: neighbors += padded[1+dy:1+dy+h,1+dx:1+dx+w]
        endpoints = np.argwhere((sk == 1) & (neighbors == 1))
        remove = set()
        for sy, sx in endpoints:
            path = [(int(sy),int(sx))]; prev = None; cur = (int(sy),int(sx))
            while len(path) <= max_branch:
                y,x = cur; nxt = []
                for dy in (-1,0,1):
                    for dx in (-1,0,1):
                        if not (dx or dy): continue
                        ny,nx=y+dy,x+dx
                        if 0 <= ny < h and 0 <= nx < w and sk[ny,nx] and (ny,nx) != prev:
                            nxt.append((ny,nx))
                if len(nxt) != 1:
                    if len(nxt) >= 2 and len(path) <= max_branch:
                        remove.update(path)
                    break
                prev, cur = cur, nxt[0]
                if cur in path: break
                path.append(cur)
            else:
                continue
        for y,x in remove:
            if sk[y,x]: sk[y,x]=0; removed += 1
    return sk*255, removed

def _fill_holes(binary: np.ndarray) -> np.ndarray:
    padded = cv2.copyMakeBorder(binary, 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=0)
    flood = padded.copy()
    flood_mask = np.zeros((flood.shape[0] + 2, flood.shape[1] + 2), np.uint8)
    cv2.floodFill(flood, flood_mask, (0, 0), 255)
    holes = cv2.bitwise_not(flood)[1:-1, 1:-1]
    return cv2.bitwise_or(binary, holes)


def _frequency_filter(gray: np.ndarray, kind: str, params: dict) -> tuple[np.ndarray, dict]:
    """Menerapkan mask frekuensi pada spektrum FFT citra grayscale.

    Jarak setiap frekuensi dihitung dari pusat spektrum. Mask ideal, Gaussian,
    atau Butterworth kemudian meloloskan/menolak rentang tertentu; inverse FFT
    mengubah spektrum hasil filter kembali menjadi citra spasial.
    """
    src = gray.astype(np.float32)
    h, w = src.shape
    spectrum = np.fft.fftshift(np.fft.fft2(src))
    yy, xx = np.indices((h, w))
    cy, cx = h // 2, w // 2
    distance = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
    radius = max(2.0, float(params.get("radius", 35)))
    order = max(1, int(params.get("order", 2)))
    filter_type = str(params.get("filter_type", "gaussian")).lower()

    if filter_type == "ideal":
        low = (distance <= radius).astype(np.float32)
    elif filter_type == "butterworth":
        low = 1.0 / (1.0 + (distance / radius) ** (2 * order))
    else:
        low = np.exp(-(distance ** 2) / (2 * radius ** 2)).astype(np.float32)

    if kind == "freq_lpf":
        mask = low
    elif kind == "freq_hpf":
        mask = 1.0 - low
    elif kind in {"freq_band_reject", "freq_band_pass"}:
        inner = max(1.0, float(params.get("inner_radius", radius * 0.55)))
        outer = max(inner + 1, float(params.get("outer_radius", radius * 1.5)))
        band = ((distance >= inner) & (distance <= outer)).astype(np.float32)
        mask = band if kind == "freq_band_pass" else 1.0 - band
    elif kind == "freq_notch":
        dx = float(params.get("notch_x", 55))
        dy = float(params.get("notch_y", 0))
        notch_r = max(1.0, float(params.get("notch_radius", 8)))
        d1 = np.sqrt((xx - (cx + dx)) ** 2 + (yy - (cy + dy)) ** 2)
        d2 = np.sqrt((xx - (cx - dx)) ** 2 + (yy - (cy - dy)) ** 2)
        mask = np.ones_like(distance, dtype=np.float32)
        mask[(d1 <= notch_r) | (d2 <= notch_r)] = 0.0
    else:
        mask = low

    filtered = np.fft.ifft2(np.fft.ifftshift(spectrum * mask)).real
    output = _u8(filtered)
    return output, {
        "radius": radius,
        "filter_type": filter_type,
        "frequency_mask_mean": float(np.mean(mask)),
        "spectrum_energy_before": float(np.mean(np.abs(spectrum))),
        "spectrum_energy_after": float(np.mean(np.abs(spectrum * mask))),
    }


def _glcm_features(gray: np.ndarray, levels: int = 16) -> dict:
    """Mengukur tekstur melalui GLCM dan statistik intensitas.

    Intensitas dikuantisasi menjadi sejumlah level. Pasangan piksel pada beberapa
    arah membentuk matriks ko-kemunculan; matriks ini menjadi dasar contrast,
    homogeneity, energy, correlation, dan entropy.
    """
    levels = int(np.clip(levels, 4, 32))
    quant = np.floor(gray.astype(np.float32) * levels / 256).astype(np.int32)
    quant = np.clip(quant, 0, levels - 1)
    h, w = quant.shape
    offsets = [(0, 1), (1, 1), (1, 0), (-1, 1)]
    matrix = np.zeros((levels, levels), np.float64)
    for dy, dx in offsets:
        y0, y1 = max(0, -dy), min(h, h - dy)
        x0, x1 = max(0, -dx), min(w, w - dx)
        if y1 <= y0 or x1 <= x0:
            continue
        a = quant[y0:y1, x0:x1].ravel()
        b = quant[y0 + dy:y1 + dy, x0 + dx:x1 + dx].ravel()
        np.add.at(matrix, (a, b), 1)
        np.add.at(matrix, (b, a), 1)
    matrix /= max(1.0, matrix.sum())
    i, j = np.indices(matrix.shape)
    contrast = float(np.sum(matrix * (i - j) ** 2))
    homogeneity = float(np.sum(matrix / (1.0 + np.abs(i - j))))
    energy = float(np.sum(matrix ** 2))
    px = matrix.sum(axis=1)
    py = matrix.sum(axis=0)
    mux = float(np.sum(np.arange(levels) * px))
    muy = float(np.sum(np.arange(levels) * py))
    sigx = math.sqrt(float(np.sum(((np.arange(levels) - mux) ** 2) * px)))
    sigy = math.sqrt(float(np.sum(((np.arange(levels) - muy) ** 2) * py)))
    correlation = float(np.sum(matrix * (i - mux) * (j - muy)) / max(1e-9, sigx * sigy))
    entropy = float(-np.sum(matrix[matrix > 0] * np.log2(matrix[matrix > 0])))
    values=gray.astype(np.float32)/255.0; mean=float(values.mean()); std=float(values.std())
    skew=float(np.mean(((values-mean)/(std+1e-9))**3)) if std>1e-9 else 0.0
    uniformity=float(np.sum((cv2.calcHist([gray],[0],None,[256],[0,256]).ravel()/gray.size)**2))
    smoothness=float(1-1/(1+std**2))
    spectrum=np.abs(np.fft.fftshift(np.fft.fft2(values))); spectrum[gray.shape[0]//2,gray.shape[1]//2]=0
    peak=np.unravel_index(int(np.argmax(spectrum)),spectrum.shape)
    peak_angle=float(math.degrees(math.atan2(peak[0]-gray.shape[0]/2,peak[1]-gray.shape[1]/2)))
    return {
        "glcm_contrast": contrast, "glcm_homogeneity": homogeneity, "glcm_energy": energy,
        "glcm_correlation": correlation, "glcm_entropy": entropy, "glcm_levels": levels,
        "texture_mean":mean,"texture_std":std,"texture_smoothness":smoothness,
        "texture_skewness":skew,"texture_uniformity":uniformity,
        "spectral_peak_angle_deg":peak_angle,"spectral_peak_frequency":float(np.max(spectrum)),
    }


def _contour_data(gray: np.ndarray, threshold: int = 127) -> tuple[np.ndarray, list[np.ndarray]]:
    mask = _binary(gray, threshold, "otsu")
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    contours = sorted(contours, key=cv2.contourArea, reverse=True)
    return mask, contours


def _chain_code(contour: np.ndarray, limit: int = 180) -> str:
    pts = contour.reshape(-1, 2)
    if len(pts) < 2:
        return "—"
    dirs = {(1, 0): "0", (1, 1): "1", (0, 1): "2", (-1, 1): "3",
            (-1, 0): "4", (-1, -1): "5", (0, -1): "6", (1, -1): "7"}
    codes = []
    for a, b in zip(pts[:-1], pts[1:]):
        dx, dy = int(np.sign(b[0] - a[0])), int(np.sign(b[1] - a[1]))
        codes.append(dirs.get((dx, dy), "?"))
    return "".join(codes[:limit]) + ("…" if len(codes) > limit else "")


def _draw_signature(gray: np.ndarray, contour: np.ndarray) -> tuple[np.ndarray, dict]:
    canvas = np.full((300, 760, 3), 249, np.uint8)
    pts = contour.reshape(-1, 2).astype(np.float32)
    m = cv2.moments(contour)
    if abs(m["m00"]) < 1e-8:
        return canvas, {"signature_samples": 0}
    cx, cy = m["m10"] / m["m00"], m["m01"] / m["m00"]
    radial = np.sqrt((pts[:, 0] - cx) ** 2 + (pts[:, 1] - cy) ** 2)
    if len(radial) > 360:
        idx = np.linspace(0, len(radial) - 1, 360).astype(int)
        radial = radial[idx]
    maxr = max(1.0, float(radial.max()))
    norm = radial / maxr
    sig_mean=float(norm.mean()); sig_std=float(norm.std()); sig_skew=float(np.mean(((norm-sig_mean)/(sig_std+1e-9))**3)) if sig_std>1e-9 else 0.0
    poly = []
    for i, val in enumerate(norm):
        x = int(28 + i / max(1, len(norm) - 1) * 704)
        y = int(260 - val * 210)
        poly.append((x, y))
    if len(poly) > 1:
        cv2.polylines(canvas, [np.asarray(poly, np.int32)], False, (105, 82, 230), 2, cv2.LINE_AA)
    cv2.line(canvas, (28, 260), (732, 260), (185, 190, 204), 1)
    cv2.putText(canvas, "Radial signature r(theta)", (28, 28), cv2.FONT_HERSHEY_SIMPLEX, .7, (35, 42, 60), 2)
    return canvas, {"signature_samples": int(len(norm)), "signature_mean": sig_mean, "signature_variance": sig_std**2, "signature_skewness": sig_skew}


def _shape_analysis(rgb: np.ndarray, params: dict, mode: str) -> tuple[np.ndarray, dict]:
    """Menghitung deskriptor dari kontur foreground terbesar.

    Mask Otsu membentuk objek biner, kontur terluar dipilih, lalu geometri,
    momen, sumbu, dan deskriptor dihitung sesuai mode yang dipilih. Ketepatan
    hasil bergantung pada pemisahan foreground dan background.
    """
    gray = _gray(rgb)
    mask, contours = _contour_data(gray, int(params.get("threshold", 127)))
    canvas = rgb.copy()
    if not contours:
        return _rgb(canvas), {"message": "Objek foreground tidak ditemukan. Ubah polaritas atau ambang segmentasi."}
    contour = contours[0]
    area = float(cv2.contourArea(contour))
    perimeter = float(cv2.arcLength(contour, True))
    hull = cv2.convexHull(contour)
    hull_area = float(cv2.contourArea(hull))
    compactness = (perimeter ** 2 / area) if area > 0 else 0.0
    circularity = (4 * math.pi * area / (perimeter ** 2)) if perimeter > 0 else 0.0
    solidity = area / hull_area if hull_area > 0 else 0.0
    pts = contour.reshape(-1, 2).astype(np.float32)
    if len(pts) > 600:
        pts = pts[np.linspace(0, len(pts) - 1, 600).astype(int)]
    diameter = 0.0
    if len(pts) >= 2:
        # Convex hull vertex set gives a compact approximation of the diameter.
        hp = cv2.convexHull(pts).reshape(-1, 2)
        if len(hp) > 300:
            hp = hp[np.linspace(0, len(hp) - 1, 300).astype(int)]
        for point in hp:
            d = np.sqrt(((hp - point) ** 2).sum(axis=1))
            diameter = max(diameter, float(d.max()))
    major = minor = eccentricity = None
    if len(contour) >= 5:
        ellipse = cv2.fitEllipse(contour)
        major, minor = sorted([float(ellipse[1][0]), float(ellipse[1][1])], reverse=True)
        eccentricity = math.sqrt(max(0.0, 1.0 - (minor / max(major, 1e-9)) ** 2))
        cv2.ellipse(canvas, ellipse, (255, 180, 70), 2)
    cv2.drawContours(canvas, [contour], -1, (38, 210, 190), 2)
    cv2.drawContours(canvas, [hull], -1, (150, 100, 255), 2)
    components, labels, stats, centroids = cv2.connectedComponentsWithStats(mask, connectivity=8)
    holes_mask = cv2.subtract(_fill_holes(mask), mask)
    holes_n, _ = cv2.connectedComponents(holes_mask, connectivity=8)
    hole_count = max(0, holes_n - 1)
    euler = max(0, components - 1) - hole_count
    moments = cv2.moments(contour)
    hu = cv2.HuMoments(moments).flatten()
    hu_log = [-float(np.sign(v) * np.log10(abs(v))) if abs(v) > 1e-30 else 0.0 for v in hu]
    if mode == "boundary_chain":
        full_code = _chain_code(contour, limit=len(contour))
        numeric=[int(ch) for ch in full_code if ch.isdigit()]
        diff_code=[(numeric[(i+1)%len(numeric)]-numeric[i])%8 for i in range(len(numeric))] if numeric else []
        canonical=min((diff_code[i:]+diff_code[:i] for i in range(len(diff_code))), default=[])
        result = {"chain_code_8_direction": full_code[:180] + ("…" if len(full_code)>180 else ""), "chain_code_length": int(len(contour)),
                  "shape_number_rotation_invariant": "".join(map(str,canonical[:180])),
                  "boundary_points": int(len(contour)), "start_point": [int(contour[0, 0, 0]), int(contour[0, 0, 1])]}
    elif mode == "polygon_approx":
        epsilon_ratio = float(params.get("epsilon", 0.02))
        approx = cv2.approxPolyDP(contour, max(1.0, epsilon_ratio * perimeter), True)
        cv2.polylines(canvas, [approx], True, (255, 80, 115), 3)
        result = {"polygon_vertices": int(len(approx)), "original_boundary_points": int(len(contour)),
                  "approximation_epsilon": epsilon_ratio, "perimeter": perimeter}
    elif mode == "shape_signature":
        signature_img, sig_metrics = _draw_signature(gray, contour)
        canvas = signature_img
        result = sig_metrics
    elif mode == "fourier_descriptors":
        complex_pts = pts[:, 0] + 1j * pts[:, 1]
        coeff = np.fft.fft(complex_pts)
        keep = int(np.clip(params.get("coefficients", 12), 4, max(4, len(coeff))))
        mag = np.abs(coeff)
        normalized = mag[1:keep + 1] / max(1e-9, mag[1] if len(mag) > 1 else 1)
        result = {"fourier_coefficients_kept": keep, "fourier_descriptor_preview": [round(float(v), 4) for v in normalized[:12]],
                  "fourier_low_frequency_energy_percent": float(np.sum(mag[:keep] ** 2) / max(1e-9, np.sum(mag ** 2)) * 100)}
    elif mode == "hu_moments":
        result = {f"hu_moment_{i+1}": float(v) for i, v in enumerate(hu_log)}
    elif mode == "pca_shape":
        cov = np.cov(pts.T) if len(pts) > 2 else np.eye(2)
        vals, vecs = np.linalg.eigh(cov)
        order = np.argsort(vals)[::-1]
        vals, vecs = vals[order], vecs[:, order]
        center = pts.mean(axis=0)
        for idx, scale in [(0, 3.0), (1, 2.0)]:
            end = center + vecs[:, idx] * math.sqrt(max(vals[idx], 0)) * scale
            start = center - vecs[:, idx] * math.sqrt(max(vals[idx], 0)) * scale
            cv2.line(canvas, tuple(np.round(start).astype(int)), tuple(np.round(end).astype(int)), (255, 190, 70) if idx == 0 else (100, 220, 255), 2)
        result = {"principal_axis_angle_deg": float(math.degrees(math.atan2(vecs[1, 0], vecs[0, 0]))),
                  "eigenvalue_major": float(vals[0]), "eigenvalue_minor": float(vals[1]),
                  "axis_ratio": float(math.sqrt(max(vals[0], 0) / max(vals[1], 1e-9)))}
    else:
        result = {}
    base = {
        "area_px": area, "perimeter_px": perimeter, "compactness_p2_over_a": compactness,
        "circularity": circularity, "solidity": solidity, "diameter_px": diameter,
        "major_axis_px": major, "minor_axis_px": minor, "eccentricity": eccentricity,
        "connected_components": max(0, components - 1), "holes": hole_count, "euler_number": euler,
        "convex_deficiency_px": max(0.0, hull_area - area),
    }
    base.update(result)
    return _rgb(canvas), base


def run_operation(rgb: np.ndarray, operation: str, params: dict[str, Any] | None = None,
                  second_rgb: np.ndarray | None = None) -> tuple[np.ndarray, dict[str, Any]]:
    """Menjalankan satu operasi Computer Vision dan mengembalikan (citra, metrik).

    Parameter operasi menentukan algoritma dan nilai parameternya. second_rgb
    dipakai pada analisis perbedaan dua frame. Keluaran metrik menyimpan ukuran
    input/output, parameter utama, dan hasil pengukuran yang relevan.
    """
    params = params or {}
    rgb = _rgb(np.asarray(rgb, dtype=np.uint8))
    gray = _gray(rgb)
    h, w = gray.shape
    metrics: dict[str, Any] = {"operation": operation, "input_width": w, "input_height": h}
    out: np.ndarray

    # Bab 02 — Dasar Citra Digital: piksel, sampling, kuantisasi, dan geometri.
    if operation == "upscale_hd":
        # Lanczos4 menghitung nilai piksel baru dari tetangga berbobot sinc;
        # sharpening ringan menonjolkan tepi setelah interpolasi, bukan detail baru.
        requested_scale = float(np.clip(params.get("scale", 2.0), 1.25, 4.0))
        max_pixels = int(np.clip(params.get("max_pixels", 32_000_000), 4_000_000, 40_000_000))
        max_side = 8000
        allowed_scale = min(math.sqrt(max_pixels / max(1, w * h)), max_side / max(w, h))
        scale = max(1.0, min(requested_scale, allowed_scale))
        new_w, new_h = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
        out = cv2.resize(rgb, (new_w, new_h), interpolation=cv2.INTER_LANCZOS4)
        sharpen = float(np.clip(params.get("sharpen", 0.18), 0.0, 0.65))
        if sharpen > 0:
            blur = cv2.GaussianBlur(out, (0, 0), 1.0)
            out = _u8(cv2.addWeighted(out.astype(np.float32), 1.0 + sharpen, blur.astype(np.float32), -sharpen, 0))
        metrics.update({
            "requested_scale": requested_scale, "actual_scale": round(scale, 3),
            "interpolation": "Lanczos4", "sharpen_amount": sharpen,
            "input_megapixels": round((w * h) / 1_000_000, 3),
            "output_megapixels": round((new_w * new_h) / 1_000_000, 3),
            "detail_reconstruction": False,
            "quality_note": "Upscale interpolasi meningkatkan jumlah piksel, tetapi tidak menciptakan detail asli yang tidak ada pada sumber.",
        })
    elif operation == "grayscale":
        out = gray
        metrics["colour_space"] = "Grayscale"
    elif operation == "quantize":
        levels = int(np.clip(params.get("levels", 8), 2, 256))
        step = 255 / max(1, levels - 1)
        out = _u8(np.round(gray / step) * step)
        metrics.update({"quantization_levels": levels, "gray_levels_before": int(np.unique(gray).size),
                        "gray_levels_after": int(np.unique(out).size)})
    elif operation == "sampling":
        scale = float(np.clip(params.get("scale", 0.5), 0.1, 2.0))
        interp = str(params.get("interpolation", "nearest"))
        anti_alias = bool(params.get("anti_alias", False))
        method = {"nearest": cv2.INTER_NEAREST, "bilinear": cv2.INTER_LINEAR,
                  "bicubic": cv2.INTER_CUBIC, "area": cv2.INTER_AREA}.get(interp, cv2.INTER_NEAREST)
        small_w, small_h = max(1, int(w * scale)), max(1, int(h * scale))
        source = cv2.GaussianBlur(rgb, (5, 5), 0) if anti_alias and scale < 1 else rgb
        small = cv2.resize(source, (small_w, small_h), interpolation=cv2.INTER_AREA if scale < 1 else method)
        out = cv2.resize(small, (w, h), interpolation=method)
        metrics.update({"sampling_scale": scale, "sampled_width": small_w, "sampled_height": small_h,
                        "interpolation": interp, "anti_alias_prefilter": anti_alias,
                        "note": "Skala turun tanpa pra-filter dapat memunculkan aliasing/moiré."})
    elif operation == "interpolation":
        scale = float(np.clip(params.get("scale", 1.5), 0.5, 3.0))
        interp = str(params.get("interpolation", "bicubic"))
        method = {"nearest": cv2.INTER_NEAREST, "bilinear": cv2.INTER_LINEAR,
                  "bicubic": cv2.INTER_CUBIC}.get(interp, cv2.INTER_CUBIC)
        out = cv2.resize(rgb, (max(1, int(w * scale)), max(1, int(h * scale))), interpolation=method)
        metrics.update({"scale_factor": scale, "interpolation": interp, "output_width": out.shape[1], "output_height": out.shape[0]})
    elif operation == "pixel_neighborhood":
        x = int(np.clip(params.get("x", w // 2), 0, w - 1)); y = int(np.clip(params.get("y", h // 2), 0, h - 1))
        p = int(gray[y, x]); n4 = []
        for dx, dy, name in [(0, -1, "atas"), (-1, 0, "kiri"), (1, 0, "kanan"), (0, 1, "bawah")]:
            if 0 <= x + dx < w and 0 <= y + dy < h:
                n4.append({"arah": name, "x": x + dx, "y": y + dy, "intensitas": int(gray[y + dy, x + dx])})
        n8 = []
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if (dx or dy) and 0 <= x + dx < w and 0 <= y + dy < h:
                    n8.append(int(gray[y + dy, x + dx]))
        out = rgb.copy(); cv2.drawMarker(out, (x, y), (255, 70, 110), cv2.MARKER_CROSS, 24, 2)
        metrics.update({"pixel_coordinate": [x, y], "pixel_intensity": p, "N4": n4, "N8_intensities": n8,
                        "distance_D4_to_right": 1, "distance_D8_to_diagonal": 1, "distance_euclidean_to_diagonal": round(math.sqrt(2), 3)})
    elif operation == "geometric_transform":
        angle = float(params.get("angle", 15)); tx = float(params.get("translate_x", 0)); ty = float(params.get("translate_y", 0))
        matrix = cv2.getRotationMatrix2D((w/2, h/2), angle, 1.0); matrix[0,2] += tx; matrix[1,2] += ty
        out = cv2.warpAffine(rgb, matrix, (w,h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT, borderValue=(255,255,255))
        metrics.update({"rotation_degrees":angle,"translation_x":tx,"translation_y":ty,"interpolation":"bicubic"})
    elif operation == "logical_ops":
        op = str(params.get("logic", "and"))
        if second_rgb is None and op != "not": raise ValueError("Operasi logika AND/OR/XOR memerlukan gambar kedua.")
        a = cv2.threshold(gray, int(params.get("threshold",127)),255,cv2.THRESH_BINARY)[1]
        if op == "not": out=cv2.bitwise_not(a)
        else:
            second = cv2.resize(_rgb(second_rgb),(w,h),interpolation=cv2.INTER_AREA)
            b = cv2.threshold(_gray(second), int(params.get("threshold",127)),255,cv2.THRESH_BINARY)[1]
            if op == "or": out=cv2.bitwise_or(a,b)
            elif op == "xor": out=cv2.bitwise_xor(a,b)
            else: out=cv2.bitwise_and(a,b)
        metrics.update({"logical_operation":op,"foreground_percent":float(np.mean(out>0)*100)})
    elif operation == "pixel_arithmetic":
        op = str(params.get("math", "add")); amount = float(params.get("amount", 25))
        if op == "subtract": out = _u8(rgb.astype(float) - amount)
        elif op == "multiply": out = _u8(rgb.astype(float) * amount)
        elif op == "divide": out = _u8(rgb.astype(float) / max(0.01, amount))
        else: out = _u8(rgb.astype(float) + amount)
        metrics.update({"pixel_operation": op, "scalar": amount})

    # Bab 03 — Transformasi Intensitas dan Filter Spasial.
    elif operation == "auto_enhance":
        # Auto Enhance memproses luminans LAB agar perubahan kontras tidak
        # langsung menggeser kanal warna; CLAHE menyeimbangkan kontras lokal.
        lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB)
        light = lab[:, :, 0]
        p_low, p_high = np.percentile(light, [1.5, 98.5])
        stretched = _u8((light.astype(np.float32) - p_low) * 255.0 / max(1.0, p_high - p_low))
        clahe = cv2.createCLAHE(clipLimit=float(np.clip(params.get("clip_limit", 1.7), 1.0, 3.0)),
                                tileGridSize=(8, 8)).apply(stretched)
        strength = float(np.clip(params.get("strength", 0.72), 0.0, 1.0))
        enhanced = _u8(light.astype(np.float32) * (1.0 - strength) + clahe.astype(np.float32) * strength)
        sharp = float(np.clip(params.get("sharpen", 0.18), 0.0, 0.55))
        if sharp > 0:
            soft = cv2.GaussianBlur(enhanced, (0, 0), 1.0)
            enhanced = _u8(cv2.addWeighted(enhanced.astype(np.float32), 1.0 + sharp, soft.astype(np.float32), -sharp, 0))
        lab[:, :, 0] = enhanced
        out = cv2.cvtColor(lab, cv2.COLOR_LAB2RGB)
        metrics.update({
            "brightness_before": float(np.mean(light)),
            "brightness_after": float(np.mean(enhanced)),
            "contrast_std_before": float(np.std(light)),
            "contrast_std_after": float(np.std(enhanced)),
            "enhancement_strength": strength, "sharpen_amount": sharp,
            "clipped_high_percent": float(np.mean(enhanced >= 250) * 100),
        })
    elif operation == "negative":
        out = 255 - rgb
    elif operation == "log_transform":
        c = 255 / max(1e-9, math.log1p(255))
        out = _u8(c * np.log1p(gray.astype(np.float32)))
    elif operation == "gamma":
        gamma = float(np.clip(params.get("gamma", 0.65), 0.1, 4.0))
        out = _u8(255 * (gray.astype(np.float32) / 255) ** gamma)
        metrics["gamma"] = gamma
    elif operation == "contrast_stretch":
        low, high = np.percentile(gray, [float(params.get("low_percentile", 2)), float(params.get("high_percentile", 98))])
        out = _u8((gray.astype(np.float32) - low) * 255 / max(1, high - low))
        metrics.update({"input_p2": float(low), "input_p98": float(high)})
    elif operation == "threshold":
        method = str(params.get("method", "otsu")); threshold = int(params.get("threshold", 127))
        if method == "adaptive":
            block = int(np.clip(params.get("block_size", 31), 3, 99)); block += (block % 2 == 0)
            out = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, block, 5)
            metrics.update({"threshold_method": "adaptive Gaussian", "block_size": block})
        elif method == "iterative":
            t = float(np.mean(gray)); iterations = 0
            while iterations < 100:
                a = gray[gray <= t]; b = gray[gray > t]
                if not len(a) or not len(b): break
                next_t = (float(a.mean()) + float(b.mean())) / 2
                iterations += 1
                if abs(next_t - t) < 0.5: t = next_t; break
                t = next_t
            _, out = cv2.threshold(gray, int(t), 255, cv2.THRESH_BINARY)
            metrics.update({"threshold_method":"iterative global", "threshold_value":float(t), "iterations":iterations})
        elif method == "otsu":
            actual, out = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            metrics.update({"threshold_method": "Otsu", "threshold_value": float(actual)})
        else:
            _, out = cv2.threshold(gray, threshold, 255, cv2.THRESH_BINARY)
            metrics.update({"threshold_method": "global", "threshold_value": threshold})
        metrics["foreground_percent"] = float(np.mean(out > 0) * 100)
    elif operation == "threshold_multi":
        t1,t2 = np.percentile(gray,[33.3,66.6]); out=np.zeros_like(gray); out[gray>t1]=127; out[gray>t2]=255
        metrics.update({"threshold_1":float(t1),"threshold_2":float(t2),"classes":3})
    elif operation == "local_enhancement":
        k=int(np.clip(params.get("kernel",31),3,99)); k += (k%2==0)
        local_mean=cv2.blur(gray.astype(np.float32),(k,k))
        local_mean_sq=cv2.blur(gray.astype(np.float32)**2,(k,k))
        local_std=np.sqrt(np.maximum(0,local_mean_sq-local_mean**2))
        global_mean=float(np.mean(gray)); global_std=float(np.std(gray))
        k0=float(params.get("k0",0.4)); k1=float(params.get("k1",0.02)); k2=float(params.get("k2",0.4)); gain=float(params.get("gain",2.0))
        selected=(local_mean<=k0*global_mean)&(local_std>=k1*global_std)&(local_std<=k2*global_std)
        out=gray.astype(np.float32).copy(); out[selected]*=gain; out=_u8(out)
        metrics.update({"local_kernel":k,"global_mean":global_mean,"global_std":global_std,"enhanced_pixel_percent":float(selected.mean()*100),"gain":gain})
    elif operation == "combined_enhancement":
        smooth=cv2.GaussianBlur(gray,(5,5),1.0)
        lap=cv2.Laplacian(smooth,cv2.CV_32F,ksize=3)
        sharpen=gray.astype(np.float32)-lap
        gx=cv2.Sobel(gray,cv2.CV_32F,1,0,ksize=3); gy=cv2.Sobel(gray,cv2.CV_32F,0,1,ksize=3)
        grad=cv2.magnitude(gx,gy); grad=grad/max(1,float(grad.max()))*255
        weight=float(np.clip(params.get("gradient_weight",0.25),0,1))
        out=_u8((1-weight)*sharpen+weight*grad)
        metrics.update({"gradient_weight":weight,"method":"Gaussian pre-smoothing + Laplacian sharpening + Sobel detail blend"})
    elif operation == "histogram_equalization":
        out = cv2.equalizeHist(gray)
        metrics["histogram_entropy_before"] = float(_entropy(gray))
        metrics["histogram_entropy_after"] = float(_entropy(out))
    elif operation == "histogram_matching":
        target = str(params.get("target", "uniform"))
        hist = cv2.calcHist([gray], [0], None, [256], [0, 256]).ravel()
        src_cdf = np.cumsum(hist) / max(1.0, hist.sum())
        if target == "gaussian":
            x = np.linspace(-3, 3, 256); target_hist = np.exp(-0.5 * x*x)
        else:
            target_hist = np.ones(256, dtype=np.float64)
        target_cdf = np.cumsum(target_hist) / target_hist.sum()
        lut = np.searchsorted(target_cdf, src_cdf, side="left").clip(0, 255).astype(np.uint8)
        out = cv2.LUT(gray, lut)
        metrics.update({"histogram_target": target, "entropy_before": float(_entropy(gray)), "entropy_after": float(_entropy(out))})
    elif operation == "clahe":
        clip = float(np.clip(params.get("clip_limit", 2.0), 0.5, 8.0))
        tile = int(np.clip(params.get("tile_size", 8), 4, 24))
        out = cv2.createCLAHE(clipLimit=clip, tileGridSize=(tile, tile)).apply(gray)
        metrics.update({"clip_limit": clip, "tile_size": tile})
    elif operation == "bit_plane":
        bit = int(np.clip(params.get("bit", 7), 0, 7))
        out = (((gray >> bit) & 1) * 255).astype(np.uint8)
        metrics["bit_plane"] = bit
    elif operation in {"mean_filter", "median_filter", "gaussian_filter", "min_filter", "max_filter", "laplacian", "unsharp", "highboost", "sobel", "prewitt", "roberts"}:
        k = int(np.clip(params.get("kernel", 5), 3, 31)); k += (k % 2 == 0)
        if operation == "mean_filter": out = cv2.blur(rgb, (k, k)); metrics["kernel"] = k
        elif operation == "median_filter": out = cv2.medianBlur(rgb, k); metrics["kernel"] = k
        elif operation == "min_filter": out = cv2.erode(gray, np.ones((k,k),np.uint8)); metrics["kernel"] = k
        elif operation == "max_filter": out = cv2.dilate(gray, np.ones((k,k),np.uint8)); metrics["kernel"] = k
        elif operation == "gaussian_filter":
            sigma = float(np.clip(params.get("sigma", 1.2), 0.1, 10)); out = cv2.GaussianBlur(rgb, (k, k), sigma)
            metrics.update({"kernel": k, "sigma": sigma})
        elif operation == "laplacian":
            lap = cv2.Laplacian(gray, cv2.CV_32F, ksize=3); out = _u8(np.abs(lap) * float(params.get("gain", 1.0)))
        elif operation in {"unsharp", "highboost"}:
            sigma = float(np.clip(params.get("sigma", 1.2), 0.1, 10)); amount = float(np.clip(params.get("amount", 1.0 if operation == "unsharp" else 2.5), 0.1, 5))
            blur = cv2.GaussianBlur(rgb, (0, 0), sigma)
            out = _u8(rgb.astype(np.float32) + amount * (rgb.astype(np.float32) - blur.astype(np.float32)))
            metrics.update({"sigma": sigma, "boost_amount": amount})
        else:
            if operation == "sobel":
                gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3); gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
            elif operation == "prewitt":
                gx = cv2.filter2D(gray, cv2.CV_32F, np.array([[-1,0,1],[-1,0,1],[-1,0,1]], np.float32))
                gy = cv2.filter2D(gray, cv2.CV_32F, np.array([[-1,-1,-1],[0,0,0],[1,1,1]], np.float32))
            else:
                gx = cv2.filter2D(gray, cv2.CV_32F, np.array([[1,0],[0,-1]], np.float32))
                gy = cv2.filter2D(gray, cv2.CV_32F, np.array([[0,1],[-1,0]], np.float32))
            mag = cv2.magnitude(gx, gy); out = _u8(mag / max(1, float(mag.max())) * 255)
            metrics["gradient_mean"] = float(np.mean(mag))

    # Bab 04 — Domain Frekuensi: FFT, mask frekuensi, dan inverse FFT.
    elif operation == "fft_spectrum":
        spectrum = np.fft.fftshift(np.fft.fft2(gray.astype(np.float32)))
        mag = 20 * np.log1p(np.abs(spectrum))
        out = _u8(mag / max(1e-9, float(mag.max())) * 255)
        metrics.update({"fft_width": w, "fft_height": h, "dc_component": float(np.abs(spectrum[h//2, w//2])),
                        "spectrum_dynamic_range": float(mag.max() - mag.min()),
                        "dft_operation_scale": int(h*w*max(h,w)),
                        "fft_operation_scale_estimate": int(h*w*max(1, math.log2(max(h,w))))})
    elif operation == "zero_padding":
        padded = cv2.copyMakeBorder(gray, 0, h, 0, w, cv2.BORDER_CONSTANT, value=0)
        spectrum = np.fft.fftshift(np.fft.fft2(padded.astype(np.float32)))
        mag = 20*np.log1p(np.abs(spectrum)); out = _u8(mag/max(1e-9,float(mag.max()))*255)
        metrics.update({"padded_width":int(padded.shape[1]),"padded_height":int(padded.shape[0]),
                        "note":"Zero-padding menambah kerapatan sampel spektrum, bukan detail citra asli."})
    elif operation == "frequency_cleanup":
        # Gaussian low-pass meredam komponen frekuensi tinggi pada luminans;
        # hasil inverse FFT dicampur dengan sumber agar intensitas efek terkontrol.
        lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB)
        light = lab[:, :, 0].astype(np.float32)
        radius = float(np.clip(params.get("radius", 48), 8, 220))
        strength = float(np.clip(params.get("strength", 0.38), 0.0, 1.0))
        spectrum = np.fft.fftshift(np.fft.fft2(light))
        yy, xx = np.indices(light.shape)
        cy, cx = h // 2, w // 2
        distance = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
        low_pass = np.exp(-(distance ** 2) / (2.0 * radius ** 2))
        filtered = np.fft.ifft2(np.fft.ifftshift(spectrum * low_pass)).real
        cleaned = _u8(light * (1.0 - strength) + filtered * strength)
        lab[:, :, 0] = cleaned
        out = cv2.cvtColor(lab, cv2.COLOR_LAB2RGB)
        high = distance > radius
        before_energy = float(np.mean(np.abs(spectrum[high]) ** 2)) if np.any(high) else 0.0
        after_energy = float(np.mean(np.abs((spectrum * low_pass)[high]) ** 2)) if np.any(high) else 0.0
        metrics.update({
            "frequency_radius": radius, "blend_strength": strength,
            "high_frequency_energy_before": before_energy,
            "high_frequency_energy_after": after_energy,
            "high_frequency_energy_reduction_percent": float((1 - after_energy / max(before_energy, 1e-9)) * 100),
            "note": "Penyaringan frekuensi tinggi dapat mengurangi noise halus, tetapi juga dapat melembutkan detail kecil.",
        })
    elif operation in {"freq_lpf", "freq_hpf", "freq_band_reject", "freq_band_pass", "freq_notch"}:
        out, extra = _frequency_filter(gray, operation, params); metrics.update(extra)
    elif operation in {"freq_laplacian", "freq_unsharp", "freq_highboost"}:
        src=gray.astype(np.float32); spectrum=np.fft.fftshift(np.fft.fft2(src))
        yy,xx=np.indices(gray.shape); distance=np.sqrt((xx-w//2)**2+(yy-h//2)**2); radius=max(2.0,float(params.get("radius",35)))
        low=np.exp(-(distance**2)/(2*radius**2)); amount=float(np.clip(params.get("amount",1.0 if operation=="freq_unsharp" else 2.0),0.1,5.0))
        if operation=="freq_laplacian":
            gain=float(np.clip(params.get("gain",1.0),0.1,5.0)); mask=-(4*math.pi**2)*(distance/max(h,w))**2
            filtered=np.fft.ifft2(np.fft.ifftshift(spectrum*mask)).real; out=_u8(np.abs(filtered)*gain/max(1e-9,float(np.abs(filtered).max()))*255)
            metrics.update({"laplacian_gain":gain,"filter_response_mean":float(np.mean(mask))})
        else:
            mask=1.0+amount*(1.0-low); filtered=np.fft.ifft2(np.fft.ifftshift(spectrum*mask)).real; out=_u8(filtered)
            metrics.update({"frequency_radius":radius,"boost_amount":amount,"filter_response_mean":float(np.mean(mask))})
    elif operation == "homomorphic":
        gamma_l = float(np.clip(params.get("gamma_l", 0.6), 0.05, 1.0)); gamma_h = float(np.clip(params.get("gamma_h", 1.8), 1.0, 3.0))
        d0 = float(np.clip(params.get("radius", 35), 2, 200)); c = float(np.clip(params.get("slope", 1.0), 0.1, 5))
        log_img = np.log1p(gray.astype(np.float32)); spectrum = np.fft.fftshift(np.fft.fft2(log_img))
        yy, xx = np.indices(gray.shape); d2 = (xx - w//2) ** 2 + (yy - h//2) ** 2
        highpass = (gamma_h - gamma_l) * (1 - np.exp(-c * d2 / (d0 ** 2))) + gamma_l
        filtered = np.fft.ifft2(np.fft.ifftshift(spectrum * highpass)).real
        out = _u8(np.expm1(filtered)); metrics.update({"gamma_low": gamma_l, "gamma_high": gamma_h, "cutoff": d0})

    # Bab 06 — Pemrosesan Citra Warna dan representasi ruang warna.
    elif operation == "auto_color_balance":
        # Gray-world menyamakan rerata kanal RGB sebagai titik netral perkiraan;
        # penguatan dibatasi dan dicampur agar perubahan warna tidak berlebihan.
        source = rgb.astype(np.float32)
        channel_means = source.reshape(-1, 3).mean(axis=0)
        target_mean = float(np.mean(channel_means))
        gains = np.clip(target_mean / np.maximum(channel_means, 1.0), 0.82, 1.22)
        balanced = np.clip(source * gains.reshape(1, 1, 3), 0, 255)
        strength = float(np.clip(params.get("strength", 0.45), 0.0, 1.0))
        blended = source * (1.0 - strength) + balanced * strength
        vibrance = float(np.clip(params.get("vibrance", 1.05), 0.8, 1.35))
        hsv = cv2.cvtColor(_u8(blended), cv2.COLOR_RGB2HSV).astype(np.float32)
        hsv[:, :, 1] = np.clip(hsv[:, :, 1] * vibrance, 0, 255)
        out = cv2.cvtColor(_u8(hsv), cv2.COLOR_HSV2RGB)
        metrics.update({
            "red_gain": float(gains[0]), "green_gain": float(gains[1]), "blue_gain": float(gains[2]),
            "balance_strength": strength, "vibrance_factor": vibrance,
            "mean_channel_before": [float(v) for v in channel_means],
            "mean_channel_after": [float(v) for v in out.reshape(-1, 3).mean(axis=0)],
            "note": "Koreksi gray-world adalah saran awal; pertahankan cast warna jika memang bagian dari identitas desain.",
        })
    elif operation == "color_model":
        model = str(params.get("model", "HSV")).upper(); channel = str(params.get("channel", "all")).lower()
        if model == "HSV": converted = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV); names = ["Hue", "Saturation", "Value"]
        elif model == "YCBCR": converted = cv2.cvtColor(rgb, cv2.COLOR_RGB2YCrCb); names = ["Y", "Cr", "Cb"]
        elif model == "CMY": converted = 255 - rgb; names = ["Cyan", "Magenta", "Yellow"]
        elif model == "HSI":
            f = rgb.astype(np.float32) / 255; r, g, b = f[:,:,0], f[:,:,1], f[:,:,2]
            intensity = (r + g + b) / 3
            saturation = 1 - np.minimum(np.minimum(r, g), b) / np.maximum(intensity, 1e-6)
            numerator = 0.5 * ((r-g) + (r-b)); denominator = np.sqrt((r-g)**2 + (r-b)*(g-b)) + 1e-6
            theta = np.arccos(np.clip(numerator / denominator, -1, 1)); hue = np.where(b <= g, theta, 2*np.pi-theta) / (2*np.pi)
            converted = np.stack([hue*255, saturation*255, intensity*255], axis=-1).astype(np.uint8); names = ["Hue", "Saturation", "Intensity"]
        elif model == "CMYK":
            f = rgb.astype(np.float32) / 255; k = 1 - np.max(f, axis=2); den = np.maximum(1-k, 1e-6)
            converted = np.stack([(1-f[:,:,0]-k)/den, (1-f[:,:,1]-k)/den, (1-f[:,:,2]-k)/den, k], axis=-1)
            converted = _u8(converted * 255); names = ["Cyan", "Magenta", "Yellow", "Key"]
        else:
            converted = rgb.copy(); names = ["Red", "Green", "Blue"]
        idx = {"red":0,"green":1,"blue":2,"hue":0,"cyan":0,"y":0,"saturation":1,"magenta":1,"cr":1,"value":2,"yellow":2,"cb":2,"intensity":2,"key":3}.get(channel)
        if channel == "all" or idx is None or idx >= converted.shape[2]: out = converted[:,:,:3] if converted.shape[2] >= 3 else converted
        else: out = converted[:,:,idx]
        metrics.update({"colour_model": model, "channel": channel, "channels": names})
    elif operation == "gray_to_color":
        t=gray.astype(np.float32)/255.0; phase=float(params.get("phase",0.0))
        r=0.5+0.5*np.sin(2*np.pi*t+phase); g=0.5+0.5*np.sin(2*np.pi*t+phase+2*np.pi/3); b=0.5+0.5*np.sin(2*np.pi*t+phase+4*np.pi/3)
        out=_u8(np.stack([r,g,b],axis=-1)*255); metrics.update({"mapping":"three phase-shifted sinusoidal functions","phase":phase})
    elif operation in {"pseudocolor", "intensity_slicing"}:
        if operation == "intensity_slicing":
            low = int(np.clip(params.get("low", 80), 0, 255)); high = int(np.clip(params.get("high", 180), low, 255))
            mask = (gray >= low) & (gray <= high)
            out = cv2.cvtColor(cv2.applyColorMap(gray, cv2.COLORMAP_TURBO), cv2.COLOR_BGR2RGB)
            out[~mask] = np.repeat(gray[~mask, None], 3, axis=1)
            metrics.update({"intensity_low": low, "intensity_high": high, "selected_percent": float(mask.mean()*100)})
        else:
            cmap = str(params.get("colormap", "turbo")).lower()
            cmap_code = {"jet":cv2.COLORMAP_JET,"viridis":cv2.COLORMAP_VIRIDIS,"inferno":cv2.COLORMAP_INFERNO,
                         "plasma":cv2.COLORMAP_PLASMA,"turbo":cv2.COLORMAP_TURBO,"hot":cv2.COLORMAP_HOT}.get(cmap, cv2.COLORMAP_TURBO)
            out = cv2.cvtColor(cv2.applyColorMap(gray, cmap_code), cv2.COLOR_BGR2RGB)
            metrics["colormap"] = cmap
    elif operation == "color_adjust":
        hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV).astype(np.float32)
        hue_shift = float(params.get("hue_shift", 0)); sat_gain = float(np.clip(params.get("saturation_gain", 1.0), 0, 3))
        value_gamma = float(np.clip(params.get("value_gamma", 1.0), 0.2, 3.0))
        hsv[:,:,0] = (hsv[:,:,0] + hue_shift/2) % 180
        hsv[:,:,1] = np.clip(hsv[:,:,1] * sat_gain, 0, 255)
        hsv[:,:,2] = np.clip(255 * (hsv[:,:,2] / 255) ** value_gamma, 0, 255)
        out = cv2.cvtColor(_u8(hsv), cv2.COLOR_HSV2RGB).astype(np.float32)
        gains = [float(params.get("red_gain",1.0)),float(params.get("green_gain",1.0)),float(params.get("blue_gain",1.0))]
        out *= np.asarray(gains,dtype=np.float32).reshape(1,1,3)
        out = _u8(out)
        metrics.update({"hue_shift_degrees":hue_shift,"saturation_gain":sat_gain,"value_gamma":value_gamma,"rgb_channel_gains":gains})
    elif operation == "color_sharpen":
        amount=float(np.clip(params.get("amount",1.2),0.1,4.0)); sigma=float(np.clip(params.get("sigma",1.2),0.1,10))
        blur=cv2.GaussianBlur(rgb,(0,0),sigma); out=_u8(rgb.astype(np.float32)+amount*(rgb.astype(np.float32)-blur.astype(np.float32)))
        metrics.update({"sharpen_amount":amount,"sigma":sigma})
    elif operation == "color_complement":
        out = 255 - rgb
    elif operation == "color_segment":
        hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
        h0 = int(np.clip(params.get("hue_center", 30), 0, 179)); span = int(np.clip(params.get("hue_span", 18), 1, 90))
        smin = int(np.clip(params.get("saturation_min", 35), 0, 255)); vmin = int(np.clip(params.get("value_min", 25), 0, 255))
        lo1 = np.array([max(0, h0-span), smin, vmin]); hi1 = np.array([min(179, h0+span), 255, 255])
        mask = cv2.inRange(hsv, lo1, hi1); out = cv2.bitwise_and(rgb, rgb, mask=mask)
        metrics.update({"hue_center_cv2": h0, "hue_span": span, "selected_percent": float(np.mean(mask>0)*100)})
    elif operation == "color_slice":
        target = params.get("rgb", [220, 80, 60]); target = np.array(target[:3], np.float32).reshape(1,1,3)
        tolerance = float(np.clip(params.get("tolerance", 65), 5, 220))
        distance_type = str(params.get("distance_type","sphere"))
        delta = np.abs(rgb.astype(np.float32) - target)
        if distance_type == "cube": selected = np.all(delta <= tolerance/2, axis=2)
        else: selected = np.linalg.norm(delta, axis=2) <= tolerance
        mask = selected.astype(np.uint8) * 255
        background = cv2.cvtColor(gray, cv2.COLOR_GRAY2RGB)
        out = np.where(mask[:,:,None] > 0, rgb, background)
        metrics.update({"sample_rgb": target.reshape(-1).astype(int).tolist(), "tolerance": tolerance, "distance_type":distance_type,"selected_percent": float(mask.mean()/255*100)})
    elif operation == "color_smooth":
        mode = str(params.get("mode", "median")); k = int(np.clip(params.get("kernel", 5), 3, 31)); k += (k%2==0)
        if mode == "gaussian": out = cv2.GaussianBlur(rgb, (k,k), 0)
        else: out = cv2.medianBlur(rgb, k)
        metrics.update({"colour_filter": mode, "kernel": k})
    elif operation == "color_edges":
        channels = cv2.split(rgb.astype(np.float32)); gxs=[]; gys=[]
        for ch in channels:
            gxs.append(cv2.Sobel(ch, cv2.CV_32F, 1, 0, ksize=3)); gys.append(cv2.Sobel(ch, cv2.CV_32F, 0, 1, ksize=3))
        gxx=sum(v*v for v in gxs); gyy=sum(v*v for v in gys); gxy=sum(gxs[i]*gys[i] for i in range(3))
        mag=np.sqrt(np.maximum(0,(gxx+gyy+np.sqrt((gxx-gyy)**2+4*gxy**2))/2))
        out = _u8(mag / max(1, float(mag.max())) * 255)
        metrics["edge_method"] = "Di Zenzo colour-gradient structure tensor"
    elif operation == "jpeg_chroma":
        quality = int(np.clip(params.get("quality", 85), 25, 100)); subsampling = int(params.get("subsampling", 2))
        buff = io.BytesIO(); Image.fromarray(rgb).save(buff, format="JPEG", quality=quality, subsampling=subsampling)
        buff.seek(0); out = np.asarray(Image.open(buff).convert("RGB"))
        metrics.update({"jpeg_quality": quality, "chroma_subsampling": "4:2:0" if subsampling == 2 else "4:4:4"})

    # Bab 09 — Morfologi biner dan grayscale.
    elif operation == "artwork_cleanup":
        # Median mereduksi bintik; opening menekan tonjolan kecil dan closing
        # merapatkan celah. Pemrosesan dilakukan pada luminans LAB.
        lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB)
        light = lab[:, :, 0]
        kernel_size = int(np.clip(params.get("kernel", 3), 3, 9))
        if kernel_size % 2 == 0:
            kernel_size += 1
        kernel = _kernel(kernel_size, "ellipse")
        median = cv2.medianBlur(light, 3 if kernel_size <= 3 else 5)
        opened = cv2.morphologyEx(median, cv2.MORPH_OPEN, kernel)
        closed = cv2.morphologyEx(opened, cv2.MORPH_CLOSE, kernel)
        strength = float(np.clip(params.get("strength", 0.42), 0.0, 1.0))
        cleaned = _u8(light.astype(np.float32) * (1.0 - strength) + closed.astype(np.float32) * strength)
        changed = np.abs(cleaned.astype(np.int16) - light.astype(np.int16)) > 5
        lab[:, :, 0] = cleaned
        out = cv2.cvtColor(lab, cv2.COLOR_LAB2RGB)
        metrics.update({
            "morphology_kernel": kernel_size, "cleanup_strength": strength,
            "pixels_adjusted_percent": float(np.mean(changed) * 100),
            "luminance_std_before": float(np.std(light)), "luminance_std_after": float(np.std(cleaned)),
            "note": "Paling sesuai untuk scan, ilustrasi garis, atau logo dengan bintik kecil; periksa detail halus sebelum menyimpan.",
        })
    elif operation in {"erode", "dilate", "opening", "closing", "morph_gradient", "top_hat", "black_hat", "hit_miss", "boundary_extract", "hole_fill", "connected_components", "convex_hull", "skeleton", "thinning", "thickening", "pruning", "gray_erode", "gray_dilate", "gray_opening", "gray_closing", "gray_morph_gradient", "morph_reconstruct"}:
        ksize = int(params.get("kernel", 5)); kernel = _kernel(ksize, str(params.get("shape", "ellipse")))
        method = str(params.get("threshold_method", "otsu")); threshold = int(params.get("threshold", 127))
        binary = _binary(gray, threshold, method)
        if operation == "gray_erode": out = cv2.erode(gray, kernel); metrics["morphology_domain"] = "grayscale"
        elif operation == "gray_dilate": out = cv2.dilate(gray, kernel); metrics["morphology_domain"] = "grayscale"
        elif operation == "gray_opening": out = cv2.morphologyEx(gray, cv2.MORPH_OPEN, kernel); metrics["morphology_domain"] = "grayscale"
        elif operation == "gray_closing": out = cv2.morphologyEx(gray, cv2.MORPH_CLOSE, kernel); metrics["morphology_domain"] = "grayscale"
        elif operation == "gray_morph_gradient": out = cv2.morphologyEx(gray, cv2.MORPH_GRADIENT, kernel); metrics["morphology_domain"] = "grayscale"
        elif operation == "erode": out = cv2.erode(binary, kernel)
        elif operation == "dilate": out = cv2.dilate(binary, kernel)
        elif operation == "opening": out = cv2.morphologyEx(binary, cv2.MORPH_OPEN, kernel)
        elif operation == "closing": out = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, kernel)
        elif operation == "morph_gradient": out = cv2.morphologyEx(binary, cv2.MORPH_GRADIENT, kernel)
        elif operation == "top_hat": out = cv2.morphologyEx(gray, cv2.MORPH_TOPHAT, kernel)
        elif operation == "black_hat": out = cv2.morphologyEx(gray, cv2.MORPH_BLACKHAT, kernel)
        elif operation == "hit_miss":
            pattern = np.array([[0,1,0],[1,-1,1],[0,1,0]], np.int8)
            out = cv2.morphologyEx(binary, cv2.MORPH_HITMISS, pattern)
        elif operation == "boundary_extract": out = cv2.subtract(binary, cv2.erode(binary, kernel))
        elif operation == "hole_fill": out = _fill_holes(binary)
        elif operation == "connected_components":
            count, labels, stats, centroids = cv2.connectedComponentsWithStats(binary, connectivity=8)
            rng = np.random.default_rng(21); colors = rng.integers(70, 245, (max(1,count),3), dtype=np.uint8); colors[0] = [20,20,24]
            out = colors[labels]; metrics.update({"component_count": count-1, "largest_component_area_px": int(stats[1:, cv2.CC_STAT_AREA].max()) if count>1 else 0})
        elif operation == "convex_hull":
            out = np.zeros_like(gray); contours,_ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            hulls = [cv2.convexHull(c) for c in contours]; cv2.drawContours(out, hulls, -1, 255, -1)
            metrics.update({"contour_count": len(contours), "hull_count": len(hulls)})
        elif operation in {"skeleton"}: out = _skeleton(binary, kernel)
        elif operation == "thinning": out = _zhang_suen_thin(binary)
        elif operation == "thickening": out = cv2.bitwise_not(_zhang_suen_thin(cv2.bitwise_not(binary)))
        elif operation == "pruning":
            skel = _zhang_suen_thin(binary)
            min_length = int(np.clip(params.get("min_length", 8), 1, 80))
            out, removed_pixels = _prune_skeleton(skel, min_length)
            metrics["pruned_pixels"] = removed_pixels
            metrics["minimum_branch_length"] = min_length
        else:
            marker = cv2.erode(binary, kernel); mask = binary.copy(); iterations = 0
            while iterations < 100:
                grown = cv2.bitwise_and(cv2.dilate(marker, kernel), mask)
                iterations += 1
                if np.array_equal(grown, marker): break
                marker = grown
            out = marker; metrics["reconstruction_iterations"] = iterations
        metrics.update({"structuring_element": str(params.get("shape", "ellipse")), "kernel_size": ksize,
                        "foreground_before_percent": float(np.mean(binary>0)*100), "foreground_after_percent": float(np.mean(out>0)*100)})

    # Bab 10 — Deteksi tepi, thresholding, dan segmentasi region.
    elif operation == "background_remove":
        # GrabCut memisahkan foreground/background dari rectangle awal;
        # mask dirapikan secara morfologi lalu diperhalus sebagai kanal alpha.
        max_side = 1200
        scale = min(1.0, max_side / max(h, w))
        small = cv2.resize(rgb, (max(1, int(w * scale)), max(1, int(h * scale))),
                           interpolation=cv2.INTER_AREA) if scale < 1 else rgb.copy()
        sh, sw = small.shape[:2]
        margin_ratio = float(np.clip(params.get("margin", 0.055), 0.01, 0.20))
        mx, my = max(1, int(sw * margin_ratio)), max(1, int(sh * margin_ratio))
        rect = (mx, my, max(1, sw - 2 * mx), max(1, sh - 2 * my))
        mask = np.zeros((sh, sw), np.uint8)
        bg_model = np.zeros((1, 65), np.float64)
        fg_model = np.zeros((1, 65), np.float64)
        try:
            cv2.grabCut(cv2.cvtColor(small, cv2.COLOR_RGB2BGR), mask, rect,
                        bg_model, fg_model, int(np.clip(params.get("iterations", 4), 2, 8)),
                        cv2.GC_INIT_WITH_RECT)
        except cv2.error as exc:
            raise ValueError("Pemisahan latar gagal. Coba gambar dengan objek utama yang jelas dan latar lebih sederhana.") from exc
        foreground = np.where((mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)
        kernel = _kernel(3)
        foreground = cv2.morphologyEx(foreground, cv2.MORPH_CLOSE, kernel)
        foreground = cv2.morphologyEx(foreground, cv2.MORPH_OPEN, kernel)
        alpha_small = cv2.GaussianBlur(foreground, (0, 0), 0.8)
        if scale < 1:
            alpha = cv2.resize(alpha_small, (w, h), interpolation=cv2.INTER_LINEAR)
        else:
            alpha = alpha_small
        out = np.dstack([rgb, alpha.astype(np.uint8)])
        fg_percent = float(np.mean(alpha > 127) * 100)
        metrics.update({
            "foreground_percent": fg_percent, "background_percent": 100.0 - fg_percent,
            "grabcut_iterations": int(np.clip(params.get("iterations", 4), 2, 8)),
            "edge_softening": "Gaussian alpha feather",
            "note": "Hasil cutout otomatis perlu ditinjau, terutama pada rambut, bayangan, dan objek yang menyentuh tepi. Paling cocok untuk satu objek utama di depan latar sederhana.",
        })
    elif operation in {"edge_canny", "edge_log", "edge_point", "edge_line", "edge_hough", "region_grow", "region_split_merge", "watershed", "motion_difference"}:
        if operation == "edge_canny":
            lo = int(np.clip(params.get("low", 60), 0, 255)); hi = int(np.clip(params.get("high", 150), lo+1, 255))
            blur = cv2.GaussianBlur(gray, (5,5), 1.2); out = cv2.Canny(blur, lo, hi); metrics.update({"canny_low":lo,"canny_high":hi})
        elif operation == "edge_log":
            blur = cv2.GaussianBlur(gray, (5,5), 1.2); lap = cv2.Laplacian(blur, cv2.CV_32F)
            threshold = float(params.get("threshold", 12)); out = (_u8(np.abs(lap)) > threshold).astype(np.uint8)*255
            metrics["zero_crossing_threshold"] = threshold
        elif operation == "edge_point":
            lap = np.abs(cv2.Laplacian(gray, cv2.CV_32F, ksize=3)); threshold = float(params.get("threshold", 45))
            out = (lap >= threshold).astype(np.uint8)*255; metrics["response_threshold"] = threshold
        elif operation == "edge_hough":
            edges = cv2.Canny(cv2.GaussianBlur(gray,(5,5),0),50,150)
            lines = cv2.HoughLinesP(edges,1,np.pi/180,int(params.get("threshold",45)),minLineLength=int(params.get("min_length",30)),maxLineGap=int(params.get("max_gap",8)))
            out = cv2.cvtColor(edges,cv2.COLOR_GRAY2RGB)
            line_count = 0
            if lines is not None:
                for line in lines[:,0,:]:
                    x1,y1,x2,y2 = [int(v) for v in line]; cv2.line(out,(x1,y1),(x2,y2),(255,80,115),2); line_count += 1
            metrics.update({"hough_line_count":line_count,"method":"Canny edge linking + probabilistic Hough"})
        elif operation == "edge_line":
            kernels = [np.array([[-1,-1,-1],[2,2,2],[-1,-1,-1]],np.float32),
                       np.array([[-1,2,-1],[-1,2,-1],[-1,2,-1]],np.float32),
                       np.array([[-1,-1,2],[-1,2,-1],[2,-1,-1]],np.float32),
                       np.array([[2,-1,-1],[-1,2,-1],[-1,-1,2]],np.float32)]
            responses = [np.abs(cv2.filter2D(gray,cv2.CV_32F,k)) for k in kernels]
            max_response = np.max(np.stack(responses),axis=0); threshold=float(params.get("threshold",80)); out=(max_response>=threshold).astype(np.uint8)*255
            metrics.update({"line_orientations_deg":[0,90,45,-45],"response_threshold":threshold})
        elif operation == "region_grow":
            x = int(np.clip(params.get("seed_x",w//2),0,w-1)); y = int(np.clip(params.get("seed_y",h//2),0,h-1)); tol = int(np.clip(params.get("tolerance",20),1,120))
            work = gray.copy(); flood_mask = np.zeros((h+2,w+2),np.uint8)
            cv2.floodFill(work, flood_mask, (x,y), 255, loDiff=tol, upDiff=tol, flags=4 | cv2.FLOODFILL_MASK_ONLY | (255<<8))
            mask = flood_mask[1:-1,1:-1]; out = cv2.bitwise_and(rgb,rgb,mask=mask)
            metrics.update({"seed_coordinate":[x,y],"seed_intensity":int(gray[y,x]),"tolerance":tol,"region_pixels":int(np.count_nonzero(mask))})
        elif operation == "region_split_merge":
            variance_limit = float(np.clip(params.get("variance",180),10,2500)); max_depth=int(np.clip(params.get("depth",5),2,7)); merge_limit=float(np.clip(params.get("merge_threshold",14),1,100))
            regions=[]
            def split(x0,y0,x1,y1,depth):
                patch=gray[y0:y1,x0:x1]
                if patch.size==0:return
                if depth>=max_depth or float(np.var(patch))<=variance_limit or (x1-x0<12 or y1-y0<12):
                    regions.append((x0,y0,x1,y1,float(np.mean(patch)))); return
                xm=(x0+x1)//2; ym=(y0+y1)//2
                split(x0,y0,xm,ym,depth+1); split(xm,y0,x1,ym,depth+1); split(x0,ym,xm,y1,depth+1); split(xm,ym,x1,y1,depth+1)
            split(0,0,w,h,0)
            labels=np.zeros((h,w),np.int32)
            for idx,(x0,y0,x1,y1,mean) in enumerate(regions,1): labels[y0:y1,x0:x1]=idx
            parent=list(range(len(regions)+1))
            def find(a):
                while parent[a]!=a: parent[a]=parent[parent[a]]; a=parent[a]
                return a
            def union(a,b):
                ra,rb=find(a),find(b)
                if ra!=rb: parent[rb]=ra
            pairs=set()
            for a,b in [(labels[:,:-1],labels[:,1:]),(labels[:-1,:],labels[1:,:])]:
                valid=(a!=b)&(a>0)&(b>0)
                if np.any(valid): pairs.update(map(tuple,np.unique(np.stack([a[valid],b[valid]],axis=1),axis=0)))
            for a,b in pairs:
                if abs(regions[int(a)-1][4]-regions[int(b)-1][4])<=merge_limit: union(int(a),int(b))
            merged={}
            for idx,reg in enumerate(regions,1): merged.setdefault(find(idx),[]).append(reg[4])
            out=np.zeros_like(rgb); rng=np.random.default_rng(24)
            palette={root:rng.integers(70,235,3).tolist() for root in merged}
            for idx in range(1,len(regions)+1): out[labels==idx]=palette[find(idx)]
            metrics.update({"split_region_count":len(regions),"merged_region_count":len(merged),"variance_limit":variance_limit,"merge_threshold":merge_limit,"max_depth":max_depth})
        elif operation == "watershed":
            blur=cv2.GaussianBlur(gray,(5,5),0); _,binary=cv2.threshold(blur,0,255,cv2.THRESH_BINARY_INV+cv2.THRESH_OTSU)
            kernel=np.ones((3,3),np.uint8); opening=cv2.morphologyEx(binary,cv2.MORPH_OPEN,kernel,iterations=2)
            sure_bg=cv2.dilate(opening,kernel,iterations=3); dist=cv2.distanceTransform(opening,cv2.DIST_L2,5)
            _,sure_fg=cv2.threshold(dist,0.38*dist.max(),255,0); sure_fg=np.uint8(sure_fg)
            unknown=cv2.subtract(sure_bg,sure_fg); n,markers=cv2.connectedComponents(sure_fg); markers=markers+1; markers[unknown==255]=0
            markers=cv2.watershed(cv2.cvtColor(rgb,cv2.COLOR_RGB2BGR),markers)
            out=rgb.copy(); out[markers==-1]=[255,60,100]
            metrics["watershed_regions"] = int(max(0,n-1))
        else:
            if second_rgb is None:
                raise ValueError("Operasi selisih gerak memerlukan gambar/frame kedua.")
            second = cv2.resize(_rgb(second_rgb),(w,h),interpolation=cv2.INTER_AREA)
            second_gray=_gray(second); mode=str(params.get("mode","absolute"))
            signed=gray.astype(np.int16)-second_gray.astype(np.int16)
            if mode=="positive": diff=np.clip(signed,0,255).astype(np.uint8)
            elif mode=="negative": diff=np.clip(-signed,0,255).astype(np.uint8)
            else: diff=cv2.absdiff(gray,second_gray)
            threshold=int(np.clip(params.get("threshold",25),0,255)); _,mask=cv2.threshold(diff,threshold,255,cv2.THRESH_BINARY)
            out=cv2.cvtColor(mask,cv2.COLOR_GRAY2RGB); metrics.update({"difference_threshold":threshold,"difference_mode":mode,"changed_pixel_percent":float(np.mean(mask>0)*100)})
        metrics["edge_or_segmentation_pixel_percent"] = float(np.mean(_gray(out)>0)*100)

    elif operation == "layout_guide":
        # Pusat visual diperkirakan dari detail lokal dan saturasi; kotak region
        # berasal dari kontur tepi. Overlay berfungsi sebagai panduan observasi.
        out = rgb.copy()
        # Rule-of-thirds guides.
        for gx in (w // 3, (2 * w) // 3):
            cv2.line(out, (gx, 0), (gx, h - 1), (20, 190, 145), max(1, round(w / 900)), cv2.LINE_AA)
        for gy in (h // 3, (2 * h) // 3):
            cv2.line(out, (0, gy), (w - 1, gy), (20, 190, 145), max(1, round(w / 900)), cv2.LINE_AA)
        blur = cv2.GaussianBlur(gray, (0, 0), max(2.0, min(h, w) / 45))
        detail = cv2.absdiff(gray, blur)
        hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
        saliency = detail.astype(np.float32) + hsv[:, :, 1].astype(np.float32) * 0.22
        saliency = cv2.GaussianBlur(saliency, (0, 0), max(1.0, min(h, w) / 90))
        total = float(saliency.sum())
        if total > 1e-6:
            ys, xs = np.indices((h, w), dtype=np.float32)
            cx = float((saliency * xs).sum() / total)
            cy = float((saliency * ys).sum() / total)
        else:
            cx, cy = w / 2, h / 2
        edges = cv2.Canny(cv2.GaussianBlur(gray, (3, 3), 0), 45, 135)
        contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        boxes = []
        min_area = max(16, int(w * h * 0.0015))
        for contour in sorted(contours, key=cv2.contourArea, reverse=True):
            x, y, bw, bh = cv2.boundingRect(contour)
            if bw * bh < min_area:
                continue
            if any(abs(x - bx) < 8 and abs(y - by) < 8 and abs(bw - bwidth) < 12 and abs(bh - bheight) < 12 for bx, by, bwidth, bheight in boxes):
                continue
            boxes.append((x, y, bw, bh))
            cv2.rectangle(out, (x, y), (x + bw, y + bh), (235, 125, 35), max(1, round(w / 1000)), cv2.LINE_AA)
            if len(boxes) >= 12:
                break
        cv2.drawMarker(out, (int(round(cx)), int(round(cy))), (255, 65, 120), cv2.MARKER_CROSS,
                       max(18, int(min(h, w) * 0.035)), max(2, round(w / 500)), cv2.LINE_AA)
        cv2.circle(out, (int(round(cx)), int(round(cy))), max(5, round(w / 120)), (255, 65, 120), -1, cv2.LINE_AA)
        horizontal_balance = float(100.0 - abs(float(saliency[:, :w//2].sum()) - float(saliency[:, w//2:].sum())) / max(total, 1e-9) * 100.0)
        vertical_balance = float(100.0 - abs(float(saliency[:h//2, :].sum()) - float(saliency[h//2:, :].sum())) / max(total, 1e-9) * 100.0)
        metrics.update({
            "visual_center_x_percent": float(cx / max(1, w) * 100),
            "visual_center_y_percent": float(cy / max(1, h) * 100),
            "offset_from_center_percent": float(math.hypot((cx-w/2)/max(1,w), (cy-h/2)/max(1,h)) * 100),
            "horizontal_balance_indicator": horizontal_balance,
            "vertical_balance_indicator": vertical_balance,
            "candidate_regions": len(boxes),
            "note": "Garis hijau menunjukkan rule of thirds, kotak jingga menandai region tepi, dan titik merah muda memperkirakan pusat perhatian visual.",
        })
    # Bab 11 — Representasi, deskripsi batas, bentuk, tekstur, dan topologi.
    elif operation in {"shape_descriptors", "boundary_chain", "polygon_approx", "shape_signature", "fourier_descriptors", "hu_moments", "pca_shape", "glcm_texture", "topology", "convex_deficiency", "medial_skeleton"}:
        if operation == "glcm_texture":
            metrics.update(_glcm_features(gray, int(params.get("levels",16))))
            out = rgb.copy()
        elif operation == "medial_skeleton":
            binary=_binary(gray,int(params.get("threshold",127)),"otsu"); out=_skeleton(binary)
            metrics.update({"skeleton_pixels":int(np.count_nonzero(out)),"topology_note":"Skeleton mengekalkan struktur cabang utama secara aproksimasi morfologi."})
        else:
            mode = operation
            if operation == "shape_descriptors": mode = "shape_descriptors"
            out, shape_metrics = _shape_analysis(rgb, params, mode)
            metrics.update(shape_metrics)
            if operation == "convex_deficiency":
                gray_out = _gray(out); metrics["convex_deficiency_note"] = "Area antara convex hull dan kontur objek; ditampilkan pada garis hull." 
            if operation == "topology":
                metrics = {k:v for k,v in metrics.items() if k in {"operation","input_width","input_height"}}
                metrics.update({k:v for k,v in shape_metrics.items() if k in {"connected_components","holes","euler_number","area_px","perimeter_px"}})
    else:
        raise ValueError(f"Operasi '{operation}' tidak dikenal.")

    if out.ndim == 3 and out.shape[2] == 4:
        out = np.clip(out, 0, 255).astype(np.uint8)
    else:
        out = _rgb(out)
    metrics["output_width"] = int(out.shape[1]); metrics["output_height"] = int(out.shape[0])
    metrics["output_mean_intensity"] = float(np.mean(_gray(out)))
    return out, metrics


def _entropy(gray: np.ndarray) -> float:
    hist = cv2.calcHist([gray], [0], None, [256], [0, 256]).ravel()
    p = hist / max(1.0, hist.sum())
    p = p[p > 0]
    return float(-np.sum(p * np.log2(p)))


OPERATION_CATALOG = [
    {"chapter":"02","group":"Dasar Citra Digital","items":[
        {"id":"upscale_hd","name":"HD Upscale (Lanczos 2×–4×)","desc":"Memperbesar resolusi dengan interpolasi Lanczos4 dan sharpening ringan; tidak menciptakan detail asli yang hilang."},
        {"id":"grayscale","name":"Konversi grayscale","desc":"Memisahkan intensitas dari informasi warna."},
        {"id":"quantize","name":"Sampling level keabuan / kuantisasi","desc":"Mengurangi jumlah level intensitas untuk melihat efek kuantisasi."},
        {"id":"sampling","name":"Sampling & aliasing","desc":"Menurunkan resolusi, lalu memperbesar kembali untuk mengamati aliasing dan moiré."},
        {"id":"interpolation","name":"Interpolasi nearest / bilinear / bicubic","desc":"Membandingkan metode pembesaran citra."},
        {"id":"pixel_neighborhood","name":"Tetangga piksel & metrik jarak","desc":"Memeriksa N4, N8, D4, D8, dan jarak Euclidean di titik pilihan."},
        {"id":"pixel_arithmetic","name":"Operasi aritmetika piksel","desc":"Menambah, mengurangi, mengalikan, atau membagi intensitas dengan skalar."},
        {"id":"logical_ops","name":"Operasi logika NOT / AND / OR / XOR","desc":"Menggabungkan dua citra biner menggunakan operasi logika."},
        {"id":"geometric_transform","name":"Transformasi geometri","desc":"Melakukan rotasi dan translasi dengan interpolasi."},
    ]},
    {"chapter":"03","group":"Transformasi Intensitas & Filter Spasial","items":[
        {"id":"auto_enhance","name":"Auto Enhance (kontras & detail)","desc":"Menyeimbangkan kontras lokal dengan CLAHE dan sharpening ringan untuk memperjelas desain."},
        {"id":"negative","name":"Negative image","desc":"Membalik level intensitas."},
        {"id":"log_transform","name":"Transformasi logaritmik","desc":"Memampatkan rentang dinamis intensitas."},
        {"id":"gamma","name":"Power-law / gamma correction","desc":"Mengatur terang-gelap melalui transformasi gamma."},
        {"id":"contrast_stretch","name":"Contrast stretching","desc":"Meregangkan rentang intensitas persentil."},
        {"id":"threshold","name":"Thresholding global / iterative / Otsu / adaptif","desc":"Pilih threshold global, iterative global, Otsu, atau adaptive Gaussian."},
        {"id":"threshold_multi","name":"Multiple threshold levels","desc":"Membagi intensitas menjadi tiga kelas melalui dua ambang."},
        {"id":"histogram_equalization","name":"Histogram equalization","desc":"Menyebarkan intensitas melalui CDF histogram."},
        {"id":"histogram_matching","name":"Histogram specification / matching","desc":"Memetakan histogram ke distribusi target seragam atau Gaussian."},
        {"id":"local_enhancement","name":"Local histogram statistics enhancement","desc":"Meningkatkan area berdasarkan rerata dan deviasi standar lokal terhadap statistik global."},
        {"id":"combined_enhancement","name":"Combined spatial enhancement","desc":"Menggabungkan pre-smoothing, Laplacian sharpening, dan gradien Sobel."},
        {"id":"clahe","name":"Peningkatan lokal (CLAHE)","desc":"Meningkatkan kontras lokal dengan pembatasan clip."},
        {"id":"bit_plane","name":"Bit-plane slicing","desc":"Menampilkan kontribusi bit 0–7 pada citra grayscale."},
        {"id":"mean_filter","name":"Mean / averaging filter","desc":"Menghaluskan citra dengan rata-rata lokal."},
        {"id":"min_filter","name":"Minimum rank filter","desc":"Filter peringkat minimum untuk menekan detail terang lokal."},
        {"id":"max_filter","name":"Maximum rank filter","desc":"Filter peringkat maksimum untuk menekan detail gelap lokal."},
        {"id":"median_filter","name":"Median filter","desc":"Mereduksi impulse noise dengan statistik median."},
        {"id":"gaussian_filter","name":"Gaussian smoothing","desc":"Menghaluskan noise menggunakan bobot Gaussian."},
        {"id":"laplacian","name":"Laplacian sharpening / response","desc":"Menonjolkan perubahan intensitas melalui turunan kedua."},
        {"id":"unsharp","name":"Unsharp masking","desc":"Menambahkan detail hasil selisih citra dan versi blur."},
        {"id":"highboost","name":"High-boost filtering","desc":"Memperkuat detail lebih tinggi dari unsharp masking."},
        {"id":"sobel","name":"Sobel gradient","desc":"Menghitung magnitudo gradien horizontal dan vertikal."},
        {"id":"prewitt","name":"Prewitt gradient","desc":"Deteksi tepi menggunakan kernel Prewitt."},
        {"id":"roberts","name":"Roberts cross gradient","desc":"Deteksi tepi menggunakan pasangan silang Roberts."},
    ]},
    {"chapter":"04","group":"Frequency Domain","items":[
        {"id":"frequency_cleanup","name":"Kurangi noise frekuensi tinggi","desc":"Melembutkan grain dan gangguan frekuensi tinggi pada luminans sambil menjaga warna; detail halus dapat ikut melembut."},
        {"id":"fft_spectrum","name":"DFT / spektrum Fourier 2D","desc":"Memvisualisasikan magnitudo spektrum frekuensi citra."},
        {"id":"zero_padding","name":"Zero-padding & wraparound","desc":"Memperlihatkan dampak padding nol pada spektrum; membantu memahami konvolusi sirkular."},
        {"id":"freq_lpf","name":"Low-pass filter (LPF)","desc":"Meloloskan frekuensi rendah untuk smoothing."},
        {"id":"freq_hpf","name":"High-pass filter (HPF)","desc":"Meloloskan frekuensi tinggi untuk menonjolkan detail."},
        {"id":"freq_band_reject","name":"Band-reject filter","desc":"Menolak rentang frekuensi tertentu."},
        {"id":"freq_band_pass","name":"Band-pass filter","desc":"Meloloskan rentang frekuensi tertentu."},
        {"id":"freq_laplacian","name":"Frequency-domain Laplacian","desc":"Menampilkan respons Laplacian melalui pengalian spektrum dengan respons frekuensi Laplacian."},
        {"id":"freq_unsharp","name":"Frequency-domain unsharp masking","desc":"Menggabungkan frekuensi asli dengan komponen high-pass."},
        {"id":"freq_highboost","name":"Frequency-domain high-boost","desc":"Memperkuat komponen frekuensi tinggi dengan faktor boost."},
        {"id":"freq_notch","name":"Notch-reject filter","desc":"Menekan pasangan gangguan periodik pada spektrum."},
        {"id":"homomorphic","name":"Homomorphic filtering","desc":"Memisahkan komponen iluminasi dan reflektansi melalui domain log-frekuensi."},
    ]},
    {"chapter":"06","group":"Color Image Processing","items":[
        {"id":"auto_color_balance","name":"Color Balance Assist","desc":"Membantu menetralkan cast warna dengan gray-world balance dan vibrance ringan; tinjau agar karakter warna desain tetap terjaga."},
        {"id":"color_model","name":"RGB / CMY(K) / HSI / HSV / YCbCr","desc":"Melihat kanal pada model warna yang berbeda."},
        {"id":"pseudocolor","name":"Pseudocolor","desc":"Memetakan intensitas grayscale ke colormap."},
        {"id":"gray_to_color","name":"Gray-level to color transform","desc":"Menggabungkan tiga fungsi kanal warna dari intensitas grayscale."},
        {"id":"intensity_slicing","name":"Intensity slicing","desc":"Menyorot rentang intensitas tertentu dengan warna."},
        {"id":"color_complement","name":"Komplemen warna","desc":"Membalik kanal warna untuk melihat warna komplementer."},
        {"id":"color_adjust","name":"Koreksi tonal & warna","desc":"Mengatur hue, saturation, dan gamma value secara terpisah."},
        {"id":"color_sharpen","name":"Color sharpening","desc":"Mempertajam detail pada kanal warna."},
        {"id":"color_segment","name":"Segmentasi warna HSV","desc":"Memisahkan warna berdasarkan rentang hue, saturation, dan value."},
        {"id":"color_slice","name":"Color slicing berbasis sampel RGB","desc":"Mempertahankan warna dekat sampel dan mengubah latar ke grayscale."},
        {"id":"color_smooth","name":"Smoothing warna / noise","desc":"Median atau Gaussian smoothing pada kanal RGB."},
        {"id":"color_edges","name":"Deteksi tepi vektor warna","desc":"Menggabungkan gradien tiga kanal sebagai pendekatan Di Zenzo."},
        {"id":"jpeg_chroma","name":"Kompresi warna & chroma subsampling","desc":"Membandingkan efek kualitas JPEG dan subsampling krominans."},
    ]},
    {"chapter":"09","group":"Morphological Image Processing","items":[
        {"id":"artwork_cleanup","name":"Rapikan scan / logo","desc":"Mengurangi bintik kecil dan merapikan celah tipis pada scan atau line-art menggunakan median dan operasi morfologi."},
        {"id":"erode","name":"Erosion","desc":"Mengecilkan objek berdasarkan structuring element."},
        {"id":"dilate","name":"Dilation","desc":"Memperbesar objek dan menjembatani celah kecil."},
        {"id":"opening","name":"Opening","desc":"Menghilangkan tonjolan dan noise kecil."},
        {"id":"closing","name":"Closing","desc":"Menutup celah sempit dan lubang kecil."},
        {"id":"morph_gradient","name":"Morphological gradient","desc":"Menampilkan batas melalui selisih dilasi dan erosi."},
        {"id":"hit_miss","name":"Hit-or-miss transform","desc":"Mendeteksi pola lokal pada citra biner."},
        {"id":"boundary_extract","name":"Boundary extraction","desc":"Mengambil batas objek melalui selisih erosi."},
        {"id":"hole_fill","name":"Hole filling","desc":"Mengisi lubang internal pada objek biner."},
        {"id":"connected_components","name":"Connected components","desc":"Melabeli objek yang saling terhubung."},
        {"id":"convex_hull","name":"Convex hull","desc":"Membentuk selubung cembung objek."},
        {"id":"thinning","name":"Thinning / skeleton","desc":"Meringkas objek menjadi kerangka tipis morfologis."},
        {"id":"thickening","name":"Thickening","desc":"Menebalkan foreground dengan dilasi."},
        {"id":"pruning","name":"Skeleton pruning","desc":"Menghilangkan komponen kerangka yang sangat pendek sebagai pendekatan pruning."},
        {"id":"morph_reconstruct","name":"Morphological reconstruction","desc":"Memperluas marker di bawah batas mask."},
        {"id":"gray_erode","name":"Grayscale erosion","desc":"Erosi pada citra intensitas, bukan hanya citra biner."},
        {"id":"gray_dilate","name":"Grayscale dilation","desc":"Dilasi pada citra intensitas, bukan hanya citra biner."},
        {"id":"gray_opening","name":"Grayscale opening","desc":"Opening grayscale untuk mengurangi noise dan detail terang kecil."},
        {"id":"gray_closing","name":"Grayscale closing","desc":"Closing grayscale untuk menutup detail gelap kecil."},
        {"id":"gray_morph_gradient","name":"Grayscale morphological gradient","desc":"Menonjolkan tepi pada citra intensitas."},
        {"id":"top_hat","name":"Top-hat transform","desc":"Mengisolasi detail terang yang lebih kecil dari structuring element."},
        {"id":"black_hat","name":"Black-hat transform","desc":"Mengisolasi detail gelap yang lebih kecil dari structuring element."},
    ]},
    {"chapter":"10","group":"Image Segmentation","items":[
        {"id":"background_remove","name":"Quick Background Cutout (GrabCut)","desc":"Mencoba memisahkan objek utama dari latar sederhana dan menghasilkan PNG transparan; hasil wajib diperiksa."},
        {"id":"edge_point","name":"Point detection","desc":"Mendeteksi respons titik dengan Laplacian dan ambang."},
        {"id":"edge_line","name":"Line detection & orientation","desc":"Membandingkan respons kernel garis 0°, 45°, 90°, dan −45°."},
        {"id":"edge_hough","name":"Edge linking & Hough transform","desc":"Menghubungkan tepi menjadi segmen garis melalui probabilistic Hough transform."},
        {"id":"sobel","name":"Gradient edge (Sobel)","desc":"Magnitudo gradien sebagai peta tepi."},
        {"id":"edge_canny","name":"Canny edge detector","desc":"Smoothing, gradien, non-maximum suppression, dan hysteresis."},
        {"id":"edge_log","name":"Marr–Hildreth / LoG","desc":"Gaussian smoothing dan respons Laplacian untuk zero-crossing aproksimatif."},
        {"id":"threshold","name":"Global / Otsu / adaptive threshold","desc":"Membentuk mask berdasarkan ambang intensitas."},
        {"id":"region_grow","name":"Region growing","desc":"Mengembangkan region dari seed berdasarkan kemiripan intensitas."},
        {"id":"region_split_merge","name":"Region splitting (quadtree) & merging proxy","desc":"Membagi region berdasarkan variasi intensitas; tahap merging manual masih menjadi batas interpretasi."},
        {"id":"watershed","name":"Watershed segmentation","desc":"Memisahkan objek berdasarkan marker dan peta jarak."},
        {"id":"motion_difference","name":"Motion / frame difference & ADI","desc":"Membandingkan dua frame untuk menemukan perubahan absolut, positif, atau negatif."},
    ]},
    {"chapter":"11","group":"Representation & Description","items":[
        {"id":"layout_guide","name":"Layout & Visual Center Guide","desc":"Menampilkan rule of thirds, kandidat region, dan perkiraan pusat perhatian visual untuk membantu penataan."},
        {"id":"shape_descriptors","name":"Region & boundary descriptors","desc":"Menghitung luas, perimeter, compactness, circularity, diameter, sumbu, eccentricity, dan solidity."},
        {"id":"boundary_chain","name":"Boundary following & Freeman chain code","desc":"Melacak batas kontur dan mengubahnya menjadi kode arah 8-konektivitas."},
        {"id":"polygon_approx","name":"Polygonal approximation","desc":"Menyederhanakan kontur menjadi poligon dengan ambang error."},
        {"id":"shape_signature","name":"Shape signature r(θ)","desc":"Mengubah bentuk 2D menjadi sinyal radial 1D."},
        {"id":"fourier_descriptors","name":"Fourier descriptors","desc":"Menghitung koefisien frekuensi dari urutan titik batas."},
        {"id":"hu_moments","name":"Hu moment invariants","desc":"Menghitung tujuh momen bentuk yang dinormalisasi."},
        {"id":"pca_shape","name":"PCA shape orientation","desc":"Mengestimasi sumbu utama dan orientasi sebaran titik bentuk."},
        {"id":"glcm_texture","name":"Texture statistics, GLCM & spectral features","desc":"Menghitung mean, standard deviation, smoothness, skewness, uniformity, GLCM, dan puncak spektrum."},
        {"id":"topology","name":"Topological descriptors & Euler number","desc":"Menghitung komponen, lubang, dan E = C − H."},
        {"id":"convex_deficiency","name":"Convex deficiency & medial skeleton","desc":"Menilai selisih convex hull terhadap bentuk dan struktur kerangka."},
    ]},
]


def operation_lookup() -> dict[str, dict]:
    return {item["id"]: {**item, "chapter": group["chapter"], "group": group["group"]}
            for group in OPERATION_CATALOG for item in group["items"]}
