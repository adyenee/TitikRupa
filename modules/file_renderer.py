"""Pembacaan dan perenderan berkas desain menjadi citra halaman.

Berkas raster dibuka dengan Pillow dan orientasi EXIF diperhitungkan. PDF
dirender per halaman melalui PyMuPDF. Dokumen Office dikonversi ke PDF memakai
LibreOffice, kemudian halamannya dirender. Untuk PPTX tersedia jalur fallback
yang membaca struktur XML, relasi gambar, bentuk dasar, warna tema, dan teks.

POTONGAN KODE REPRESENTATIF
    extension = Path(filename).suffix.lower()
    if extension in RASTER_EXTENSIONS:
        pages = _open_raster(data)
    if extension == ".pdf":
        return _render_pdf(data, max_pages, pdf_scale)

Ekstensi menentukan jalur pembacaan. Keluaran berupa daftar gambar halaman
beserta metadata sumber, jumlah halaman, metode render, dan peringatan bila
hanya sebagian halaman dimuat.

Renderer PPTX fallback menggambar ulang bentuk umum dan gambar dari struktur
XML. Efek kompleks seperti animasi, SmartArt, transparansi, gradien, transisi,
dan font khusus tidak selalu identik dengan aplikasi Office aslinya.
"""

from __future__ import annotations

import io
import os
import posixpath
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path
from typing import Any
import xml.etree.ElementTree as ET

from PIL import Image, ImageDraw, ImageFont, ImageOps


RASTER_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff", ".gif"}
PRESENTATION_EXTENSIONS = {".pptx"}
DOCUMENT_EXTENSIONS = {".pdf", ".docx", ".doc", ".xlsx", ".xls", ".odt", ".ods", ".odp", ".ppt", ".svg", ".odg"}
SUPPORTED_EXTENSIONS = sorted(
    {ext.lstrip(".") for ext in RASTER_EXTENSIONS | PRESENTATION_EXTENSIONS | DOCUMENT_EXTENSIONS}
)

EMU_PER_INCH = 914400
NS = {
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "rel": "http://schemas.openxmlformats.org/package/2006/relationships",
}
A = "{%s}" % NS["a"]
P = "{%s}" % NS["p"]
R = "{%s}" % NS["r"]


class RenderError(RuntimeError):
    """Raised when an uploaded design file cannot be rendered."""


def _open_raster(data: bytes) -> list[Image.Image]:
    try:
        image = Image.open(io.BytesIO(data))
        image = ImageOps.exif_transpose(image)
        if getattr(image, "is_animated", False):
            image.seek(0)
        return [image.convert("RGB")]
    except Exception as exc:
        raise RenderError(f"Gambar tidak dapat dibaca: {exc}") from exc


def _render_pdf(data: bytes, max_pages: int, scale: float) -> tuple[list[Image.Image], dict]:
    try:
        import fitz
    except ImportError:
        raise RenderError(
            "Pembaca PDF belum tersedia. Pasang dependency dengan "
            "`python -m pip install PyMuPDF`, lalu jalankan ulang aplikasi."
        )

    try:
        document = fitz.open(stream=data, filetype="pdf")
        total_pages = len(document)
        pages = []
        for index in range(min(total_pages, max_pages)):
            page = document.load_page(index)
            pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
            image = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
            pages.append(image)
        document.close()
    except Exception as exc:
        raise RenderError(f"PDF tidak dapat dirender: {exc}") from exc

    metadata = {
        "source_type": "PDF",
        "total_pages": total_pages,
        "rendered_pages": len(pages),
        "render_method": "PyMuPDF",
        "warning": (
            f"Dokumen memiliki {total_pages} halaman. Hanya {len(pages)} halaman pertama yang dimuat."
            if total_pages > len(pages) else ""
        ),
    }
    return pages, metadata


def _find_libreoffice() -> str | None:
    for name in ("soffice", "libreoffice"):
        found = shutil.which(name)
        if found:
            return found
    candidates = [
        r"C:\Program Files\LibreOffice\program\soffice.exe",
        r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
    ]
    for candidate in candidates:
        if os.path.isfile(candidate):
            return candidate
    return None


def _render_pdf_path(pdf_path: str, max_pages: int, scale: float) -> tuple[list[Image.Image], dict]:
    try:
        import fitz
    except ImportError:
        raise RenderError(
            "Konversi dokumen berhasil, tetapi PyMuPDF belum tersedia untuk membaca hasilnya. "
            "Pasang dengan `python -m pip install PyMuPDF`."
        )
    document = fitz.open(pdf_path)
    total_pages = len(document)
    pages = []
    for index in range(min(total_pages, max_pages)):
        pix = document.load_page(index).get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
        pages.append(Image.frombytes("RGB", [pix.width, pix.height], pix.samples))
    document.close()
    return pages, {
        "source_type": "Dokumen",
        "total_pages": total_pages,
        "rendered_pages": len(pages),
        "render_method": "LibreOffice + PyMuPDF",
        "warning": (
            f"Dokumen memiliki {total_pages} halaman. Hanya {len(pages)} halaman pertama yang dimuat."
            if total_pages > len(pages) else ""
        ),
    }


def _hex_color(element: ET.Element | None, theme: dict[str, str], default: str = "#FFFFFF") -> str:
    if element is None:
        return default
    fill = element.find(f"{A}solidFill")
    if fill is None or len(fill) == 0:
        return default
    color = fill[0]
    tag = color.tag.rsplit("}", 1)[-1]
    value = color.attrib.get("val", "")
    if tag == "srgbClr" and len(value) == 6:
        return f"#{value.upper()}"
    if tag == "schemeClr":
        return theme.get(value, default)
    if tag == "sysClr":
        return f"#{color.attrib.get('lastClr', 'FFFFFF').upper()}"
    return default


def _read_theme(zf: zipfile.ZipFile) -> dict[str, str]:
    theme = {
        "dk1": "#000000", "lt1": "#FFFFFF", "dk2": "#1F1F1F", "lt2": "#EEEEEE",
        "accent1": "#4472C4", "accent2": "#ED7D31", "accent3": "#A5A5A5",
        "accent4": "#FFC000", "accent5": "#5B9BD5", "accent6": "#70AD47",
        "hlink": "#0563C1", "folHlink": "#954F72",
    }
    try:
        root = ET.fromstring(zf.read("ppt/theme/theme1.xml"))
        scheme = root.find(f".//{A}clrScheme")
        if scheme is not None:
            for child in scheme:
                if len(child):
                    node = child[0]
                    key = child.tag.rsplit("}", 1)[-1]
                    value = node.attrib.get("val") or node.attrib.get("lastClr")
                    if value and len(value) == 6:
                        theme[key] = f"#{value.upper()}"
    except Exception:
        pass
    return theme


def _font_for(size: int, bold: bool = False, italic: bool = False):
    candidates = []
    if bold and italic:
        candidates += ["/usr/share/fonts/truetype/dejavu/DejaVuSans-BoldOblique.ttf", "arialbi.ttf"]
    elif bold:
        candidates += ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "arialbd.ttf"]
    elif italic:
        candidates += ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Oblique.ttf", "ariali.ttf"]
    candidates += ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "arial.ttf"]
    for path in candidates:
        try:
            return ImageFont.truetype(path, max(8, size))
        except Exception:
            continue
    return ImageFont.load_default()


def _shape_box(shape: ET.Element, scale_x: float, scale_y: float):
    xfrm = shape.find(f"{P}spPr/{A}xfrm")
    if xfrm is None:
        xfrm = shape.find(f"{P}xfrm")
    if xfrm is None:
        return None
    off = xfrm.find(f"{A}off")
    ext = xfrm.find(f"{A}ext")
    if off is None or ext is None:
        return None
    x = int(float(off.attrib.get("x", 0)) * scale_x)
    y = int(float(off.attrib.get("y", 0)) * scale_y)
    w = int(float(ext.attrib.get("cx", 0)) * scale_x)
    h = int(float(ext.attrib.get("cy", 0)) * scale_y)
    return x, y, max(1, w), max(1, h)


def _wrap_text(text: str, font, max_width: int, draw: ImageDraw.ImageDraw) -> list[str]:
    lines = []
    for paragraph in text.split("\n"):
        words = paragraph.split()
        if not words:
            lines.append("")
            continue
        current = words[0]
        for word in words[1:]:
            candidate = current + " " + word
            if draw.textbbox((0, 0), candidate, font=font)[2] <= max_width:
                current = candidate
            else:
                lines.append(current)
                current = word
        lines.append(current)
    return lines


def _draw_shape_text(draw, shape, box, theme, scale_x, scale_y, default_color="#222222"):
    x, y, w, h = box
    tx_body = shape.find(f"{P}txBody")
    if tx_body is None:
        return

    body_pr = tx_body.find(f"{A}bodyPr")
    margin_l = int((float(body_pr.attrib.get("lIns", 91440)) if body_pr is not None else 91440) * scale_x)
    margin_r = int((float(body_pr.attrib.get("rIns", 91440)) if body_pr is not None else 91440) * scale_x)
    margin_t = int((float(body_pr.attrib.get("tIns", 45720)) if body_pr is not None else 45720) * scale_y)
    margin_b = int((float(body_pr.attrib.get("bIns", 45720)) if body_pr is not None else 45720) * scale_y)
    available_w = max(12, w - margin_l - margin_r)
    cursor_y = y + margin_t

    for paragraph in tx_body.findall(f"{A}p"):
        text_parts = []
        run_props = None
        for node in list(paragraph):
            if node.tag in (f"{A}r", f"{A}fld"):
                t = node.find(f"{A}t")
                if t is not None and t.text:
                    text_parts.append(t.text)
                if run_props is None:
                    run_props = node.find(f"{A}rPr")
            elif node.tag == f"{A}br":
                text_parts.append("\n")
        paragraph_text = "".join(text_parts)
        if not paragraph_text:
            continue

        size_pt = 18.0
        color = default_color
        bold = False
        italic = False
        if run_props is not None:
            try:
                size_pt = float(run_props.attrib.get("sz", "1800")) / 100.0
            except Exception:
                pass
            bold = run_props.attrib.get("b") == "1"
            italic = run_props.attrib.get("i") == "1"
            color_node = run_props.find(f"{A}solidFill")
            if color_node is not None and len(color_node):
                cn = color_node[0]
                key = cn.attrib.get("val", "")
                tag = cn.tag.rsplit("}", 1)[-1]
                if tag == "srgbClr" and len(key) == 6:
                    color = f"#{key}"
                elif tag == "schemeClr":
                    color = theme.get(key, color)

        font_size = max(8, int(size_pt * EMU_PER_INCH / 72 * scale_x))
        font = _font_for(font_size, bold, italic)
        p_pr = paragraph.find(f"{A}pPr")
        alignment = p_pr.attrib.get("algn", "l") if p_pr is not None else "l"
        lines = _wrap_text(paragraph_text, font, available_w, draw)
        line_height = max(font_size + 3, int(font_size * 1.28))
        for line in lines:
            if cursor_y + line_height > y + h - margin_b:
                return
            line_w = draw.textbbox((0, 0), line, font=font)[2]
            if alignment == "ctr":
                tx = x + margin_l + max(0, (available_w - line_w) // 2)
            elif alignment == "r":
                tx = x + margin_l + max(0, available_w - line_w)
            else:
                tx = x + margin_l
            draw.text((tx, cursor_y), line, font=font, fill=color)
            cursor_y += line_height
        cursor_y += max(1, int(font_size * 0.15))


def _render_pptx_fallback(data: bytes, max_pages: int, output_width: int = 1600):
    """Render common PowerPoint shapes and pictures when LibreOffice is unavailable."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
        presentation = ET.fromstring(zf.read("ppt/presentation.xml"))
        size = presentation.find(f"{P}sldSz")
        slide_w = int(size.attrib.get("cx", 9144000)) if size is not None else 9144000
        slide_h = int(size.attrib.get("cy", 5143500)) if size is not None else 5143500
        scale_x = output_width / max(1, slide_w)
        output_height = max(1, int(slide_h * scale_x))
        theme = _read_theme(zf)

        rel_root = ET.fromstring(zf.read("ppt/_rels/presentation.xml.rels"))
        rels = {r.attrib["Id"]: r.attrib["Target"] for r in rel_root.findall(f"{NS['rel'] and '{'+NS['rel']+'}'}Relationship")}
        slide_paths = []
        slide_list = presentation.find(f"{P}sldIdLst")
        if slide_list is not None:
            for slide_id in list(slide_list):
                rid = slide_id.attrib.get(R + "id")
                target = rels.get(rid)
                if target:
                    slide_paths.append(posixpath.normpath(posixpath.join("ppt", target)))

        pages = []
        for slide_path in slide_paths[:max_pages]:
            root = ET.fromstring(zf.read(slide_path))
            bg_color = "#FFFFFF"
            bg = root.find(f".//{P}cSld/{P}bg")
            if bg is not None:
                bg_pr = bg.find(f"{P}bgPr")
                if bg_pr is not None:
                    bg_color = _hex_color(bg_pr, theme, "#FFFFFF")
            canvas = Image.new("RGB", (output_width, output_height), bg_color)
            draw = ImageDraw.Draw(canvas)

            rel_path = posixpath.join(posixpath.dirname(slide_path), "_rels", posixpath.basename(slide_path) + ".rels")
            image_rels = {}
            if rel_path in zf.namelist():
                rel_xml = ET.fromstring(zf.read(rel_path))
                for rel in rel_xml:
                    target = rel.attrib.get("Target", "")
                    if "image" in rel.attrib.get("Type", ""):
                        image_rels[rel.attrib["Id"]] = posixpath.normpath(
                            posixpath.join(posixpath.dirname(slide_path), target)
                        )

            tree = root.find(f".//{P}spTree")
            if tree is not None:
                for shape in list(tree):
                    if shape.tag == f"{P}nvGrpSpPr" or shape.tag == f"{P}grpSpPr":
                        continue

                    if shape.tag == f"{P}pic":
                        xfrm = shape.find(f"{P}spPr/{A}xfrm")
                        if xfrm is None:
                            continue
                        off = xfrm.find(f"{A}off")
                        ext = xfrm.find(f"{A}ext")
                        if off is None or ext is None:
                            continue
                        x = int(int(off.attrib.get("x", 0)) * scale_x)
                        y = int(int(off.attrib.get("y", 0)) * scale_x)
                        w = max(1, int(int(ext.attrib.get("cx", 0)) * scale_x))
                        h = max(1, int(int(ext.attrib.get("cy", 0)) * scale_x))
                        blip = shape.find(f".//{A}blip")
                        rid = blip.attrib.get(R + "embed") if blip is not None else None
                        media_path = image_rels.get(rid)
                        if media_path and media_path in zf.namelist():
                            try:
                                photo = Image.open(io.BytesIO(zf.read(media_path))).convert("RGB")
                                crop_node = shape.find(f".//{A}srcRect")
                                if crop_node is not None:
                                    l = int(crop_node.attrib.get("l", 0)) / 100000
                                    t = int(crop_node.attrib.get("t", 0)) / 100000
                                    r = int(crop_node.attrib.get("r", 0)) / 100000
                                    b = int(crop_node.attrib.get("b", 0)) / 100000
                                    pw, ph = photo.size
                                    photo = photo.crop((int(pw*l), int(ph*t), int(pw*(1-r)), int(ph*(1-b))))
                                photo = ImageOps.fit(photo, (w, h), method=Image.Resampling.LANCZOS)
                                canvas.paste(photo, (x, y))
                            except Exception:
                                pass
                        continue

                    if shape.tag not in (f"{P}sp", f"{P}cxnSp"):
                        continue
                    box = _shape_box(shape, scale_x, scale_x)
                    if box is None:
                        continue
                    x, y, w, h = box
                    sp_pr = shape.find(f"{P}spPr")
                    geom = sp_pr.find(f"{A}prstGeom") if sp_pr is not None else None
                    preset = geom.attrib.get("prst", "rect") if geom is not None else "rect"
                    fill = _hex_color(sp_pr, theme, "#FFFFFF") if sp_pr is not None else "#FFFFFF"
                    no_fill = sp_pr is not None and sp_pr.find(f"{A}noFill") is not None
                    line_node = sp_pr.find(f"{A}ln") if sp_pr is not None else None
                    line_color = _hex_color(line_node, theme, "#64748B") if line_node is not None else None
                    line_width = 1
                    if line_node is not None:
                        try:
                            line_width = max(1, int(int(line_node.attrib.get("w", "9525")) * scale_x))
                        except Exception:
                            pass

                    coords = [x, y, x + w, y + h]
                    if preset in ("ellipse", "oval"):
                        if no_fill:
                            draw.ellipse(coords, outline=line_color, width=line_width)
                        else:
                            draw.ellipse(coords, fill=fill, outline=line_color, width=line_width)
                    elif preset in ("roundRect", "round1Rect"):
                        if no_fill:
                            draw.rounded_rectangle(coords, radius=max(4, int(min(w,h)*0.08)), outline=line_color, width=line_width)
                        else:
                            draw.rounded_rectangle(coords, radius=max(4, int(min(w,h)*0.08)), fill=fill, outline=line_color, width=line_width)
                    elif preset in ("triangle", "rtTriangle"):
                        points = [(x+w//2, y), (x+w, y+h), (x, y+h)]
                        draw.polygon(points, fill=None if no_fill else fill, outline=line_color)
                    elif preset in ("line", "straightConnector1") or shape.tag == f"{P}cxnSp":
                        draw.line((x, y, x+w, y+h), fill=line_color or fill, width=line_width)
                    elif preset in ("diamond",):
                        points = [(x+w//2,y),(x+w,y+h//2),(x+w//2,y+h),(x,y+h//2)]
                        draw.polygon(points, fill=None if no_fill else fill, outline=line_color)
                    else:
                        if no_fill:
                            draw.rectangle(coords, outline=line_color, width=line_width)
                        else:
                            draw.rectangle(coords, fill=fill, outline=line_color, width=line_width)

                    try:
                        fill_rgb = tuple(int(fill[i:i+2], 16) for i in (1, 3, 5))
                        linear = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
                                  for v in [c / 255 for c in fill_rgb]]
                        luminance = 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]
                        default_text_color = "#FFFFFF" if luminance < 0.30 else "#24364B"
                    except Exception:
                        default_text_color = "#24364B"
                    _draw_shape_text(
                        draw, shape, box, theme, scale_x, scale_x,
                        default_color=default_text_color
                    )

            pages.append(canvas)
        zf.close()
        if not pages:
            raise RenderError("Tidak ditemukan slide yang dapat dirender pada file PPTX.")
        return pages, {
            "source_type": "PowerPoint",
            "total_pages": len(slide_paths),
            "rendered_pages": len(pages),
            "render_method": "PowerPoint XML renderer (fallback)",
            "warning": (
                "Slide dirender menggunakan pembaca bentuk dasar. Beberapa efek kompleks seperti animasi, "
                "transparansi, SmartArt, gradien, font khusus, dan transisi mungkin berbeda dari PowerPoint asli."
            ),
        }
    except RenderError:
        raise
    except Exception as exc:
        raise RenderError(
            "Slide PPTX tidak dapat dirender otomatis. Coba pasang LibreOffice untuk hasil render yang lebih akurat. "
            f"Detail: {exc}"
        ) from exc


def render_upload(
    filename: str,
    data: bytes,
    max_pages: int = 40,
    pdf_scale: float = 1.6,
) -> tuple[list[Image.Image], dict[str, Any]]:
    """Render an uploaded image, PDF, presentation, or office document into page images."""
    extension = Path(filename).suffix.lower()
    if extension in RASTER_EXTENSIONS:
        pages = _open_raster(data)
        return pages, {
            "source_type": "Gambar",
            "total_pages": 1,
            "rendered_pages": 1,
            "render_method": "Pillow",
            "warning": "",
        }

    if extension == ".pdf":
        return _render_pdf(data, max_pages, pdf_scale)

    if extension == ".pptx":
        office = _find_libreoffice()
        if office:
            try:
                with tempfile.TemporaryDirectory(prefix="titikrupa_") as tmp:
                    input_path = os.path.join(tmp, Path(filename).name)
                    with open(input_path, "wb") as file:
                        file.write(data)
                    command = [
                        office, "--headless", "--convert-to", "pdf",
                        "--outdir", tmp, input_path
                    ]
                    process = subprocess.run(
                        command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                        timeout=120, check=False
                    )
                    pdf_path = os.path.splitext(input_path)[0] + ".pdf"
                    if process.returncode == 0 and os.path.exists(pdf_path):
                        pages, metadata = _render_pdf_path(pdf_path, max_pages, pdf_scale)
                        metadata["source_type"] = "PowerPoint"
                        return pages, metadata
            except Exception:
                pass
        return _render_pptx_fallback(data, max_pages)

    if extension in DOCUMENT_EXTENSIONS:
        office = _find_libreoffice()
        if not office:
            raise RenderError(
                f"File {extension} memerlukan LibreOffice untuk dikonversi menjadi halaman visual. "
                "Pasang LibreOffice atau unggah versi PDF-nya."
            )
        try:
            with tempfile.TemporaryDirectory(prefix="titikrupa_") as tmp:
                input_path = os.path.join(tmp, Path(filename).name)
                with open(input_path, "wb") as file:
                    file.write(data)
                process = subprocess.run(
                    [office, "--headless", "--convert-to", "pdf", "--outdir", tmp, input_path],
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    timeout=120, check=False
                )
                pdf_path = os.path.splitext(input_path)[0] + ".pdf"
                if process.returncode != 0 or not os.path.exists(pdf_path):
                    detail = process.stderr.decode("utf-8", errors="ignore")[-500:]
                    raise RenderError(f"Konversi dokumen gagal. {detail}")
                pages, metadata = _render_pdf_path(pdf_path, max_pages, pdf_scale)
                metadata["source_type"] = extension.lstrip(".").upper()
                return pages, metadata
        except RenderError:
            raise
        except Exception as exc:
            raise RenderError(f"Dokumen gagal dikonversi: {exc}") from exc

    raise RenderError(
        f"Format {extension or 'tidak dikenal'} belum didukung. "
        f"Format yang didukung: {', '.join(SUPPORTED_EXTENSIONS)}."
    )
