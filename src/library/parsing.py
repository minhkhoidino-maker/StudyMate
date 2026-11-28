"""Extract text per page and split it into chunks (LIB-02)."""

import re
from pathlib import Path

from docx import Document
from docx.oxml.ns import qn
from pptx import Presentation
from pypdf import PdfReader

from src.models.schemas import CODE_FILE_TYPES, IMAGE_FILE_TYPES

PAGE_CHARS = 3000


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

    elif file_type == "docx":
        return _docx_pages(path)

    elif file_type in ("txt", "md") or file_type in CODE_FILE_TYPES:
        # v1.17, LIB-14: code is read as plain text for now (pages cut at line ends); chunking
        # by lines with line_start/line_end comes with the library PR
        return _split_text(path.read_text(encoding="utf-8", errors="replace"))

    else:
        raise ValueError(f"unsupported file type: {file_type}")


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
