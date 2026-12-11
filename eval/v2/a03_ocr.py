"""Benchmark of A03 reading pictures (v2 WP19): PaddleOCR + VietOCR against RapidOCR alone.

Usage: python -m eval.v2.a03_ocr     (needs requirements-ocr.txt; no AI, no network after the
models are downloaded once)

The pictures are drawn here with Windows fonts, so the true text is known: printed English and
Vietnamese, small text, a noisy and blurred scan, a script font that looks hand-written, a table
and a diagram of boxes and arrows. Metrics: character error rate (CER, edit distance / length of
the truth), seconds per picture, the image type found, and whether the give-up rule handed the
picture to AI. Small invented data set: see the limitations in the report.
"""

import io
import json
import random
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from src.books import ocr

FONTS = Path("C:/Windows/Fonts")
OUT = Path(__file__).parent / "reports" / "A03_results.json"
LINES_EN = ["Recursion is a function calling itself.", "Merge sort runs in O(n log n) time."]
LINES_VI = ["Đệ quy là hàm gọi chính nó.", "Cần có điểm dừng để không lặp mãi."]


def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / name), size)


def _page(lines: list[str], font: str, size: int, noise: bool = False) -> bytes:
    img = Image.new("RGB", (1100, 90 + 70 * len(lines)), "white")
    draw = ImageDraw.Draw(img)
    for n, text in enumerate(lines):
        draw.text((30, 30 + 70 * n), text, fill="black", font=_font(font, size))
    if noise:
        rng = random.Random(3)
        for _ in range(2500):
            draw.point((rng.randrange(img.width), rng.randrange(img.height)), fill="grey")
        img = img.rotate(1.5, fillcolor="white").filter(ImageFilter.GaussianBlur(1.1))
    return _png(img)


def _png(img: Image.Image) -> bytes:
    buffer = io.BytesIO()
    img.save(buffer, "PNG")
    return buffer.getvalue()


def _table() -> tuple[bytes, str]:
    rows = [["Thuật toán", "Thời gian"], ["Merge sort", "n log n"], ["Bubble sort", "n mũ 2"]]
    img = Image.new("RGB", (700, 260), "white")
    draw = ImageDraw.Draw(img)
    for r in range(4):
        draw.line((20, 20 + 70 * r, 680, 20 + 70 * r), fill="black", width=2)
    for x in (20, 350, 680):
        draw.line((x, 20, x, 230), fill="black", width=2)
    for r, row in enumerate(rows):
        for c, cell in enumerate(row):
            draw.text((40 + 330 * c, 38 + 70 * r), cell, fill="black", font=_font("arial.ttf", 30))
    return _png(img), "\n".join(" ".join(row) for row in rows)


EDGES = {"Input → Sort", "Sort → Output"}


def _diagram() -> tuple[bytes, str]:
    img = Image.new("RGB", (900, 260), "white")
    draw = ImageDraw.Draw(img)
    names = ["Input", "Sort", "Output"]
    for n, name in enumerate(names):
        x = 40 + 300 * n
        draw.rectangle((x, 80, x + 200, 170), outline="black", width=3)
        draw.text((x + 40, 108), name, fill="black", font=_font("arial.ttf", 32))
        if n < 2:
            draw.line((x + 200, 125, x + 300, 125), fill="black", width=3)
            draw.polygon([(x + 300, 125), (x + 282, 113), (x + 282, 137)], fill="black")
    return _png(img), " ".join(names)


def cases() -> list[tuple[str, bytes, str]]:
    table, table_text = _table()
    diagram, diagram_text = _diagram()
    return [
        ("printed EN", _page(LINES_EN, "arial.ttf", 34), "\n".join(LINES_EN)),
        ("printed VI", _page(LINES_VI, "arial.ttf", 34), "\n".join(LINES_VI)),
        ("small VI", _page(LINES_VI, "arial.ttf", 18), "\n".join(LINES_VI)),
        ("noisy scan VI", _page(LINES_VI, "times.ttf", 32, noise=True), "\n".join(LINES_VI)),
        ("script font EN", _page(LINES_EN, "Inkfree.ttf", 36), "\n".join(LINES_EN)),
        ("script font VI", _page(LINES_VI, "comic.ttf", 32), "\n".join(LINES_VI)),
        ("table VI", table, table_text),
        ("diagram", diagram, diagram_text),
    ]


def cer(truth: str, found: str) -> float:
    """Character error rate on the text without line breaks and table bars."""
    a = " ".join(truth.split())
    b = " ".join(found.replace("|", " ").split())
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        row = [i]
        for j, cb in enumerate(b, 1):
            row.append(min(prev[j] + 1, row[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = row
    return round(prev[-1] / max(1, len(a)), 3)


def run(label: str) -> list[dict]:
    rows = []
    for name, data, truth in cases():
        start = time.perf_counter()
        found = ocr.read(data)
        seconds = round(time.perf_counter() - start, 2)
        edges = None
        if name == "diagram":
            edges = round(len(EDGES & set(found["diagram_lines"])) / len(EDGES), 2)
        rows.append({"engines": label, "case": name, "cer": cer(truth, found["text"]),
                     "edges_found": edges, "seconds": seconds,
                     "type": found["image_type"], "to_ai": bool(found["reasons"]),
                     "reasons": found["reasons"], "diagram": found["diagram_lines"],
                     "text": found["text"][:200]})  # fmt: skip
    return rows


def main() -> None:
    """Run with every engine installed, then with RapidOCR alone (the fallback)."""
    ocr._tried = False
    engines = ocr.available()
    results = run("+".join(engines))
    from rapidocr import RapidOCR

    ocr.use_engines({"rapid": RapidOCR()})
    results += run("rapid")
    OUT.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    for row in results:
        print(f"{row['engines']:<12} {row['case']:<16} CER {row['cer']:<6} {row['seconds']:>5}s "
              f"type={row['type']:<8} to_ai={row['to_ai']} {row['reasons']} "
              f"edges={row['edges_found']} {row['diagram']}")  # fmt: skip


if __name__ == "__main__":
    main()
