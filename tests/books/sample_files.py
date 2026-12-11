"""Small files made in code, so no binary sample is committed (v2 WP05)."""

import io
import json
import zipfile

from docx import Document
from openpyxl import Workbook
from PIL import Image, ImageDraw
from pptx import Presentation


def words(topic: str, count: int) -> str:
    """`count` different words about a topic, as sentences of ten words."""
    parts = [f"{topic}{i}" for i in range(count)]
    return " ".join(" ".join(parts[i : i + 10]) + "." for i in range(0, count, 10))


def png(shade: int = 0) -> bytes:
    """A picture big enough to be kept (200 × 150 or more)."""
    image = Image.new("RGB", (320, 240), (shade % 256, 200, 120))
    ImageDraw.Draw(image).rectangle((20 + shade, 20, 200, 180), fill=(10, 10, 10 + shade))
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


def pdf(pages: list[list[tuple[str, int]]], outline: list[tuple[str, int]] = ()) -> bytes:
    """A PDF from (line, font size) lists, one per page, with optional bookmarks (title, page)."""
    from pypdf import PdfReader, PdfWriter

    objects = ["<< /Type /Catalog /Pages 2 0 R >>", "", "<< /Type /Font /Subtype /Type1 "
               "/BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"]  # fmt: skip
    kids = []
    for lines in pages:
        stream, y = "BT\n", 800
        for text, size in lines:
            y -= size + 6
            safe = text.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)")
            stream += f"/F1 {size} Tf 1 0 0 1 50 {y} Tm ({safe}) Tj\n"
        stream += "ET"
        objects.append(f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream")
        objects.append(
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font "
            f"<< /F1 3 0 R >> >> /Contents {len(objects)} 0 R >>"
        )
        kids.append(f"{len(objects)} 0 R")
    objects[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>"
    out = b"%PDF-1.4\n"
    places = []
    for number, body in enumerate(objects, start=1):
        places.append(len(out))
        out += f"{number} 0 obj\n{body}\nendobj\n".encode("latin-1")
    start = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{place:010d} 00000 n \n".encode() for place in places)
    out += f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF".encode()
    if not outline:
        return out
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(out)))
    for title, page in outline:
        writer.add_outline_item(title, page - 1)
    saved = io.BytesIO()
    writer.write(saved)
    return saved.getvalue()


def docx() -> bytes:
    """Two chapters with Word heading styles, a list, a comparison table and a picture."""
    doc = Document()
    doc.add_heading("Mạng máy tính", 1)
    doc.add_paragraph(words("mang", 200))
    doc.add_picture(io.BytesIO(png(7)))
    doc.add_heading("TCP và UDP", 1)
    doc.add_paragraph(words("giaothuc", 180))
    doc.add_paragraph("Bắt tay ba bước", style="List Bullet")
    doc.add_paragraph("Kiểm soát luồng", style="List Bullet")
    table = doc.add_table(rows=0, cols=3)
    for row in (
        ("Tiêu chí", "TCP", "UDP"),
        ("Tin cậy", "có", "không"),
        ("Tốc độ", "chậm", "nhanh"),
    ):
        for cell, text in zip(table.add_row().cells, row, strict=True):
            cell.text = text
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def pptx(slides: list[tuple[str, list[str]]]) -> bytes:
    """Slides as (title, bullet lines)."""
    deck = Presentation()
    for title, lines in slides:
        slide = deck.slides.add_slide(deck.slide_layouts[1])
        slide.shapes.title.text = title
        slide.placeholders[1].text = "\n".join(lines)
    out = io.BytesIO()
    deck.save(out)
    return out.getvalue()


def xlsx(sheets: dict[str, list[list[object]]]) -> bytes:
    """A workbook from {sheet name: rows}."""
    book = Workbook()
    book.remove(book.active)
    for name, rows in sheets.items():
        sheet = book.create_sheet(name)
        for row in rows:
            sheet.append(row)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def notebook(cells: list[tuple[str, str]]) -> bytes:
    """A Jupyter notebook from (cell type, source)."""
    body = {
        "metadata": {"language_info": {"name": "python"}},
        "cells": [{"cell_type": kind, "source": text.splitlines(True)} for kind, text in cells],
        "nbformat": 4,
        "nbformat_minor": 5,
    }
    return json.dumps(body, ensure_ascii=False).encode()


def odt(body: str) -> bytes:
    """An OpenDocument text file around the given XML body."""
    spaces = " ".join(
        f'xmlns:{short}="urn:oasis:names:tc:opendocument:xmlns:{name}:1.0"'
        for short, name in (("office", "office"), ("text", "text"), ("table", "table"))
    )
    xml = (
        f'<?xml version="1.0" encoding="UTF-8"?><office:document-content {spaces}>'
        f"<office:body><office:text>{body}</office:text></office:body></office:document-content>"
    )
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr("content.xml", xml)
    return out.getvalue()


def mp4(seconds: int) -> bytes:
    """The first boxes of an MP4: a signature and a movie header with the duration."""
    header = b"\x00" * 4 + b"\x00" * 8 + (1000).to_bytes(4, "big")
    header += (seconds * 1000).to_bytes(4, "big") + b"\x00" * 80
    return b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 12 + b"\x00\x00\x00\x6cmvhd" + header
