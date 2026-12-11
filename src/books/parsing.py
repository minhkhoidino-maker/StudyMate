"""Extract text per page and split it into chunks (LIB-02).

Moved from `src/library/` for Books (v2 WP05, ADR 0020): `src/books/structure.py` reads the same
files as headings, paragraphs, tables and code for A13; the page numbers of both agree."""

import csv
import hashlib
import io
import json
import re
import zipfile
from datetime import date, datetime, time
from pathlib import Path
from xml.etree import ElementTree

from docx import Document
from docx.oxml.ns import qn
from openpyxl import load_workbook
from PIL import Image
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pypdf import PdfReader

from src.models.schemas import CODE_FILE_TYPES, IMAGE_FILE_TYPES

PAGE_CHARS = 3000
MAX_CODE_LINES = 50
MAX_CODE_CHARS = 2200
MIN_IMAGE_BYTES = 100
MIN_IMAGE_WIDTH = 200
MIN_IMAGE_HEIGHT = 150
MAX_IMAGES_PER_PAGE = 3
MAX_IMAGES_PER_FILE = 20


def clean_text(text: str) -> str:
    """Collapse repeated spaces and blank lines (LIB-02)."""
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def ocr_path(path: Path) -> Path:
    """Where the text read from a photo is kept, next to the photo (LIB-13)."""
    return path.with_name(path.name + ".ocr.txt")


def _split_text(text: str) -> list[str]:
    """Cut plain text into "pages" of at most PAGE_CHARS, at the last line break when there is
    one (LIB-02). Every pass consumes text, so it always ends (BUG-01); empty pages are dropped."""
    pages = []
    while text:
        if len(text) <= PAGE_CHARS:
            pages.append(clean_text(text))
            break
        split_idx = text.rfind("\n", 0, PAGE_CHARS)
        if split_idx <= 0:  # no line break, or only one at the very start
            split_idx = PAGE_CHARS
        pages.append(clean_text(text[:split_idx]))
        text = text[split_idx:].lstrip("\n")
    pages = [page for page in pages if page]
    return pages if pages else [""]


def _docx_pages(path: Path) -> list[str]:
    """DOCX text cut at manual page breaks (the text after a break starts the next page), then
    every ~PAGE_CHARS like TXT, since most documents have no breaks at all (LIB-05, BUG-10)."""
    doc = Document(str(path))
    hard_pages: list[str] = []
    lines: list[str] = []
    for para in doc.paragraphs:
        line: list[str] = []
        for node in para._p.iter():
            tag = node.tag.rsplit("}", 1)[-1]
            if tag == "t" and node.text:
                line.append(node.text)
            elif tag == "tab":
                line.append("\t")
            elif tag == "br" and node.get(qn("w:type")) == "page":
                lines.append("".join(line))
                hard_pages.append("\n".join(lines))
                line, lines = [], []
        lines.append("".join(line))
    hard_pages.append("\n".join(lines))
    pages = [page for hard in hard_pages for page in _split_text(hard) if page]
    return pages if pages else [""]


_DRAW = "{urn:oasis:names:tc:opendocument:xmlns:drawing:1.0}"
_TEXT = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
_TABLE = "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}"
_OFFICE = "{urn:oasis:names:tc:opendocument:xmlns:office:1.0}"
MAX_ODP_XML_BYTES = 30_000_000  # content.xml unpacked; a bigger one is refused (zip bomb)
MAX_UNZIPPED_BYTES = 300_000_000  # every zip-based office file, unpacked (zip bomb)
MAX_SHEET_ROWS = 5000
MAX_REPEATED_CELLS = 100  # an .ods-style "repeated" count is only followed this far


def check_zip(path: Path) -> None:
    """Refuse an office file that unpacks to something huge (v2 WP05, R7)."""
    with zipfile.ZipFile(path) as archive:
        if sum(info.file_size for info in archive.infolist()) > MAX_UNZIPPED_BYTES:
            raise ValueError("the file is too large to unpack")


def odf_root(path: Path) -> ElementTree.Element:
    """The parsed content.xml of an OpenDocument file (.odp, .odt)."""
    with zipfile.ZipFile(path) as archive:
        info = archive.getinfo("content.xml")
        if info.file_size > MAX_ODP_XML_BYTES:
            raise ValueError("the document is too large to read")
        return ElementTree.fromstring(archive.read(info))


def odf_text(node: ElementTree.Element) -> str:
    """Text of one OpenDocument paragraph: tabs, line breaks and repeated spaces kept."""
    parts = [node.text or ""]
    for child in node:
        if child.tag == f"{_TEXT}tab":
            parts.append("\t")
        elif child.tag == f"{_TEXT}line-break":
            parts.append("\n")
        elif child.tag == f"{_TEXT}s":
            parts.append(" " * min(int(child.get(f"{_TEXT}c") or 1), 100))
        else:
            parts.append(odf_text(child))
        parts.append(child.tail or "")
    return "".join(parts)


def odf_rows(table: ElementTree.Element) -> list[list[str]]:
    """The cells of one OpenDocument table, row by row."""
    rows = []
    for row in table.iter(f"{_TABLE}table-row"):
        cells: list[str] = []
        for cell in row:
            if cell.tag not in (f"{_TABLE}table-cell", f"{_TABLE}covered-table-cell"):
                continue
            text = "\n".join(odf_text(p) for p in cell.iter(f"{_TEXT}p")).strip()
            repeat = int(cell.get(f"{_TABLE}number-columns-repeated") or 1)
            cells.extend([text] * (min(repeat, MAX_REPEATED_CELLS) if text else 1))
        rows.append(cells)
    return tidy_rows(rows)


def _odt_pages(path: Path) -> list[str]:
    """OpenDocument text: paragraphs, headings and tables in order, cut like DOCX (v2 WP05)."""
    lines: list[str] = []

    def walk(node: ElementTree.Element) -> None:
        for child in node:
            if child.tag in (f"{_TEXT}p", f"{_TEXT}h"):
                lines.append(odf_text(child))
            elif child.tag == f"{_TABLE}table":
                lines.extend("\t".join(row) for row in odf_rows(child))
            else:
                walk(child)

    body = odf_root(path).find(f"{_OFFICE}body/{_OFFICE}text")
    if body is not None:
        walk(body)
    return _split_text("\n".join(lines))


# --- Spreadsheets and notebooks (v2 WP05, Q1 "Special files") ----------------------------------


def tidy_rows(rows: list[list[str]]) -> list[list[str]]:
    """Drop empty rows and the empty columns at the right; every row gets the same width."""
    rows = [row for row in rows if any(cell.strip() for cell in row)]
    width = max((i + 1 for row in rows for i, cell in enumerate(row) if cell.strip()), default=0)
    return [(row + [""] * width)[:width] for row in rows]


def _cell_text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime) and value.time() == time():
        value = value.date()
    if isinstance(value, datetime | date | time):
        return value.isoformat(sep=" ") if isinstance(value, datetime) else value.isoformat()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def csv_rows(text: str) -> list[list[str]]:
    """Rows of a CSV, TSV or ";"-separated export; the separator is the one that gives the most
    columns on the first lines."""
    sample = [line for line in text.splitlines() if line.strip()][:20]

    def columns(delimiter: str) -> float:
        counts = sorted(len(row) for row in csv.reader(sample, delimiter=delimiter))
        return counts[len(counts) // 2] if counts else 0

    delimiter = max(("\t", ";", ",", "|"), key=columns)
    return tidy_rows([list(row) for row in csv.reader(io.StringIO(text), delimiter=delimiter)])


def sheet_tables(path: Path, file_type: str) -> list[tuple[str, list[list[str]]]]:
    """Every non-empty sheet as (name, rows); a CSV is one sheet without a name. A formula that
    was never calculated shows as the formula itself."""
    if file_type == "csv":
        rows = csv_rows(path.read_text(encoding="utf-8", errors="replace"))
        return [("", rows)] if rows else []
    check_zip(path)
    values = load_workbook(path, read_only=True, data_only=True)
    formulas = load_workbook(path, read_only=True, data_only=False)
    tables = []
    try:
        for sheet in values.worksheets:
            rows = []
            pairs = zip(
                sheet.iter_rows(values_only=True, max_row=MAX_SHEET_ROWS + 1),
                formulas[sheet.title].iter_rows(values_only=True, max_row=MAX_SHEET_ROWS + 1),
                strict=False,
            )
            for shown, written in pairs:
                rows.append(
                    [
                        _cell_text(w if v is None else v)
                        for v, w in zip(shown, written, strict=False)
                    ]
                )
            if len(rows) > MAX_SHEET_ROWS:
                raise ValueError(f"a sheet has more than {MAX_SHEET_ROWS} rows")
            rows = tidy_rows(rows)
            if rows:
                tables.append((sheet.title, rows))
    finally:
        values.close()
        formulas.close()
    return tables


def notebook_cells(path: Path) -> tuple[str, list[tuple[str, str]]]:
    """A Jupyter notebook as (language, [(cell type, source)]); outputs are left out."""
    data = json.loads(path.read_text(encoding="utf-8"))
    meta = data.get("metadata") or {}
    language = (meta.get("language_info") or {}).get("name") or (meta.get("kernelspec") or {}).get(
        "language"
    )
    cells = []
    for cell in data.get("cells") or []:
        source = cell.get("source") or ""
        source = "".join(source) if isinstance(source, list) else str(source)
        if source.strip():
            cells.append((str(cell.get("cell_type") or "raw"), source.strip("\n")))
    return str(language or "python"), cells


def _odp_pages(path: Path) -> list[str]:
    """OpenDocument slides (LibreOffice Impress, schema v1.23): one page per `draw:page`, its
    paragraphs and headings in order, speaker notes included like pptx. Standard library only:
    an .odp is a zip whose slides are in content.xml (LIB-02, 2026-11-29 test G7)."""
    with zipfile.ZipFile(path) as archive:
        info = archive.getinfo("content.xml")
        if info.file_size > MAX_ODP_XML_BYTES:
            raise ValueError("the slides are too large to read")
        root = ElementTree.fromstring(archive.read(info))
    pages = []
    for page in root.iter(f"{_DRAW}page"):
        lines = [
            "".join(node.itertext()).strip()
            for node in page.iter()
            if node.tag in (f"{_TEXT}p", f"{_TEXT}h")
        ]
        pages.append(clean_text("\n".join(line for line in lines if line)))
    return pages if pages else [""]


def extract_pages(path: Path, file_type: str) -> list[str]:
    """Return the text of each page; index 0 = page 1 (LIB-02, LIB-05, LIB-13)."""
    if file_type in IMAGE_FILE_TYPES:
        sidecar = ocr_path(path)
        if not sidecar.exists():
            raise FileNotFoundError("the photo has not been read yet")
        return _split_text(sidecar.read_text(encoding="utf-8"))
    if file_type == "pdf":
        reader = PdfReader(str(path))
        pages = []
        for page in reader.pages:
            text = page.extract_text() or ""
            pages.append(clean_text(text))
        return pages if pages else [""]

    elif file_type == "pptx":
        presentation = Presentation(str(path))
        pages = []
        for slide in presentation.slides:
            slide_text = ""
            for shape in slide.shapes:
                if shape.has_text_frame:
                    slide_text += shape.text_frame.text + "\n"
            if slide.has_notes_slide:
                slide_text += slide.notes_slide.notes_text_frame.text + "\n"
            pages.append(clean_text(slide_text))
        return pages if pages else [""]

    elif file_type == "odp":
        return _odp_pages(path)

    elif file_type == "docx":
        return _docx_pages(path)

    elif file_type == "odt":
        return _odt_pages(path)

    elif file_type in ("xlsx", "csv"):  # one page per sheet
        sheets = sheet_tables(path, file_type)
        return [
            "\n".join([name] * bool(name) + ["\t".join(row) for row in rows])
            for name, rows in sheets
        ] or [""]

    elif file_type == "ipynb":
        return _split_code_pages("\n\n".join(source for _, source in notebook_cells(path)[1]))

    elif file_type in ("txt", "md"):
        return _split_text(path.read_text(encoding="utf-8", errors="replace"))

    elif file_type in CODE_FILE_TYPES:
        # LIB-14: code pages keep their leading indentation
        return _split_code_pages(path.read_text(encoding="utf-8", errors="replace"))

    else:
        raise ValueError(f"unsupported file type: {file_type}")


def _code_line_pages(lines: list[str]) -> list[int]:
    """The page (1-based, ~PAGE_CHARS each, cut at line breaks) of every line: one rule for the
    viewer's pages and for the chunks' page numbers (LIB-14)."""
    pages: list[int] = []
    page, cur_len = 1, 0
    for line in lines:
        add_len = len(line) + (1 if cur_len else 0)
        if cur_len and cur_len + add_len > PAGE_CHARS:
            page, cur_len = page + 1, len(line)
        else:
            cur_len += add_len
        pages.append(page)
    return pages


def _split_code_pages(text: str) -> list[str]:
    """Split code into ~PAGE_CHARS pages at line breaks without collapsing indentation."""
    if not text.strip():
        return [""]
    lines = text.splitlines()
    pages: list[list[str]] = []
    for line, page in zip(lines, _code_line_pages(lines), strict=True):
        if page > len(pages):
            pages.append([])
        pages[page - 1].append(line)
    return ["\n".join(page) for page in pages] or [""]


def chunk_code(text: str) -> list[tuple[str, int, int, int]]:
    """Split code into line-aligned chunks: [(text, line_start, line_end, page)] (LIB-14).
    A single line longer than MAX_CODE_CHARS is cut into several chunks with the same line."""
    lines = text.splitlines()
    if not any(line.strip() for line in lines):
        return []
    line_page = _code_line_pages(lines)
    blocks: list[tuple[int, int]] = []
    block_start: int | None = None
    prev_blank = True
    prev_decorator = False
    for idx, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not stripped:
            prev_blank = True
            continue
        is_top_level = not line[0].isspace()
        starts_block = (
            block_start is None
            or (is_top_level and prev_blank and not prev_decorator)
            or (
                is_top_level
                and not prev_decorator
                and re.match(r"^(def |class |async def )", stripped) is not None
            )
        )
        if starts_block and block_start is not None:
            end = idx - 1
            while end >= block_start and not lines[end - 1].strip():
                end -= 1
            if end >= block_start:
                blocks.append((block_start, end))
            block_start = idx
        elif block_start is None:
            block_start = idx
        prev_blank = False
        prev_decorator = is_top_level and stripped.startswith("@")
    if block_start is not None:
        end = len(lines)
        while end >= block_start and not lines[end - 1].strip():
            end -= 1
        if end >= block_start:
            blocks.append((block_start, end))

    # Subdivide any oversized single block by internal blank lines or MAX_CODE_LINES
    sized_blocks: list[tuple[int, int]] = []
    for bs, be in blocks:
        if (be - bs + 1) <= MAX_CODE_LINES and len("\n".join(lines[bs - 1 : be])) <= MAX_CODE_CHARS:
            sized_blocks.append((bs, be))
            continue
        cur_s = bs
        while cur_s <= be:
            cur_e = min(cur_s + MAX_CODE_LINES - 1, be)
            while cur_e > cur_s and len("\n".join(lines[cur_s - 1 : cur_e])) > MAX_CODE_CHARS:
                cur_e -= 1
            s_trim, e_trim = cur_s, cur_e
            while s_trim <= e_trim and not lines[s_trim - 1].strip():
                s_trim += 1
            while e_trim >= s_trim and not lines[e_trim - 1].strip():
                e_trim -= 1
            if e_trim >= s_trim:
                sized_blocks.append((s_trim, e_trim))
            cur_s = cur_e + 1

    # Pack consecutive blocks up to MAX_CODE_LINES and MAX_CODE_CHARS
    chunks: list[tuple[str, int, int, int]] = []
    pack_s: int | None = None
    pack_e: int | None = None

    def flush() -> None:
        nonlocal pack_s, pack_e
        if pack_s is not None and pack_e is not None:
            chunk_body = "\n".join(lines[pack_s - 1 : pack_e]).strip()
            if chunk_body:
                chunks.append((chunk_body, pack_s, pack_e, line_page[pack_s - 1]))
        pack_s = pack_e = None

    for bs, be in sized_blocks:
        if bs == be and len(lines[bs - 1]) > MAX_CODE_CHARS:
            flush()
            long_line = lines[bs - 1]
            for start in range(0, len(long_line), MAX_CODE_CHARS):
                piece = long_line[start : start + MAX_CODE_CHARS].strip()
                if piece:
                    chunks.append((piece, bs, bs, line_page[bs - 1]))
            continue
        if pack_s is None:
            pack_s, pack_e = bs, be
            continue
        cand_lines = be - pack_s + 1
        cand_text = "\n".join(lines[pack_s - 1 : be])
        if cand_lines <= MAX_CODE_LINES and len(cand_text) <= MAX_CODE_CHARS:
            pack_e = be
        else:
            flush()
            pack_s, pack_e = bs, be
    flush()
    return chunks


def _usable_image(blob: bytes) -> str | None:
    """Return mime type if blob is a PNG/JPEG/WEBP of at least 200x150 px, else None."""
    if not blob or len(blob) < MIN_IMAGE_BYTES:
        return None
    try:
        with Image.open(io.BytesIO(blob)) as im:
            w, h = im.size
            fmt = (im.format or "").upper()
    except Exception:
        return None
    if w < MIN_IMAGE_WIDTH or h < MIN_IMAGE_HEIGHT:
        return None
    mimes = {
        "PNG": "image/png",
        "JPEG": "image/jpeg",
        "JPG": "image/jpeg",
        "WEBP": "image/webp",
    }
    return mimes.get(fmt)


def extract_page_images(path: Path, file_type: str) -> list[tuple[int, bytes, str]]:
    """Extract embedded diagrams/pictures as (page_no, bytes, mime), deduped & capped (LIB-15).
    The caps are applied while iterating, and one unreadable image is skipped, not fatal."""
    seen_hashes: set[str] = set()
    per_page: dict[int, int] = {}
    out: list[tuple[int, bytes, str]] = []

    def file_full() -> bool:
        return len(out) >= MAX_IMAGES_PER_FILE

    def page_full(page_no: int) -> bool:
        return per_page.get(page_no, 0) >= MAX_IMAGES_PER_PAGE

    def take(page_no: int, blob: bytes) -> None:
        mime = _usable_image(blob)
        if mime is None:
            return
        digest = hashlib.sha256(blob).hexdigest()
        if digest in seen_hashes:
            return
        seen_hashes.add(digest)
        per_page[page_no] = per_page.get(page_no, 0) + 1
        out.append((page_no, blob, mime))

    if file_type == "pptx":
        pres = Presentation(str(path))
        for page_no, slide in enumerate(pres.slides, start=1):
            for shape in slide.shapes:
                if file_full():
                    return out
                if page_full(page_no):
                    break
                try:
                    if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
                        take(page_no, shape.image.blob)
                except Exception:
                    continue
    elif file_type == "pdf":
        reader = PdfReader(str(path))
        for page_no, page in enumerate(reader.pages, start=1):
            if file_full():
                break
            try:
                images = page.images
                count = len(images)
            except Exception:
                continue
            for index in range(count):
                if file_full() or page_full(page_no):
                    break
                try:
                    take(page_no, images[index].data)
                except Exception:
                    continue
    elif file_type == "docx":
        doc = Document(str(path))
        for rel in doc.part.rels.values():
            if file_full():
                break
            if "image" in rel.reltype:
                try:
                    take(1, rel.target_part.blob)
                except Exception:
                    continue
    return out


def chunk_text(text: str, size: int, overlap: int) -> list[str]:
    """Split one page into chunks of at most `size` chars overlapping by `overlap` (LIB-02)."""
    text = text.strip()
    if not text:
        return []
    if len(text) <= size:
        return [text]
    chunks = []
    start = 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            # Find the last whitespace in the middle of the chunk
            split_idx = max(text.rfind(c, start + size // 2, end) for c in (" ", "\n"))
            if split_idx != -1:
                end = split_idx
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end == len(text):
            break
        start = _word_start(text, max(end - overlap, start + 1), end)
    return chunks


def _word_start(text: str, pos: int, limit: int) -> int:
    """Move a chunk start forward to the beginning of a word, so the overlap never begins in the
    middle of one ("ase and recursive case"); keep pos when no space comes before `limit`."""
    if pos == 0 or text[pos - 1].isspace():
        return pos
    spaces = [i for i in (text.find(" ", pos, limit), text.find("\n", pos, limit)) if i != -1]
    return min(spaces) + 1 if spaces else pos
