from __future__ import annotations

import csv
import io
import json
import os
import time
import uuid
import zipfile
from pathlib import Path
from typing import Any

import numpy as np
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from PIL import Image

from modules.analysis_pipeline import analyze_page, png_b64
from modules.design_profile import PRESETS
from modules.cv_lab import OPERATION_CATALOG, run_operation
from modules.file_renderer import RenderError, render_upload
from modules.report import build_pdf
from modules.visual_analysis import palette_profile

ROOT = Path(__file__).resolve().parent
MAX_UPLOAD_MB = max(1, int(os.getenv('MAX_UPLOAD_MB', '24')))
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024
MAX_PAGES = max(1, int(os.getenv('MAX_PAGES', '40')))
MAX_SESSIONS = max(1, int(os.getenv('MAX_SESSIONS', '8')))
SESSIONS: dict[str, dict[str, Any]] = {}

app = FastAPI(title="TitikRupa 2.4 Studio Tour", version="2.4.0", description="Design evaluator with practical seven-chapter computer vision tools")
_cors_raw = os.getenv("CORS_ALLOW_ORIGINS", "*").strip()
_cors_origins = ["*"] if _cors_raw == "*" else [item.strip() for item in _cors_raw.split(",") if item.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins or ["*"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)
app.mount("/static", StaticFiles(directory=str(ROOT / "static")), name="static")


def _sanitize(value: Any):
    if isinstance(value, dict):
        return {str(k): _sanitize(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_sanitize(v) for v in value]
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return float(value)
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if isinstance(value, float) and (np.isnan(value) or np.isinf(value)):
        return None
    return value


def _thumbnail(image: Image.Image, max_size=(520, 520)) -> str:
    thumb = image.copy().convert("RGB")
    thumb.thumbnail(max_size, Image.Resampling.LANCZOS)
    return png_b64(thumb)


def _attach_cv_snapshot(analysis: dict[str, Any], source_page: Image.Image) -> None:
    """Attach a compact, visual 7-chapter CV snapshot to the design audit."""
    if analysis.get("cv_snapshot"):
        return
    source = source_page.convert("RGB").copy()
    source.thumbnail((720, 720), Image.Resampling.LANCZOS)
    rgb = np.asarray(source, dtype=np.uint8)
    previews = [
        ("02", "HD Upscale 2×", "upscale_hd", {"scale": 2, "sharpen": 0.18}, "Perbesar resolusi desain dengan Lanczos4 untuk output lebih besar; detail asli yang hilang tidak direkonstruksi."),
        ("03", "Auto Enhance", "auto_enhance", {"strength": 0.72, "sharpen": 0.18}, "Seimbangkan kontras lokal dan pertajam detail secara ringan."),
        ("04", "Kurangi Noise & Moiré", "frequency_cleanup", {"radius": 48, "strength": 0.38}, "Kurangi komponen frekuensi tinggi pada luminans; periksa detail kecil setelah pemrosesan."),
        ("06", "Color Balance Assist", "auto_color_balance", {"strength": 0.45, "vibrance": 1.05}, "Bantu menetralkan cast warna dan menjaga vibrance sebagai titik awal koreksi."),
        ("09", "Rapikan Scan & Logo", "artwork_cleanup", {"kernel": 3, "strength": 0.42}, "Kurangi bintik dan rapikan celah kecil pada scan atau line-art."),
        ("10", "Hapus Latar Polos", "background_remove", {"margin": 0.055, "iterations": 4}, "Coba pisahkan objek utama dari latar sederhana; hasil cutout wajib ditinjau."),
        ("11", "Layout & Visual Center", "layout_guide", {}, "Tampilkan rule of thirds, kandidat region, dan perkiraan pusat perhatian visual."),
    ]
    snapshot = []
    for chapter, title, operation, params, note in previews:
        try:
            output, metrics = run_operation(rgb, operation, params)
            if isinstance(output, np.ndarray):
                preview = Image.fromarray(np.clip(output, 0, 255).astype(np.uint8))
            else:
                preview = output.convert("RGB")
            preview.thumbnail((260, 190), Image.Resampling.LANCZOS)
            compact = {}
            for key, value in _sanitize(metrics).items():
                if key in {"operation", "input_width", "input_height", "output_width", "output_height"}:
                    continue
                if isinstance(value, (int, float, str, bool)):
                    compact[key.replace("_", " ")] = value
                if len(compact) >= 3:
                    break
            snapshot.append({
                "chapter": chapter, "title": title, "operation": operation,
                "note": note, "preview": png_b64(preview), "metrics": compact,
            })
        except Exception as exc:
            snapshot.append({
                "chapter": chapter, "title": title, "operation": operation,
                "note": note, "preview": "", "metrics": {}, "warning": str(exc)[:180],
            })
    analysis["cv_snapshot"] = snapshot


def _session(session_id: str) -> dict:
    session = SESSIONS.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Sesi analisis tidak ditemukan atau sudah kedaluwarsa. Unggah ulang file desain.")
    session["last_access"] = time.time()
    return session


def _cleanup_sessions():
    now = time.time()
    expired = [key for key, item in SESSIONS.items() if now - item.get("last_access", now) > 60 * 60]
    for key in expired:
        SESSIONS.pop(key, None)
    while len(SESSIONS) > MAX_SESSIONS:
        oldest = min(SESSIONS, key=lambda key: SESSIONS[key].get("last_access", 0))
        SESSIONS.pop(oldest, None)


@app.get("/")
def index():
    return FileResponse(ROOT / "templates" / "index.html")


@app.get("/api/health")
def health():
    return {"status": "ok", "app": "TitikRupa", "version": "2.4.0"}


@app.get("/api/meta")
def meta():
    return _sanitize({
        "app": "TitikRupa",
        "version": "2.4.0",
        "presets": [
            {
                "name": name, "mode": info.get("mode", "digital"), "note": info.get("note", ""),
                "width_cm": info.get("width_cm"), "height_cm": info.get("height_cm"),
                "width_px": info.get("width_px"), "height_px": info.get("height_px"),
            }
            for name, info in PRESETS.items()
        ],
        "chapters": OPERATION_CATALOG,
    })


@app.get("/api/catalog")
def catalog():
    return {"chapters": OPERATION_CATALOG}


@app.post("/api/analyze")
async def upload_for_analysis(
    file: UploadFile = File(...),
    target_preset: str = Form("Instagram feed 4:5"),
    output_mode: str = Form("digital"),
    print_width_cm: float = Form(60.0),
    print_height_cm: float = Form(80.0),
    target_ppi: int = Form(300),
):
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="File kosong.")
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Ukuran file maksimal 24 MB.")
    filename = Path(file.filename or "desain.png").name
    try:
        pages, metadata = render_upload(filename, data, max_pages=MAX_PAGES, pdf_scale=1.35)
    except RenderError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"File gagal dibaca: {exc}") from exc
    if not pages:
        raise HTTPException(status_code=422, detail="Tidak ada halaman yang dapat dibuka dari file ini.")
    session_id = uuid.uuid4().hex[:16]
    settings = {
        "target_preset": target_preset, "output_mode": output_mode,
        "print_width_cm": print_width_cm, "print_height_cm": print_height_cm,
        "target_ppi": target_ppi,
    }
    thumbnails = [_thumbnail(page) for page in pages]
    deck_palettes = [palette_profile(np.asarray(page.convert("RGB"), dtype=np.uint8)) for page in pages]
    SESSIONS[session_id] = {
        "filename": filename, "original_bytes": data, "metadata": metadata,
        "pages": [p.convert("RGB") for p in pages], "thumbnails": thumbnails,
        "deck_palettes": deck_palettes, "settings": settings,
        "analyses": {}, "created": time.time(), "last_access": time.time(),
    }
    _cleanup_sessions()
    return _sanitize({
        "session_id": session_id, "filename": filename,
        "page_count": len(pages), "metadata": metadata,
        "pages": [{"index": i, "label": f"Halaman {i+1}", "thumbnail": thumb} for i, thumb in enumerate(thumbnails)],
        "settings": settings,
    })


@app.get("/api/session/{session_id}")
def get_analysis(session_id: str, page: int = 0):
    session = _session(session_id)
    pages = session["pages"]
    if page < 0 or page >= len(pages):
        raise HTTPException(status_code=404, detail="Nomor halaman tidak tersedia.")
    if page not in session["analyses"]:
        try:
            session["analyses"][page] = analyze_page(pages[page], **session["settings"])
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Analisis halaman gagal: {exc}") from exc
    analysis = session["analyses"][page]
    _attach_cv_snapshot(analysis, pages[page])
    palettes = session["deck_palettes"]
    lead_colors = [p.get("colors", [{}])[0].get("hex", "#777777") for p in palettes]
    consistency = None
    if len(lead_colors) > 1:
        # Similarity is an indicator based on dominant RGB colour distance.
        rgb = [tuple(int(c[i:i+2], 16) for i in (1, 3, 5)) for c in lead_colors]
        distances = []
        for a, b in zip(rgb, rgb[1:]):
            distances.append(float(np.linalg.norm(np.array(a, float) - np.array(b, float))))
        consistency = max(0.0, 100.0 - float(np.mean(distances)) / 441.7 * 100.0)
    response = dict(analysis)
    response["session"] = {
        "id": session_id, "filename": session["filename"], "page_count": len(pages),
        "current_page": page, "metadata": session["metadata"],
        "deck_consistency": consistency,
        "deck_palettes": [{"page": i+1, "dominant": lead_colors[i], "harmony": palettes[i].get("harmony", "—")} for i in range(len(palettes))],
    }
    return JSONResponse(_sanitize(response))


@app.get("/api/session/{session_id}/export")
def export_analysis(session_id: str, page: int = 0):
    session = _session(session_id)
    pages = session["pages"]
    if page < 0 or page >= len(pages):
        raise HTTPException(status_code=404, detail="Nomor halaman tidak tersedia.")
    if page not in session["analyses"]:
        session["analyses"][page] = analyze_page(pages[page], **session["settings"])
    result = session["analyses"][page]
    _attach_cv_snapshot(result, pages[page])
    report_data = {
        "aspect_status": result["aspect"]["status"], "text_count": result["text_count"],
        "visual_count": result["visual_count"], "harmony": result["palette"]["harmony"],
        "balance_status": result["layout"]["balance_status"], "alignment_status": result["layout"]["alignment_status"],
        "findings": result["findings"], "palette": result["palette"],
    }
    pdf = build_pdf(report_data, (result["width"], result["height"]))
    csv_buffer = io.StringIO()
    writer = csv.writer(csv_buffer)
    writer.writerow(["ID", "Jenis", "Teks/Deskripsi", "Confidence", "X", "Y", "Lebar", "Tinggi", "Area %", "Kontras"])
    for i, item in enumerate(result["detections"], 1):
        contrast = item.get("contrast", {}).get("ratio")
        writer.writerow([f"T{i}", "Teks", item.get("text", ""), item.get("confidence", ""), item.get("x"), item.get("y"), item.get("w"), item.get("h"), "", contrast])
    for i, item in enumerate(result["visual_elements"], 1):
        writer.writerow([f"V{i}", item.get("kind", "Visual"), "Kandidat visual", item.get("confidence", ""), item.get("x"), item.get("y"), item.get("w"), item.get("h"), item.get("area_percent", ""), ""])
    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("01_desain_asli.png", base64_decode(result["images"]["original"]))
        archive.writestr("02_peta_pointing.png", base64_decode(result["images"]["pointing"]))
        archive.writestr("03_palet_warna.png", base64_decode(result["images"]["palette"]))
        archive.writestr("04_heatmap_bobot_visual.png", base64_decode(result["images"]["heatmap"]))
        archive.writestr("05_data_elemen.csv", csv_buffer.getvalue().encode("utf-8-sig"))
        archive.writestr("06_laporan_analisis.pdf", pdf)
        export_json = _sanitize({k:v for k,v in result.items() if k != "images"})
        for snapshot in export_json.get("cv_snapshot", []):
            snapshot.pop("preview", None)
        archive.writestr("07_hasil_analisis.json", json.dumps(export_json, ensure_ascii=False, indent=2).encode("utf-8"))
        archive.writestr(f"08_file_sumber_{session['filename']}", session["original_bytes"])
    filename = f"TitikRupa_Laporan_{page+1:02d}.zip"
    return Response(zip_buffer.getvalue(), media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@app.get("/api/session/{session_id}/export/{fmt}")
def export_analysis_format(session_id: str, fmt: str, page: int = 0):
    """Export a single report format without changing the original ZIP endpoint."""
    session = _session(session_id)
    pages = session["pages"]
    if page < 0 or page >= len(pages):
        raise HTTPException(status_code=404, detail="Nomor halaman tidak tersedia.")
    if page not in session["analyses"]:
        session["analyses"][page] = analyze_page(pages[page], **session["settings"])
    result = session["analyses"][page]
    _attach_cv_snapshot(result, pages[page])
    safe_stem = Path(session["filename"]).stem.replace(" ", "_")[:48] or "desain"
    fmt = fmt.lower()
    if fmt == "pdf":
        payload = build_pdf({
            "aspect_status": result["aspect"]["status"],
            "text_count": result["text_count"],
            "visual_count": result["visual_count"],
            "harmony": result["palette"]["harmony"],
            "balance_status": result["layout"]["balance_status"],
            "alignment_status": result["layout"]["alignment_status"],
            "findings": result["findings"],
            "palette": result["palette"],
        }, (result["width"], result["height"]))
        media_type, ext = "application/pdf", "pdf"
    elif fmt == "csv":
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["ID", "Jenis", "Teks/Deskripsi", "Confidence", "X", "Y", "Lebar", "Tinggi", "Kontras"])
        for item in result["detections"]:
            writer.writerow([f"T{item.get('point_id') or '?'}", "Teks", item.get("text", ""), item.get("confidence", ""), item.get("x"), item.get("y"), item.get("w"), item.get("h"), item.get("contrast", {}).get("ratio")])
        for item in result["visual_elements"]:
            writer.writerow([f"V{item.get('id', '?')}", item.get("kind", "Visual"), "Kandidat visual", item.get("confidence", ""), item.get("x"), item.get("y"), item.get("w"), item.get("h"), ""])
        payload, media_type, ext = output.getvalue().encode("utf-8-sig"), "text/csv; charset=utf-8", "csv"
    elif fmt == "json":
        clean = _sanitize({k: v for k, v in result.items() if k != "images"})
        for snapshot in clean.get("cv_snapshot", []):
            snapshot.pop("preview", None)
        payload = json.dumps(clean, ensure_ascii=False, indent=2).encode("utf-8")
        media_type, ext = "application/json; charset=utf-8", "json"
    elif fmt == "zip":
        response = export_analysis(session_id, page)
        return response
    else:
        raise HTTPException(status_code=400, detail="Format ekspor tidak didukung.")
    return Response(payload, media_type=media_type, headers={"Content-Disposition": f'attachment; filename="TitikRupa_{safe_stem}_p{page + 1}.{ext}"'})


@app.get("/api/session/{session_id}/crop")
def crop_element(session_id: str, page: int = 0, x: int = 0, y: int = 0, w: int = 80, h: int = 60):
    session = _session(session_id)
    pages = session["pages"]
    if page < 0 or page >= len(pages):
        raise HTTPException(status_code=404, detail="Nomor halaman tidak tersedia.")
    image = pages[page].convert("RGB")
    pad_x, pad_y = max(12, int(w * 0.12)), max(12, int(h * 0.18))
    crop = image.crop((max(0, x - pad_x), max(0, y - pad_y), min(image.width, x + max(1, w) + pad_x), min(image.height, y + max(1, h) + pad_y)))
    buffer = io.BytesIO()
    crop.save(buffer, format="PNG", optimize=True)
    return Response(buffer.getvalue(), media_type="image/png", headers={"Cache-Control": "no-store"})


@app.post("/api/session/{session_id}/cv")
async def process_session_cv(
    session_id: str,
    page: int = Form(0),
    operation: str = Form(...),
    params: str = Form("{}"),
    second_file: UploadFile | None = File(None),
):
    """Run a Computer Vision operation directly on the currently audited page."""
    session = _session(session_id)
    pages = session["pages"]
    if page < 0 or page >= len(pages):
        raise HTTPException(status_code=404, detail="Nomor halaman tidak tersedia.")
    if operation not in {item["id"] for group in OPERATION_CATALOG for item in group["items"]}:
        raise HTTPException(status_code=400, detail="Operasi Computer Vision tidak dikenal.")
    try:
        options = json.loads(params or "{}")
        if not isinstance(options, dict):
            raise ValueError("Parameter operasi harus berupa objek JSON.")
        source = pages[page].convert("RGB")
        # Keep interactive operations responsive on unusually large source files.
        if max(source.size) > 2200:
            source.thumbnail((2200, 2200), Image.Resampling.LANCZOS)
        rgb = np.asarray(source, dtype=np.uint8)
        second_rgb = None
        if second_file is not None:
            second_data = await second_file.read()
            if second_data:
                if len(second_data) > MAX_UPLOAD_BYTES:
                    raise ValueError("Frame pembanding maksimal 24 MB.")
                second = Image.open(io.BytesIO(second_data)).convert("RGB")
                second.thumbnail((2200, 2200), Image.Resampling.LANCZOS)
                second_rgb = np.asarray(second, dtype=np.uint8)
        output, metrics = run_operation(rgb, operation, options, second_rgb)
        if isinstance(output, np.ndarray):
            output_image = Image.fromarray(np.clip(output, 0, 255).astype(np.uint8))
        else:
            output_image = output.convert("RGB")
        if output_image.mode not in {"RGB", "RGBA"}:
            output_image = output_image.convert("RGB")
        return JSONResponse({
            "operation": operation,
            "image": png_b64(output_image),
            "metrics": _sanitize(metrics),
            "source": {"width": source.width, "height": source.height},
        })
    except (ValueError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Operasi Computer Vision gagal: {exc}") from exc


def base64_decode(value: str) -> bytes:
    import base64
    return base64.b64decode(value.encode("ascii"))


@app.post("/api/cv/process")
async def process_cv_operation(
    file: UploadFile = File(...),
    operation: str = Form(...),
    params: str = Form("{}"),
    second_file: UploadFile | None = File(None),
):
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Pilih gambar terlebih dahulu.")
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Ukuran file maksimal 24 MB.")
    try:
        image = Image.open(io.BytesIO(data)).convert("RGB")
        rgb = np.asarray(image, dtype=np.uint8)
        second_rgb = None
        if second_file is not None:
            second_data = await second_file.read()
            if second_data:
                second_rgb = np.asarray(Image.open(io.BytesIO(second_data)).convert("RGB"), dtype=np.uint8)
        options = json.loads(params or "{}")
        if not isinstance(options, dict):
            raise ValueError("Parameter harus berupa objek JSON.")
        output, metrics = run_operation(rgb, operation, options, second_rgb)
    except (ValueError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Operasi gagal: {exc}") from exc
    return JSONResponse({"operation": operation, "image": png_b64(output), "metrics": _sanitize(metrics)})


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("server:app", host="127.0.0.1", port=8000, reload=False)
