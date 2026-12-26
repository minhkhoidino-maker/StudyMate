"""A13 steps 1 and 2: read a file as headings, paragraphs, tables, code and pictures, in reading
order (v2 WP05). Spec: docs/v2/04 Algorithms/A13 File to Book conversion.md.

A file's own headings come first (DOCX/ODT styles, slide titles, Markdown `#`, the PDF outline);
a PDF without them gets its levels from font sizes, and plain text from numbering ("Chương 2",
"1.3 …"). `tree_confidence` says which of these was used. Page numbers are the ones of
`src/books/parsing.py`, so a citation opens the right page in the viewer.
"""

import io
import re
import zipfile
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree

from docx import Document
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph
from PIL import Image, ImageStat
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pypdf import PdfReader

from src.books.parsing import (
    MAX_IMAGES_PER_FILE,
    _usable_image,
    check_zip,
    clean_text,
    extract_page_images,
    extract_pages,
    notebook_cells,
    odf_root,
    odf_rows,
    odf_text,
    sheet_tables,
    tidy_rows,
)
from src.models.schemas import CODE_FILE_TYPES, FileBlock, FileStructure

Picture = tuple[int, bytes, str]  # page, bytes, mime type

# How sure each way of finding headings is (A13 "Confidence": native outline = 1).
NATIVE = 1.0
SOME_TITLES = 0.7
FONT_SIZES = 0.7
NUMBERING = 0.55
BOLD_LINES = 0.5
NO_HEADINGS = 0.3

HEADING_SIZE = 1.08  # a heading is at least this much larger than the body text
HEADING_CHARS = 0.02  # … and its size covers 2 % of the characters, or at least 2 headings
MAX_HEADING_WORDS = 20
MAX_HEADING_SHARE = 0.4  # more large text than this is not headings
MIN_PICTURE_CONTRAST = 6.0  # grey spread below this: a blank or one-colour picture
HEADER_SHARE = 0.5  # a top or bottom line on more than half of the pages is a running header
EDGE_LINES = 2

CODE_LANGUAGES = {
    "py": "python", "js": "javascript", "ts": "typescript", "jsx": "jsx", "tsx": "tsx",
    "java": "java", "c": "c", "h": "c", "cpp": "cpp", "hpp": "cpp", "cs": "csharp", "go": "go",
    "rs": "rust", "kt": "kotlin", "php": "php", "rb": "ruby", "sql": "sql", "sh": "bash",
}  # fmt: skip

_CHAPTER = re.compile(
    r"^(chương|phần|bài|chapter|part|unit|lesson|lecture|module|week|tuần|buổi)\s+"
    r"(\d{1,3}|[ivxlc]{1,6})\b(?!\s*(,|và|and|or|hoặc)\b)",
    re.IGNORECASE,
)
_ROMAN = re.compile(r"^[IVX]{1,5}\.\s+\S")
_DECIMAL = re.compile(r"^(\d{1,2}(?:\.\d{1,2}){1,3})\.?\s+[^\W\d_]")
_BULLET = re.compile(r"^\s*[•●▪■◦‣∙·➢➤✓]\s*")
# Bullets of symbol fonts come out of a PDF as glyph names: "/square6 Object"
_GLYPH = re.compile(
    r"^\s*(/(square|head|arrow|circle|bullet|check|diamond|triangle|star)\d*"
    r"(right|left|up|down)?\d*\s*)+"
)
# … and inside a line, after a word or an earlier bullet: "Practice: /square6 /square6Practice:"
_GLYPH_INSIDE = re.compile(
    r"(?<=\s)/(square|head|arrow|circle|bullet|check|diamond|triangle|star)\d*"
    r"(right|left|up|down)?\d*\s*"
)
_REPEATED = re.compile(r"(?<!\S)(\S.*?)\s+\1(?!\S)")  # "Object and Class Object and Class"
DOUBLED_SHARE = 0.3
DOUBLED_RUN = 8  # shadow text repeats runs of up to this many words: "int int a, b; a, b;"
DOUBLED_SHRINK = 0.7  # a line is doubled when undoubling leaves at most 70 % of it
_HYPHEN = "\x01"  # a hyphen at the edge of a word, while runs are compared

# Slide decks exported to PDF (one or two slides a page): every slide has a title in one size
SLIDE_PAGES = 0.6  # the largest text of this share of the pages has the same size
SLIDE_TITLES_PER_PAGE = 3  # more title-size lines than this a page is no slide deck
_CONTINUED = re.compile(
    r"\s*[(\[]?\s*(tt|tiếp|tiếp theo|cont\.?|continued|cont'd)\s*[)\]]?\s*[.:]?\s*$", re.IGNORECASE
)
_NUMBERED_TITLE = re.compile(r"^\s*(\d{1,2}|[IVX]{1,5})[.)]\s+\S")  # "3. HOẠT ĐỘNG KINH TẾ"
_PAGE_MARK = re.compile(r"\d+")
# "Câu 1", "Question 2", "Đáp án": part of an exercise, never a heading (A13 Q&A pattern)
QUESTION_START = re.compile(
    r"^\W*(câu(\s+hỏi)?|question|q|hỏi)\s*(\d{1,3}|(?=[:.]))\s*(?=[.:)\-–—]|\s|$)", re.IGNORECASE
)


def _bullets(text: str) -> str:
    """Bullet characters become Markdown list items."""
    return "\n".join(_BULLET.sub("- ", line) for line in text.splitlines())


def collapse_runs(line: str) -> str:
    """Every run of 1–8 words said twice in a row is said once: shadow text interleaves its two
    copies piece by piece ("int int a, b; a, b;" → "int a, b;"). A hyphen the copies split
    ("Re Re- -definable") is joined again."""
    words: list[str] = []
    for word in line.split():
        if (cut := re.fullmatch(r"(.*\w)-", word)) is not None:
            words += [cut[1], _HYPHEN]
        elif (cut := re.fullmatch(r"-(\w.*)", word)) is not None:
            words += [_HYPHEN, cut[1]]
        else:
            words.append(word)
    out: list[str] = []
    i = 0
    while i < len(words):
        for k in range(1, DOUBLED_RUN + 1):
            if i + 2 * k <= len(words) and words[i : i + k] == words[i + k : i + 2 * k]:
                out += words[i : i + k]
                i += 2 * k
                break
        else:
            out.append(words[i])
            i += 1
    return " ".join(out).replace(f" {_HYPHEN} ", "-").replace(_HYPHEN, "-")


def _doubled(line: str) -> bool:
    return bool(_REPEATED.fullmatch(line.strip())) or (
        len(collapse_runs(line)) <= len(line.strip()) * DOUBLED_SHRINK
    )


def undouble(pages: list[list[tuple[str, float, bool]]]) -> list[list[tuple[str, float, bool]]]:
    """Some slide exports print every bold text twice ("Class Class"), or all text with a shadow
    copy mixed into it ("Operator on Operator on int int"). When at least 30 % of a PDF's lines
    of two words or more are like that, the second copy goes; never in a file that is not."""
    lines = [text for page in pages for text, _, _ in page if len(text.split()) > 1]
    doubled = sum(_doubled(line) for line in lines)
    if not lines or doubled < len(lines) * DOUBLED_SHARE:
        return pages
    return [[(collapse_runs(text), size, b) for text, size, b in page] for page in pages]


def _heading(text: str, level: int, page: int = 1) -> FileBlock:
    return FileBlock(kind="heading", text=" ".join(text.split()), level=max(1, level), page=page)


def _paragraph(text: str, page: int = 1) -> FileBlock:
    return FileBlock(kind="paragraph", text=_bullets(text).strip("\n"), page=page)


def _table(rows: list[list[str]], page: int = 1) -> FileBlock:
    rows = tidy_rows([[" ".join(cell.split()) for cell in row] for row in rows])
    return FileBlock(
        kind="table", rows=rows, text="\n".join("\t".join(row) for row in rows), page=page
    )


# --- Headings without styles (pure) ------------------------------------------------------------


def numbered_level(line: str) -> int:
    """The level a line's numbering gives it ("Chương 2" 1, "1.3 …" 2), 0 when it is no heading."""
    line = line.strip().strip("*_").strip()
    if not line or len(line.split()) > MAX_HEADING_WORDS or QUESTION_START.match(line):
        return 0
    if _CHAPTER.match(line):
        return 1
    if line[-1] in ".;,":
        return 0
    if _ROMAN.match(line):
        return 1
    decimal = _DECIMAL.match(line)
    return decimal.group(1).count(".") + 1 if decimal else 0


def heading_sizes(lines: list[tuple[str, float]]) -> tuple[float, list[float]]:
    """Body size and the heading sizes, largest first, from (text, font size) lines: the body is
    the size with the most characters; a larger size is a level when it covers 2 % of the
    characters or at least two headings, so one big decorative line is not a level (A13)."""
    chars: Counter[float] = Counter()
    short: Counter[float] = Counter()
    for text, size in lines:
        count = len(re.sub(r"\s", "", text))
        if count and size > 0:
            chars[size] += count
            short[size] += len(text.split()) <= MAX_HEADING_WORDS and any(c.isalpha() for c in text)
    if not chars:
        return 0, []
    body = chars.most_common(1)[0][0]
    total = sum(chars.values())
    sizes = [
        size
        for size, count in chars.items()
        if size >= body * HEADING_SIZE
        and short[size]
        and (count >= total * HEADING_CHARS or short[size] >= 2)
    ]
    if sum(chars[size] for size in sizes) > total * MAX_HEADING_SHARE:
        return body, []
    return body, sorted(sizes, reverse=True)


def _long(line: str) -> bool:
    return len(line.split()) >= 4


def header_mark(line: str) -> str:
    """A line with its numbers as "#", spaces around them ignored ("2Object", "10 Object")."""
    mark = _PAGE_MARK.sub("#", line.strip())
    return re.sub(r"#(?=[^\W\d_])", "# ", re.sub(r"(?<=[^\W\d_])#", " #", mark))


def running_headers(pages: list[list[str]]) -> set[str]:
    """Lines found on more than half of the pages, digits ignored ("Trang 3/20"): the top and
    bottom ones, and longer ones anywhere (PDF text is not always in reading order)."""
    if len(pages) < 3:
        return set()
    seen: Counter[str] = Counter()
    for lines in pages:
        edges = [*lines[:EDGE_LINES], *lines[-EDGE_LINES:], *(x for x in lines if _long(x))]
        seen.update({header_mark(line) for line in edges if line.strip()})
    return {line for line, count in seen.items() if count > len(pages) * HEADER_SHARE}


_LIST_ITEM = re.compile(r"\s*(-|\d{1,2}[.)])\s")


def merge_paragraphs(blocks: list[FileBlock], gap: str = "\n") -> list[FileBlock]:
    """Neighbouring pieces of text on the same page become one block. `gap` goes between them:
    a line break for lines, a blank line for whole paragraphs (list items stay together)."""
    merged: list[FileBlock] = []
    for block in blocks:
        last = merged[-1] if merged else None
        if block.kind == "paragraph":
            if not block.text.strip():
                continue
            if last is not None and last.kind == "paragraph" and last.page == block.page:
                listed = _LIST_ITEM.match(block.text) and _LIST_ITEM.match(
                    last.text.rsplit("\n", 1)[-1]
                )
                last.text += ("\n" if listed else gap) + block.text
                continue
        elif block.kind in ("heading", "code") and not block.text.strip():
            continue
        merged.append(block)
    return merged


# --- PDF ---------------------------------------------------------------------------------------


def _reading_place(rotation: int, x: float, y: float) -> float:
    """How far down the page a point is read, for a page turned by `rotation` degrees."""
    return {90: x, 180: y, 270: -x}.get(rotation % 360, -y)


def _sized_lines(page: object) -> list[tuple[str, float, bool, float | None]]:
    """(line, font size, bold, place) of one PDF page, in the order pypdf reads it; `place` says
    how far down the page the line starts. When the pieces do not add up to the page's text, the
    sizes and places are dropped rather than any text."""
    parts: list[tuple[str, float, bool, float]] = []
    rotation = int(getattr(page, "rotation", 0) or 0)

    def visit(text: str, cm: list, tm: list, font: dict | None, size: float) -> None:
        if not text:
            return
        scale = (tm[2] ** 2 + tm[3] ** 2) ** 0.5 * (cm[2] ** 2 + cm[3] ** 2) ** 0.5
        name = str((font or {}).get("/BaseFont", "")).lower()
        x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
        y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
        parts.append(
            (
                text,
                round(float(size or 0) * (scale or 1) * 2) / 2,
                "bold" in name,
                _reading_place(rotation, float(x), float(y)),
            )
        )

    whole = page.extract_text(visitor_text=visit) or ""  # type: ignore[attr-defined]
    joined = "".join(part[0] for part in parts)
    if "".join(joined.split()) != "".join(whole.split()):
        return [(line, 0, False, None) for line in whole.splitlines()]
    lines: list[tuple[str, float, bool, float | None]] = []
    text, sizes, bold, place = "", Counter(), 0, None

    def flush() -> None:
        nonlocal text, sizes, bold, place
        total = sum(sizes.values())
        size = sizes.most_common(1)[0][0] if sizes else 0
        lines.append((text, size, bool(total) and bold == total, place))
        text, sizes, bold, place = "", Counter(), 0, None

    for part, size, is_bold, where in parts:
        for i, piece in enumerate(part.split("\n")):
            if i:
                flush()
            text += piece
            count = len("".join(piece.split()))
            if count:
                sizes[size] += count
                bold += count * is_bold
                if place is None and i == 0:
                    place = where
    if text:
        flush()
    return lines


def _outline_titles(reader: PdfReader) -> dict[tuple[int, str], int]:
    """The PDF's own bookmarks as {(page, folded title): level}; {} when there are none."""
    found: dict[tuple[int, str], int] = {}

    def walk(items: list, level: int) -> None:
        for item in items:
            if isinstance(item, list):
                walk(item, level + 1)
                continue
            try:
                number = reader.get_destination_page_number(item)
                if number is not None:
                    found[(number + 1, _fold(str(item.title)))] = level
            except Exception:  # noqa: BLE001 - one broken bookmark is skipped
                continue

    try:
        walk(reader.outline, 1)
    except Exception:  # noqa: BLE001 - a broken outline is the same as none
        return {}
    return found


def _fold(text: str) -> str:
    return "".join(c for c in text.lower() if c.isalnum())


def _no_glyphs(text: str) -> str:
    return _GLYPH_INSIDE.sub("", _GLYPH.sub("", text))


def slide_title_size(pages: list[list[tuple[str, float]]], sizes: list[float]) -> float | None:
    """The size of the slide titles when the PDF is a slide deck, else None: the largest text of
    most pages (at least 3) has one heading size, and few lines a page have it (A13, slides)."""
    if len(pages) < 3:
        return None
    largest = Counter(
        max(size for _, size in lines) for lines in pages if any(size > 0 for _, size in lines)
    )
    if not largest:
        return None
    size, count = largest.most_common(1)[0]
    if size not in sizes or count < len(pages) * SLIDE_PAGES:
        return None
    titles = sum(1 for lines in pages for _, line_size in lines if line_size == size)
    return size if titles <= len(pages) * SLIDE_TITLES_PER_PAGE else None


def titles_first(places: list[float | None], is_title: list[bool]) -> list[int]:
    """Reading order of one page: a slide title that was drawn after text lying below it moves up
    in front of that text; everything else keeps pypdf's order (columns of code stay intact)."""
    order: list[int] = []
    for i in range(len(places)):
        at = len(order)
        if is_title[i] and places[i] is not None:
            while at > 0:
                j = order[at - 1]
                if is_title[j] or places[j] is None or places[j] <= places[i]:
                    break
                at -= 1
        order.insert(at, i)
    return order


def drop_repeated_slides(
    blocks: list[FileBlock], headers: set[str] = frozenset()
) -> list[FileBlock]:
    """A slide shown again word for word ("Contents" before every part) is kept once; running
    headers and footers (`headers`, as `header_mark` gives them) do not count."""
    out: list[FileBlock] = []
    seen: set[str] = set()
    i = 0
    while i < len(blocks):
        end = i + 1
        while end < len(blocks) and blocks[end].kind != "heading":
            end += 1
        part = blocks[i:end]
        key = "|".join(
            _fold(line)
            for block in part
            for line in block.text.split("\n")
            if header_mark(line) not in headers
        )
        if blocks[i].kind == "heading" and len(part) > 1 and key in seen:
            i = end
            continue
        seen.add(key)
        out.extend(part)
        i = end
    return out


def join_continued(blocks: list[FileBlock]) -> list[FileBlock]:
    """Slides that go on under the same title ("1. KINH TẾ HỌC" on four slides, "… (tt)") are one
    section: the repeated heading goes, its text stays."""
    out: list[FileBlock] = []
    last: dict[int, str] = {}
    for block in blocks:
        if block.kind == "heading":
            key = _fold(_CONTINUED.sub("", block.text))
            if last.get(block.level) == key:
                continue
            last = {level: text for level, text in last.items() if level < block.level}
            last[block.level] = key
        out.append(block)
    return out


def pdf_blocks(
    pages: list[list[tuple]], outline: dict[tuple[int, str], int]
) -> tuple[list[FileBlock], float]:
    """Blocks and tree confidence from the sized lines of every page (pure, A13 step 2). A line is
    (text, size, bold) or (text, size, bold, place down the page)."""
    pages = [[line for line in lines if line[0].strip()] for lines in pages]
    places = [[line[3] if len(line) > 3 else None for line in lines] for lines in pages]
    pages = undouble(
        [[(_no_glyphs(clean_text(line[0])), line[1], line[2]) for line in lines] for lines in pages]
    )
    headers = running_headers([[text for text, _, _ in lines] for lines in pages])
    shown: set[str] = set()
    kept: list[list[tuple[str, float, bool, bool, float | None]]] = []
    for lines, where in zip(pages, places, strict=True):
        kept.append([])
        for i, (text, size, bold) in enumerate(lines):
            mark = header_mark(text)
            at_edge = i < EDGE_LINES or i >= len(lines) - EDGE_LINES
            is_header = mark in headers and (at_edge or _long(text))
            if is_header and mark in shown:
                continue  # a running header is kept once
            if is_header:
                shown.add(mark)
            if text.strip():
                kept[-1].append((text, size, bold, is_header, where[i]))
    flat = [(line[0], line[1]) for lines in kept for line in lines if not line[3]]
    body, sizes = heading_sizes(flat)
    level_of = {size: i + 1 for i, size in enumerate(sizes)}
    matched = sum(
        (page_no, _fold(line[0])) in outline
        for page_no, lines in enumerate(kept, start=1)
        for line in lines
    )
    numbered = [numbered_level(text) for text, _ in flat]
    if matched >= 2:
        how, confidence = "outline", NATIVE
    elif level_of:
        how, confidence = "size", FONT_SIZES
    elif sum(map(bool, numbered)) >= 2:
        how, confidence = "number", NUMBERING
    else:
        how, confidence = "bold", BOLD_LINES
    slides = None
    if how == "size":
        slides = slide_title_size(
            [[(line[0], line[1]) for line in lines if not line[3]] for lines in kept], sizes
        )
    if slides is not None:  # only slide titles are headings; bullets of any size are text
        level_of = {size: i + 1 for i, size in enumerate(s for s in sizes if s >= slides)}
    sub_level = len(level_of) + 1  # "2.1. …" inside a slide

    def level(page_no: int, text: str, size: float, bold: bool) -> int:
        if len(text.split()) > MAX_HEADING_WORDS or QUESTION_START.match(text):
            return 0
        if not any(c.isalpha() for c in text):
            return 0
        if how == "outline":
            return outline.get((page_no, _fold(text)), 0)
        if how == "size":
            if slides is not None and size not in level_of and numbered_level(text) >= 2:
                return sub_level
            return level_of.get(size, 0)
        if how == "number":
            return numbered_level(text)
        return int(bold and len(text.split()) <= 12 and text[-1] not in ".;,")

    blocks: list[FileBlock] = []
    for page_no, lines in enumerate(kept, start=1):
        if slides is not None:
            is_title = [not line[3] and line[1] in level_of for line in lines]
            lines = [lines[i] for i in titles_first([line[4] for line in lines], is_title)]
        previous = None
        for text, size, bold, is_header, _ in lines:
            found = 0 if is_header else level(page_no, text, size, bold)
            last = blocks[-1] if blocks else None
            wrapped = (  # a long title set on two lines
                how == "size"
                and found
                and previous == (found, size)
                and last is not None
                and len(last.text.split()) + len(text.split()) <= MAX_HEADING_WORDS
                and not numbered_level(text)
                and not _NUMBERED_TITLE.match(text)  # "2. …" and "3. …": two titles, not one
            )
            if wrapped and last.text == text:
                pass  # a title printed twice, once a line (shadow text)
            elif wrapped:
                last.text = f"{last.text} {text}"
            elif found:
                blocks.append(_heading(text, found, page_no))
            else:
                blocks.append(_paragraph(text, page_no))
            previous = (found, size)
    if not any(block.kind == "heading" for block in blocks):
        confidence = NO_HEADINGS
    blocks = merge_paragraphs(blocks)
    if slides is not None:
        blocks = join_continued(drop_repeated_slides(blocks, headers))
    return blocks, confidence


# --- Plain text and Markdown -------------------------------------------------------------------

_MD_HEADING = re.compile(r"^ {0,3}(#{1,6})\s+(.+?)\s*#*\s*$")
_FENCE = re.compile(r"^ {0,3}(```+|~~~+)\s*([\w+#-]*)")
_TABLE_ROW = re.compile(r"^\s*\|.*\|\s*$")
_TABLE_RULE = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")


def _table_cells(line: str) -> list[str]:
    cells = re.split(r"(?<!\\)\|", line.strip().strip("|"))
    return [cell.strip().replace("\\|", "|") for cell in cells]


def markdown_blocks(text: str, page: int = 1) -> list[FileBlock]:
    """Markdown as blocks: `#` headings, fenced code, tables, and everything else unchanged."""
    blocks: list[FileBlock] = []
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        fence = _FENCE.match(line)
        heading = _MD_HEADING.match(line)
        if fence:
            end = i + 1
            while end < len(lines) and not lines[end].strip().startswith(fence.group(1)):
                end += 1
            code = "\n".join(lines[i + 1 : end])
            blocks.append(FileBlock(kind="code", text=code, lang=fence.group(2), page=page))
            i = end + 1
            continue
        if heading and not QUESTION_START.match(heading.group(2)):
            blocks.append(_heading(heading.group(2), len(heading.group(1)), page))
        elif (
            _TABLE_ROW.match(line) and i + 1 < len(lines) and _TABLE_RULE.match(lines[i + 1] or "")
        ):
            end = i + 2
            while end < len(lines) and _TABLE_ROW.match(lines[end]):
                end += 1
            rows = [_table_cells(row) for j, row in enumerate(lines[i:end]) if j != 1]
            blocks.append(_table(rows, page))
            i = end
            continue
        else:
            blocks.append(_paragraph(heading.group(2) if heading else line, page))
            if not line.strip() and blocks[-1].text == "":
                blocks.pop()
                if blocks and blocks[-1].kind == "paragraph":
                    blocks[-1].text += "\n"  # keep the blank line between paragraphs
        i += 1
    merged = merge_paragraphs(blocks)
    for block in merged:
        if block.kind == "paragraph":
            block.text = block.text.strip("\n")
    return merged


def text_blocks(text: str) -> tuple[list[FileBlock], float]:
    """Plain text: `#` headings if someone typed them, else numbering, else none (pure)."""
    blocks = markdown_blocks(text)
    if any(block.kind == "heading" for block in blocks):
        return blocks, SOME_TITLES
    out: list[FileBlock] = []
    for block in blocks:
        if block.kind != "paragraph":
            out.append(block)
            continue
        for line in block.text.split("\n"):
            level = numbered_level(line)
            if level:
                out.append(_heading(line, level, block.page))
            elif not line.strip() and out and out[-1].kind == "paragraph":
                out[-1].text += "\n"
            else:
                out.append(FileBlock(kind="paragraph", text=line, page=block.page))
    found = sum(block.kind == "heading" for block in out)
    if found < 2:  # one numbered line is not an outline
        return blocks, NO_HEADINGS
    return merge_paragraphs(out), NUMBERING


# --- Office documents --------------------------------------------------------------------------


def _docx_text(paragraph: Paragraph) -> str:
    parts = []
    for node in paragraph._p.iter():
        tag = node.tag.rsplit("}", 1)[-1]
        if tag == "t" and node.text:
            parts.append(node.text)
        elif tag == "tab" and node.getparent().tag == qn("w:r"):
            parts.append("\t")
        elif tag == "br" and node.get(qn("w:type")) != "page":
            parts.append("\n")
    return "".join(parts)


def _docx_level(paragraph: Paragraph) -> int:
    """Heading level from the paragraph's style ("Heading 2", "Title") or outline level."""
    style = paragraph.style
    while style is not None:
        name = (style.name or "").lower()
        if name.startswith("heading"):
            digits = re.findall(r"\d", name)
            return int(digits[0]) if digits else 1
        if name == "title":
            return 1
        outline = style.element.find(f"{qn('w:pPr')}/{qn('w:outlineLvl')}")
        if outline is not None and int(outline.get(qn("w:val"))) < 9:
            return int(outline.get(qn("w:val"))) + 1
        style = style.base_style
    return 0


def _docx_structure(path: Path) -> tuple[list[FileBlock], float, list[Picture]]:
    document = Document(str(path))
    blocks: list[FileBlock] = []
    pictures: list[Picture] = []
    seen: set[str] = set()
    bold: list[int] = []
    for item in document.iter_inner_content():
        if isinstance(item, Table):
            rows = [[cell.text for cell in _unmerged(row.cells)] for row in item.rows]
            blocks.append(_table(rows))
            continue
        text = _docx_text(item)
        level = _docx_level(item)
        if text.strip():
            if level and not QUESTION_START.match(text):
                blocks.append(_heading(text, level))
            else:
                listed = item._p.find(f"{qn('w:pPr')}/{qn('w:numPr')}") is not None or (
                    (item.style.name or "").lower().startswith("list")
                )
                runs = [run for run in item.runs if run.text.strip()]
                if runs and all(run.bold for run in runs) and not listed:
                    bold.append(len(blocks))
                blocks.append(FileBlock(kind="paragraph", text=f"{'- ' * listed}{text.strip()}"))
        for blip in item._p.iter(qn("a:blip")):
            relation = blip.get(qn("r:embed"))
            if relation in seen or relation not in document.part.rels:
                continue
            seen.add(relation)
            _take_picture(blocks, pictures, 1, document.part.rels[relation])
    confidence = NATIVE
    if not any(block.kind == "heading" for block in blocks):
        blocks, confidence = _guess_headings(blocks, bold)
    return blocks, confidence, pictures


def _unmerged(cells: tuple) -> list:
    """A merged cell comes back once per column it covers: keep the first one."""
    return [cell for i, cell in enumerate(cells) if i == 0 or cell._tc is not cells[i - 1]._tc]


def _take_picture(
    blocks: list[FileBlock], pictures: list[Picture], page: int, relation: object
) -> None:
    if len(pictures) >= MAX_IMAGES_PER_FILE:
        return
    try:
        blob = relation.target_part.blob  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001 - a linked or broken picture is skipped
        return
    mime = _usable_image(blob)
    if mime is not None:
        blocks.append(FileBlock(kind="image", image=len(pictures), page=page))
        pictures.append((page, blob, mime))


def _guess_headings(blocks: list[FileBlock], bold: list[int]) -> tuple[list[FileBlock], float]:
    """A document without heading styles: numbering, else short lines all in bold (A13)."""
    levels = {
        i: level
        for i, block in enumerate(blocks)
        if block.kind == "paragraph" and (level := numbered_level(block.text))
    }
    confidence = NUMBERING
    if len(levels) < 2:
        confidence = BOLD_LINES
        levels = {
            i: 1
            for i in bold
            if len(blocks[i].text.split()) <= 12
            and blocks[i].text[-1] not in ".;,"
            and not QUESTION_START.match(blocks[i].text)
        }
    if len(levels) < 2:
        return blocks, NO_HEADINGS
    return [
        _heading(block.text, levels[i], block.page) if i in levels else block
        for i, block in enumerate(blocks)
    ], confidence


def _pptx_structure(path: Path) -> tuple[list[FileBlock], float, list[Picture]]:
    blocks: list[FileBlock] = []
    pictures: list[Picture] = []
    titled = 0
    slides = list(Presentation(str(path)).slides)
    images = extract_page_images(path, "pptx")
    for page, slide in enumerate(slides, start=1):
        title = slide.shapes.title
        section = "section" in (slide.slide_layout.name or "").lower()
        name = title.text_frame.text.strip() if title is not None else ""
        if name:
            titled += 1
            if QUESTION_START.match(name):
                blocks.append(_paragraph(name, page))
            else:
                blocks.append(_heading(name, 1 if section else 2, page))

        def read(shapes: object, page: int = page, title: object = title) -> None:
            for shape in shapes:  # type: ignore[attr-defined]
                if title is not None and shape.shape_id == title.shape_id:
                    continue
                if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
                    read(shape.shapes)
                elif getattr(shape, "has_table", False) and shape.has_table:
                    rows = [[cell.text for cell in row.cells] for row in shape.table.rows]
                    blocks.append(_table(rows, page))
                elif shape.has_text_frame and shape.text_frame.text.strip():
                    blocks.append(_paragraph(_slide_text(shape.text_frame), page))

        read(slide.shapes)
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame is not None:
            notes = slide.notes_slide.notes_text_frame.text.strip()
            if notes:
                blocks.append(_paragraph(notes, page))
        for picture in images:
            if picture[0] == page:
                blocks.append(FileBlock(kind="image", image=len(pictures), page=page))
                pictures.append(picture)
    return blocks, _title_confidence(titled, len(slides)), pictures


def _slide_text(frame: object) -> str:
    """A text box of a slide: several lines are a list, deeper levels are indented."""
    lines = [(p.level, p.text.strip()) for p in frame.paragraphs if p.text.strip()]  # type: ignore[attr-defined]
    if len(lines) < 2 or any(QUESTION_START.match(text) for _, text in lines):
        return "\n".join(text for _, text in lines)
    return "\n".join(f"{'  ' * level}- {_BULLET.sub('', text)}" for level, text in lines)


def _title_confidence(titled: int, slides: int) -> float:
    if not titled:
        return NO_HEADINGS
    return NATIVE if titled >= slides / 2 else SOME_TITLES


_ODF = "urn:oasis:names:tc:opendocument:xmlns"
_DRAW = f"{{{_ODF}:drawing:1.0}}"
_TEXT = f"{{{_ODF}:text:1.0}}"
_TABLE = f"{{{_ODF}:table:1.0}}"
_PRESENTATION = f"{{{_ODF}:presentation:1.0}}"
_OFFICE = f"{{{_ODF}:office:1.0}}"
_HREF = "{http://www.w3.org/1999/xlink}href"


def _odf_structure(path: Path, slides: bool) -> tuple[list[FileBlock], float, list[Picture]]:
    """OpenDocument text and slides: both are nested paragraphs, headings, lists and tables."""
    blocks: list[FileBlock] = []
    pictures: list[Picture] = []
    with zipfile.ZipFile(path) as archive:
        names = set(archive.namelist())

        def walk(node: ElementTree.Element, page: int, depth: int = 0) -> None:
            for child in node:
                if child.tag == f"{_TEXT}h" and not slides:
                    level = int(child.get(f"{_TEXT}outline-level") or 1)
                    text = odf_text(child)
                    if text.strip():
                        exercise = QUESTION_START.match(text)
                        blocks.append(
                            _paragraph(text, page) if exercise else _heading(text, level, page)
                        )
                elif child.tag in (f"{_TEXT}p", f"{_TEXT}h"):
                    text = odf_text(child).strip()
                    if text:
                        mark = f"{'  ' * (depth - 1)}- " if depth else ""
                        blocks.append(
                            FileBlock(
                                kind="paragraph", text=f"{mark}{_BULLET.sub('', text)}", page=page
                            )
                        )
                    walk_pictures(child, page)
                elif child.tag == f"{_TABLE}table":
                    blocks.append(_table(odf_rows(child), page))
                elif child.tag == f"{_DRAW}frame" and (
                    slides and child.get(f"{_PRESENTATION}class") == "title"
                ):
                    title = " ".join(odf_text(p) for p in child.iter(f"{_TEXT}p")).strip()
                    if title:
                        blocks.append(_heading(title, 1, page))
                elif child.tag == f"{_DRAW}image":
                    picture(child, page)
                else:
                    walk(child, page, depth + (child.tag == f"{_TEXT}list"))

        def walk_pictures(node: ElementTree.Element, page: int) -> None:
            for image in node.iter(f"{_DRAW}image"):
                picture(image, page)

        def picture(node: ElementTree.Element, page: int) -> None:
            name = node.get(_HREF) or ""
            if name not in names or len(pictures) >= MAX_IMAGES_PER_FILE:
                return
            blob = archive.read(name)
            mime = _usable_image(blob)
            if mime is not None:
                blocks.append(FileBlock(kind="image", image=len(pictures), page=page))
                pictures.append((page, blob, mime))

        root = odf_root(path)
        if slides:
            pages = list(root.iter(f"{_DRAW}page"))
            for number, page in enumerate(pages, start=1):
                walk(page, number)
            titled = sum(block.kind == "heading" for block in blocks)
            return blocks, _title_confidence(titled, len(pages)), pictures
        body = root.find(f"{_OFFICE}body/{_OFFICE}text")
        if body is not None:
            walk(body, 1)
    if any(block.kind == "heading" for block in blocks):
        return blocks, NATIVE, pictures
    blocks, confidence = _guess_headings(blocks, [])
    return blocks, confidence, pictures


# --- One door ----------------------------------------------------------------------------------


def blank_picture(blob: bytes) -> bool:
    """A picture of (almost) one colour, like an empty frame of a slide: not worth an asset."""
    try:
        with Image.open(io.BytesIO(blob)) as image:
            small = image.convert("L")
            small.thumbnail((64, 64))
            return ImageStat.Stat(small).stddev[0] < MIN_PICTURE_CONTRAST
    except Exception:  # noqa: BLE001 - extract_page_images already checked it opens
        return False


def number_pages(blocks: list[FileBlock], pages: list[str]) -> None:
    """Give blocks the viewer's page numbers (files without real pages, like DOCX and TXT): each
    block is looked up from the previous one's page onwards; one not found stays with it."""
    folded = [_fold(page) for page in pages]
    current = 0
    for block in blocks:
        start = _fold(block.text)[:60]
        if len(start) >= 8:
            current = next((i for i in range(current, len(folded)) if start in folded[i]), current)
        block.page = current + 1


def read_structure(path: Path, file_type: str) -> tuple[FileStructure, list[Picture]]:
    """Read a file (not a photo or a video) into blocks and its pictures (A13 steps 1 and 2)."""
    pictures: list[Picture] = []
    if file_type in CODE_FILE_TYPES:
        code = path.read_text(encoding="utf-8", errors="replace").strip("\n")
        blocks = [FileBlock(kind="code", text=code, lang=CODE_LANGUAGES[file_type])]
        return FileStructure(
            blocks=blocks if code.strip() else [], page_count=len(extract_pages(path, file_type))
        ), []
    if file_type in ("docx", "pptx", "odt", "odp"):
        check_zip(path)
    if file_type == "pdf":
        reader = PdfReader(str(path))
        sized = [_sized_lines(page) for page in reader.pages]
        blocks, confidence = pdf_blocks(sized, _outline_titles(reader))
        pictures = [pic for pic in extract_page_images(path, "pdf") if not blank_picture(pic[1])]
        for index, (page, _, _) in enumerate(pictures):  # after the text of their page
            after = [i for i, block in enumerate(blocks) if block.page <= page]
            place = after[-1] + 1 if after else 0
            blocks.insert(place, FileBlock(kind="image", image=index, page=page))
        return FileStructure(
            blocks=blocks, tree_confidence=confidence, page_count=max(1, len(sized))
        ), pictures
    if file_type in ("xlsx", "csv"):
        blocks = []
        sheets = sheet_tables(path, file_type)
        for page, (name, rows) in enumerate(sheets, start=1):
            if name:
                blocks.append(_heading(name, 1, page))
            blocks.append(_table(rows, page))
        return FileStructure(blocks=blocks, page_count=max(1, len(sheets))), []
    if file_type == "pptx":
        blocks, confidence, pictures = _pptx_structure(path)
        return FileStructure(
            blocks=merge_paragraphs(blocks, "\n\n"),
            tree_confidence=confidence,
            page_count=len(extract_pages(path, file_type)),
        ), pictures
    if file_type == "odp":
        blocks, confidence, pictures = _odf_structure(path, slides=True)
    elif file_type == "odt":
        blocks, confidence, pictures = _odf_structure(path, slides=False)
    elif file_type == "docx":
        blocks, confidence, pictures = _docx_structure(path)
    elif file_type == "ipynb":
        language, cells = notebook_cells(path)
        blocks = []
        for kind, source in cells:
            if kind == "code":
                blocks.append(FileBlock(kind="code", text=source, lang=language))
            else:
                blocks.extend(markdown_blocks(source))
        native = any(block.kind == "heading" for block in blocks)
        confidence = NATIVE if native else NO_HEADINGS
    elif file_type == "md":
        blocks = markdown_blocks(path.read_text(encoding="utf-8", errors="replace"))
        confidence = NATIVE
        if not any(block.kind == "heading" for block in blocks):
            blocks, confidence = text_blocks(path.read_text(encoding="utf-8", errors="replace"))
    elif file_type == "txt":
        blocks, confidence = text_blocks(path.read_text(encoding="utf-8", errors="replace"))
    else:
        raise ValueError(f"unsupported file type: {file_type}")
    pages = extract_pages(path, file_type)
    if file_type != "odp":  # slides know their own page
        number_pages(blocks, pages)
    blocks = merge_paragraphs(blocks, "\n\n" if file_type in ("docx", "odt", "odp") else "\n")
    return FileStructure(blocks=blocks, tree_confidence=confidence, page_count=len(pages)), pictures
