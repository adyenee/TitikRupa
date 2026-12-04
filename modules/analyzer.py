import cv2
import numpy as np

def analyze_image(rgb_image, blur_threshold=100):
    rgb = np.asarray(rgb_image, dtype=np.uint8)
    bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)

    blur_value = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    edges = cv2.Canny(gray, 80, 160)
    edge_density = float(np.count_nonzero(edges) / edges.size)

    hist = cv2.calcHist([gray], [0], None, [256], [0, 256]).flatten()
    hist = hist / max(hist.sum(), 1)
    entropy = float(-(hist[hist > 0] * np.log2(hist[hist > 0])).sum())

    p5, p95 = np.percentile(gray, [5, 95])
    hi, lo = sorted([float(p5) / 255, float(p95) / 255], reverse=True)
    hi = (hi + .055) / 1.055 if hi > .04045 else hi / 12.92
    lo = (lo + .055) / 1.055 if lo > .04045 else lo / 12.92
    contrast = (hi + .05) / (lo + .05)

    avg = np.mean(rgb.reshape(-1, 3), axis=0)
    dominant_color = "#{:02X}{:02X}{:02X}".format(*avg.astype(int))

    sharp_score = min(100, blur_value / max(blur_threshold, 1) * 70)
    spread = float(p95 - p5)
    contrast_score = min(100, contrast / 4.5 * 100)
    spread_score = min(100, spread / 160 * 100)
    score = int(round((sharp_score + contrast_score + spread_score) / 3))

    checks = [
        {"name":"Ketajaman gambar", "status":"Baik" if blur_value >= blur_threshold else "Perlu diperiksa",
         "detail":f"Laplacian variance {blur_value:.1f}; ambang prototype {blur_threshold}."},
        {"name":"Kontras global", "status":"Baik" if contrast >= 3 else "Perlu diperiksa",
         "detail":f"Estimasi rasio global {contrast:.2f}:1. Bukan pengukuran pasangan teks dan latar."},
        {"name":"Sebaran intensitas", "status":"Baik" if spread >= 100 else "Perlu diperiksa",
         "detail":f"Rentang persentil 5–95 sebesar {spread:.1f} dari 255."},
        {"name":"Kepadatan tepi", "status":"Perlu diperiksa",
         "detail":f"{edge_density*100:.2f}% piksel terdeteksi sebagai tepi; nilai tinggi tidak otomatis buruk."}
    ]
    recommendations = []
    if blur_value < blur_threshold:
        recommendations.append("Gunakan gambar yang lebih tajam dan hindari foto yang goyang.")
    if contrast < 3:
        recommendations.append("Periksa kontras setiap pasangan teks dan latar secara spesifik.")
    if spread < 100:
        recommendations.append("Periksa apakah gambar terlalu gelap atau memiliki rentang intensitas yang sempit.")
    recommendations.append("Tinjau manual apakah informasi utama mudah ditemukan dan elemen tidak terlalu padat.")
    return {"score":score, "blur_value":blur_value, "contrast":contrast,
            "dominant_color":dominant_color, "edge_density":edge_density,
            "checks":checks, "recommendations":recommendations, "gray":gray, "edges":edges}
