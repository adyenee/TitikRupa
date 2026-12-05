"""Penyusunan laporan pemeriksaan desain dalam format PDF.

Modul ini mengubah struktur hasil analisis menjadi dokumen A4 menggunakan
ReportLab Platypus. Isi laporan mencakup ringkasan ukuran dan indikator desain,
tabel temuan beserta prioritas dan saran, palet warna dominan, serta catatan
interpretasi mengenai batas analisis otomatis.

POTONGAN KODE REPRESENTATIF
    findings = result.get("findings", [])
    rows = [["Kategori", "Prioritas", "Temuan", "Saran"]]
    for finding in findings:
        rows.append([...])

Data disusun menjadi elemen Paragraph, Table, dan Spacer. Teks di-escape
sebelum ditempatkan pada Paragraph, kemudian dokumen dirender ke buffer memori
dan dikembalikan sebagai byte PDF.
"""

from __future__ import annotations

from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak
)


def build_pdf(result: dict, image_size: tuple[int, int]) -> bytes:
    """Build a concise, readable design-review PDF report."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=17*mm,
        leftMargin=17*mm,
        topMargin=17*mm,
        bottomMargin=17*mm,
        title="TitikRupa — Laporan Analisis Desain",
        author="TitikRupa",
    )
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="TRSubtitle", parent=styles["Normal"], textColor=colors.HexColor("#64748B"),
        fontSize=9, leading=13, spaceAfter=8
    ))
    styles.add(ParagraphStyle(
        name="TRBody", parent=styles["BodyText"], fontSize=8.5, leading=12,
        textColor=colors.HexColor("#26364A"), spaceAfter=4
    ))
    styles.add(ParagraphStyle(
        name="TRSmall", parent=styles["BodyText"], fontSize=7.5, leading=10,
        textColor=colors.HexColor("#526174")
    ))
    story = [
        Paragraph("TitikRupa", styles["Title"]),
        Paragraph("Laporan pemeriksaan komposisi dan kualitas visual", styles["TRSubtitle"]),
        Paragraph("Ringkasan dokumen", styles["Heading2"]),
    ]

    width, height = image_size
    summary_rows = [
        ["Ukuran kanvas", f"{width:,} × {height:,} px"],
        ["Rasio kanvas", escape(str(result.get("aspect_status", "—")))],
        ["Baris teks dikenali", str(result.get("text_count", 0))],
        ["Kandidat elemen visual", str(result.get("visual_count", 0))],
        ["Kesesuaian warna", escape(str(result.get("harmony", "—")))],
        ["Keseimbangan", escape(str(result.get("balance_status", "—")))],
        ["Alignment", escape(str(result.get("alignment_status", "—")))],
    ]
    summary_table = Table(summary_rows, colWidths=[48*mm, 115*mm])
    summary_table.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (0,-1), colors.HexColor("#EEF3F7")),
        ("TEXTCOLOR", (0,0), (-1,-1), colors.HexColor("#24364B")),
        ("GRID", (0,0), (-1,-1), .35, colors.HexColor("#D9E2EC")),
        ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
        ("FONTNAME", (0,0), (0,-1), "Helvetica-Bold"),
        ("FONTSIZE", (0,0), (-1,-1), 8),
        ("PADDING", (0,0), (-1,-1), 6),
    ]))
    story += [summary_table, Spacer(1, 12), Paragraph("Temuan dan saran perbaikan", styles["Heading2"])]

    findings = result.get("findings", [])
    if findings:
        rows = [["Kategori", "Prioritas", "Temuan", "Saran"]]
        for finding in findings:
            rows.append([
                Paragraph(escape(str(finding.get("category", "—"))), styles["TRSmall"]),
                Paragraph(escape(str(finding.get("level", "Info"))), styles["TRSmall"]),
                Paragraph(
                    f"<b>{escape(str(finding.get('title', '')))}</b><br/>{escape(str(finding.get('detail', '')))}",
                    styles["TRSmall"]
                ),
                Paragraph(escape(str(finding.get("action", ""))), styles["TRSmall"]),
            ])
        table = Table(rows, colWidths=[25*mm, 25*mm, 63*mm, 50*mm], repeatRows=1)
        table.setStyle(TableStyle([
            ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#173B57")),
            ("TEXTCOLOR", (0,0), (-1,0), colors.white),
            ("GRID", (0,0), (-1,-1), .35, colors.HexColor("#D9E2EC")),
            ("VALIGN", (0,0), (-1,-1), "TOP"),
            ("FONTSIZE", (0,0), (-1,-1), 7),
            ("PADDING", (0,0), (-1,-1), 5),
        ]))
        story.append(table)
    else:
        story.append(Paragraph("Belum ada temuan otomatis yang dicatat.", styles["TRBody"]))

    story += [Spacer(1, 12), Paragraph("Palet warna dominan", styles["Heading2"])]
    palette = result.get("palette", {}).get("colors", [])
    if palette:
        rows = [["Warna", "Kode HEX", "Proporsi"]]
        for color in palette:
            rows.append([
                Paragraph(
                    f'<font color="{escape(color["hex"])}">●</font>',
                    styles["TRBody"]
                ),
                escape(color["hex"]),
                f"{color['share_percent']:.1f}%",
            ])
        color_table = Table(rows, colWidths=[25*mm, 65*mm, 35*mm])
        color_table.setStyle(TableStyle([
            ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#EEF3F7")),
            ("GRID", (0,0), (-1,-1), .35, colors.HexColor("#D9E2EC")),
            ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
            ("FONTSIZE", (0,0), (-1,-1), 8),
            ("PADDING", (0,0), (-1,-1), 5),
        ]))
        story.append(color_table)
        story.append(Paragraph(
            f"Karakter hubungan hue: <b>{escape(result.get('palette', {}).get('harmony', '—'))}</b>. "
            f"{escape(result.get('palette', {}).get('harmony_note', ''))}",
            styles["TRBody"]
        ))

    story += [
        Spacer(1, 14),
        Paragraph("Catatan interpretasi", styles["Heading2"]),
        Paragraph(
            "Hasil analisis visual merupakan estimasi berbasis computer vision dan OCR. "
            "Kandidat elemen non-teks bukan pengenalan objek semantik yang sempurna. "
            "Penilaian proporsi, warna, alignment, dan keseimbangan harus disesuaikan dengan tujuan desain, "
            "audiens, media, serta konteks penggunaan. Tidak adanya peringatan bukan jaminan desain sempurna.",
            styles["TRSmall"]
        ),
        Spacer(1, 10),
        Paragraph("Dibuat dengan TitikRupa · Visual Design Analyzer", styles["TRSmall"]),
    ]
    doc.build(story)
    return buffer.getvalue()
