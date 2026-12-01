"""Library logic: folders, upload, processing, viewer, summary, quota (LIB-01..09)."""

import re
import unicodedata
import uuid
from collections import Counter
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.ai.llm import LLMError, get_llm, load_prompt
from src.core.config import get_settings
from src.core.errors import AppError
from src.db import SessionLocal, utcnow
from src.library.parsing import (
    chunk_code,
    chunk_text,
    extract_page_images,
    extract_pages,
    ocr_path,
)
from src.models.schemas import (
    ALLOWED_FILE_TYPES,
    CODE_FILE_TYPES,
    IMAGE_FILE_TYPES,
    MAX_FILE_BYTES,
    ChunkKind,
    FileAnalysis,
    FileCheatSheet,
    FileCheatSheetUpdate,
    FileStatus,
    FileSummary,
    FolderCreate,
    FormulaItem,
    OcrResult,
    PagedItem,
    PageText,
    SafetyKind,
    Source,
    StorageUsage,
    StoredFileUpdate,
    TermItem,
)
from src.models.tables import (
    AttemptRow,
    ChunkRow,
    CourseRow,
    FolderRow,
    QuestionRow,
    SafetyEventRow,
    StoredFileRow,
    UserRow,
)
from src.retrieval.search import STOPWORDS, _fold, index_chunks, remove_chunks
from src.safeguards import ai_scan
from src.safeguards.source_tag import source_tag

QUOTA_WARN_RATIO = 0.9  # LIB-09: the UI warns at 90 %
SUMMARY_CHUNKS = 6
_WORD = re.compile(r"[^\W\d_]{4,}", re.UNICODE)
COMMON_WORDS = set(
    "when then that this with from have which there their will each also into than more been "
    "were they them what your some such only other these those where while about after before "
    "nhung duoc khong mot cac nhieu trong khi neu thi".split()
)


# --- Folders (LIB-04) ---


def _owned_folder(db: Session, user: UserRow, folder_id: int) -> FolderRow:
    folder = db.get(FolderRow, folder_id)
    if folder is None or folder.user_id != user.id:
        raise AppError("NOT_FOUND", "Folder not found", 404)
    return folder


def _check_course(db: Session, user: UserRow, course_id: int | None) -> None:
    if course_id is not None:
        course = db.get(CourseRow, course_id)
        if course is None or course.user_id != user.id:
            raise AppError("NOT_FOUND", "Course not found", 404)


def list_folders(db: Session, user: UserRow) -> list[FolderRow]:
    """List the user's folders by name (LIB-04)."""
    query = select(FolderRow).where(FolderRow.user_id == user.id)
    return list(db.scalars(query.order_by(FolderRow.name, FolderRow.id)))


def create_folder(db: Session, user: UserRow, body: FolderCreate) -> FolderRow:
    """Create a folder, optionally tied to a course (LIB-04)."""
    _check_course(db, user, body.course_id)
    folder = FolderRow(user_id=user.id, name=body.name.strip(), course_id=body.course_id)
    db.add(folder)
    db.commit()
    return folder


def update_folder(db: Session, user: UserRow, folder_id: int, body: FolderCreate) -> FolderRow:
    """Rename a folder or change its course (LIB-04)."""
    folder = _owned_folder(db, user, folder_id)
    _check_course(db, user, body.course_id)
    folder.name, folder.course_id = body.name.strip(), body.course_id
    db.commit()
    return folder


def delete_folder(db: Session, user: UserRow, folder_id: int, files: str) -> None:
    """Delete a folder; its files move to the root or are deleted (LIB-04)."""
    if files not in ("move_to_root", "delete"):
        raise AppError("VALIDATION_ERROR", "files must be move_to_root or delete", 422)
    folder = _owned_folder(db, user, folder_id)
    for row in db.scalars(select(StoredFileRow).where(StoredFileRow.folder_id == folder.id)):
        if files == "delete":
            _delete_file_row(db, row)
        else:
            row.folder_id = None
    db.delete(folder)
    db.commit()


# --- Files (LIB-01, LIB-02, LIB-04, LIB-07) ---


def readable_file(db: Session, user: UserRow, file_id: int) -> StoredFileRow:
    """The user's own file, else 404 (LIB-05)."""
    row = db.get(StoredFileRow, file_id)
    if row is None or row.user_id != user.id:
        raise AppError("NOT_FOUND", "File not found", 404)
    return row


def owned_file(db: Session, user: UserRow, file_id: int) -> StoredFileRow:
    """The user's own file, else 404 (LIB-07)."""
    row = db.get(StoredFileRow, file_id)
    if row is None or row.user_id != user.id:
        raise AppError("NOT_FOUND", "File not found", 404)
    return row


def list_files(
    db: Session,
    user: UserRow,
    folder_id: int | None = None,
    course_id: int | None = None,
    tag: str | None = None,
) -> list[StoredFileRow]:
    """List own files, pushing overdue review files (> 7 days unopened) to the top (LIB-04)."""
    query = select(StoredFileRow).where(StoredFileRow.user_id == user.id)
    if folder_id is not None:
        query = query.where(StoredFileRow.folder_id == folder_id)
    if course_id is not None:
        query = query.where(StoredFileRow.course_id == course_id)
    rows = list(db.scalars(query.order_by(StoredFileRow.uploaded_at.desc(), StoredFileRow.id)))
    filtered = [r for r in rows if tag is None or tag in (r.tags or [])]
    due = sorted(
        (r for r in filtered if r.needs_review),
        key=lambda r: (r.last_opened_at or r.uploaded_at, r.id),
    )
    rest = [r for r in filtered if not r.needs_review]
    return due + rest


def mark_file_opened(db: Session, user: UserRow, file_id: int) -> StoredFileRow:
    """Record that the user opened a file, which resets its review reminder (LIB-05)."""
    row = readable_file(db, user, file_id)
    if not user.is_demo:
        row.last_opened_at = utcnow()
        db.commit()
    return row


def storage_usage(db: Session, user: UserRow) -> StorageUsage:
    """Bytes used by the user's own files vs the quota (LIB-09)."""
    used = db.scalar(
        select(func.coalesce(func.sum(StoredFileRow.size_bytes), 0)).where(
            StoredFileRow.user_id == user.id
        )
    )
    return StorageUsage(used_bytes=used, limit_bytes=get_settings().USER_QUOTA_MB * 1024 * 1024)


def file_type_of(name: str) -> str:
    """Lower-case extension without the dot, or raise 415 (LIB-01)."""
    ext = Path(name).suffix.lower().lstrip(".")
    if ext not in ALLOWED_FILE_TYPES:
        raise AppError(
            "FILE_TYPE_NOT_ALLOWED",
            "Only PDF, DOCX, PPTX, ODP, TXT, MD, code files and photos (PNG, JPG, WEBP) "
            "are allowed",
            415,
        )
    return ext


def _decode_text(data: bytes) -> str | None:
    """Text of an uploaded text/code file, or None when it looks binary (LIB-01, LIB-14).
    UTF-8 (with or without a BOM) first, then the legacy Vietnamese code page cp1258; only when
    neither fits, more than 1 % undecodable characters means binary. A NUL byte always does."""
    if b"\x00" in data[:8192]:
        return None
    for encoding in ("utf-8-sig", "cp1258"):
        try:
            text = data.decode(encoding)
        except UnicodeDecodeError:
            continue
        return unicodedata.normalize("NFC", text) if encoding == "cp1258" else text
    text = data.decode("utf-8", errors="replace")
    if text.count("�") > max(1, len(text) * 0.01):
        return None
    return text


def save_upload(
    db: Session,
    user: UserRow,
    name: str,
    data: bytes,
    folder_id: int | None,
    course_id: int | None,
) -> StoredFileRow:
    """Check type, size and quota, store the bytes, create a processing row (LIB-01, LIB-09)."""
    settings = get_settings()
    file_type = file_type_of(name)
    limit = min(MAX_FILE_BYTES, settings.MAX_FILE_MB * 1024 * 1024)
    if len(data) > limit:
        raise AppError("FILE_TOO_LARGE", f"Files can be at most {limit // 2**20} MB", 413)
    if not data:
        raise AppError("VALIDATION_ERROR", "The file is empty", 422)
    if file_type in IMAGE_FILE_TYPES and not _looks_like_image(data):
        raise AppError(
            "FILE_TYPE_NOT_ALLOWED", "This file is not a real PNG, JPG or WEBP image", 415
        )
    # Reject binary files disguised as code or plain text; text is stored as UTF-8.
    if file_type in CODE_FILE_TYPES or file_type in ("txt", "md"):
        decoded = _decode_text(data)
        if decoded is None:
            raise AppError(
                "FILE_TYPE_NOT_ALLOWED", "Binary file is not allowed as text or code", 415
            )
        data = decoded.encode("utf-8")
    usage = storage_usage(db, user)
    if usage.used_bytes + len(data) > usage.limit_bytes:
        raise AppError("QUOTA_EXCEEDED", "Your storage is full. Delete files to upload more", 413)
    if folder_id is not None:
        folder = _owned_folder(db, user, folder_id)
        course_id = course_id or folder.course_id
    _check_course(db, user, course_id)

    folder_path = settings.UPLOAD_DIR / str(user.id)
    folder_path.mkdir(parents=True, exist_ok=True)
    path = folder_path / f"{uuid.uuid4().hex}.{file_type}"
    path.write_bytes(data)
    row = StoredFileRow(
        user_id=user.id,
        folder_id=folder_id,
        course_id=course_id,
        name=Path(name).name[:255],
        file_type=file_type,
        size_bytes=len(data),
        storage_path=str(path),
        status=FileStatus.processing.value,
    )
    db.add(row)
    db.commit()
    return row


def flag_chunks(chunks: list[ChunkRow], pages: list[str]) -> str | None:
    """Mark chunks that hold instruction-like text (LIB-03) and return the first reason, or None.

    Each chunk goes through the rules and, when borderline, one cheap AI check (ai_scan). When
    none of a page's chunks hits but the whole page clearly does, the attack was cut by a chunk
    boundary, so every chunk of that page is marked. Flagged chunks stay usable, only labelled."""
    reasons = ai_scan.scan_texts([c.text for c in chunks])
    for chunk, reason in zip(chunks, reasons, strict=True):
        chunk.flagged = reason is not None
    first = next((r for r in reasons if r), None)
    for page_no, page_text in enumerate(pages, start=1):
        on_page = [c for c in chunks if c.page == page_no]
        if on_page and not any(c.flagged for c in on_page):
            reason = ai_scan.rules_attack(page_text)
            if reason:
                first = first or reason
                for chunk in on_page:
                    chunk.flagged = True
    return first


def _drop_chunks(db: Session, chunks: list[ChunkRow]) -> None:
    remove_chunks(db, chunks)
    for chunk in chunks:
        db.delete(chunk)
    db.flush()


def _clear_chunks(db: Session, row: StoredFileRow) -> None:
    _drop_chunks(db, list(db.scalars(select(ChunkRow).where(ChunkRow.file_id == row.id))))


MIME_TYPES = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp"}
PHOTO_NEEDS_AI = "Reading a photo needs the AI. Set GEMINI_API_KEY in .env, then press Retry"
PHOTO_EMPTY = "No readable text in this photo"


def _looks_like_image(data: bytes) -> bool:
    """Check the file signature, not just the extension, before a photo reaches the AI (R7)."""
    return (
        data.startswith(b"\x89PNG\r\n\x1a\n")
        or data.startswith(b"\xff\xd8\xff")
        or (data[:4] == b"RIFF" and data[8:12] == b"WEBP")
    )


_DIAGRAM_MARK = re.compile(r"\[diagram[^\]]*\]?", re.IGNORECASE)
MAX_WORDS_BESIDE_DRAWING = 25


def _mostly_drawing(text: str) -> bool:
    """True when the first read marks a drawing and has almost no other text (LIB-15)."""
    if not _DIAGRAM_MARK.search(text):
        return False
    return len(_DIAGRAM_MARK.sub(" ", text).split()) < MAX_WORDS_BESIDE_DRAWING


def _read_photo(row: StoredFileRow) -> tuple[str | None, bool]:
    """Ask the AI to read a photo of notes; if mostly a drawing, re-read with read_diagram
    (LIB-13, LIB-15). Returns (error_or_none, is_diagram).
    """
    path = Path(row.storage_path)
    raw_bytes = path.read_bytes()
    mime = MIME_TYPES[row.file_type]
    reader = get_llm(vision=True)  # Gemini, then the hard tier when configured (LIB-15)
    try:
        result = reader.read_image(load_prompt("read_handwriting"), raw_bytes, mime, OcrResult)
    except LLMError:
        return PHOTO_NEEDS_AI, False
    row.ocr_confidence = round(result.confidence, 2)
    if not result.text.strip():
        return PHOTO_EMPTY, False
    # Drawing photo: second pass with read_diagram.md, only when the first read itself says
    # "[diagram: ...]" and little else; a short note is just a short note.
    is_diagram = _mostly_drawing(result.text)
    if is_diagram:
        try:
            diagram = reader.read_image(load_prompt("read_diagram"), raw_bytes, mime, OcrResult)
            if diagram.text.strip():
                result = diagram
                row.ocr_confidence = round(diagram.confidence, 2)
        except LLMError:
            is_diagram = False
    ocr_path(path).write_text(result.text, encoding="utf-8")
    return None, is_diagram


def process_file(file_id: int) -> None:
    """Background job: (read photo,) extract, chunk, scan, embed, index (LIB-02, LIB-03, LIB-13)."""
    settings = get_settings()
    with SessionLocal() as db:
        row = db.get(StoredFileRow, file_id)
        if row is None:
            return
        try:
            # Old chunks go only after the new ones exist, so a re-processed file never reuses
            # their ids and nothing that still cites an old id points at another passage (BUG-10).
            old_chunks = list(db.scalars(select(ChunkRow).where(ChunkRow.file_id == row.id)))
            is_diagram = False
            if row.file_type in IMAGE_FILE_TYPES:
                failure, is_diagram = _read_photo(row)
                if failure:
                    _drop_chunks(db, old_chunks)
                    row.status, row.error = FileStatus.failed.value, failure
                    db.commit()
                    return
            pages = extract_pages(Path(row.storage_path), row.file_type)
            row.page_count = len(pages)
            # Line-based code chunking preserving lines.
            if row.file_type in CODE_FILE_TYPES:
                raw_code = Path(row.storage_path).read_text(encoding="utf-8", errors="replace")
                chunks = [
                    ChunkRow(
                        file_id=row.id,
                        page=page_no,
                        chunk_index=i,
                        text=text,
                        kind=ChunkKind.code.value,
                        line_start=line_start,
                        line_end=line_end,
                    )
                    for i, (text, line_start, line_end, page_no) in enumerate(chunk_code(raw_code))
                ]
            else:
                doc_kind = (
                    ChunkKind.slide.value if row.file_type == "pptx" else ChunkKind.text.value
                )
                text_kind = (
                    (ChunkKind.figure.value if is_diagram else ChunkKind.image_ocr.value)
                    if row.file_type in IMAGE_FILE_TYPES
                    else doc_kind
                )
                chunks = [
                    ChunkRow(
                        file_id=row.id,
                        page=page_no,
                        chunk_index=i,
                        text=text,
                        kind=text_kind,
                    )
                    for page_no, page in enumerate(pages, start=1)
                    for i, text in enumerate(
                        chunk_text(page, settings.CHUNK_CHARS, settings.CHUNK_OVERLAP)
                    )
                ]
            # Extract embedded pictures as figure chunks. One reader for the whole file: Gemini
            # first, then the hard tier (Claude) when it is configured (LIB-15, 2026-11-28: the
            # lead's slides lost every picture while Gemini was over its quota).
            if row.file_type in ("pptx", "pdf", "docx"):
                reader = get_llm(vision=True)
                for page_no, img_bytes, img_mime in extract_page_images(
                    Path(row.storage_path), row.file_type
                ):
                    try:
                        ocr = reader.read_image(
                            load_prompt("read_diagram"), img_bytes, img_mime, OcrResult
                        )
                    except LLMError:
                        continue
                    if ocr.text.strip():
                        chunks.append(
                            ChunkRow(
                                file_id=row.id,
                                page=page_no,
                                chunk_index=len(chunks),
                                text=f"[Hình p. {page_no}]\n{ocr.text.strip()}",
                                kind=ChunkKind.figure.value,
                            )
                        )
            for i, chunk in enumerate(chunks):
                chunk.chunk_index = i
            found = flag_chunks(chunks, pages)
            if not chunks:
                _drop_chunks(db, old_chunks)
                row.status, row.error = FileStatus.failed.value, "No text found"
                db.commit()
                return
            try:
                vectors = get_llm().embed([c.text for c in chunks])
            except LLMError:
                vectors = None
            for chunk, vector in zip(chunks, vectors or [], strict=False):
                chunk.embedding = vector
            # The AI calls above and here run before the first write: SQLite locks the whole
            # database for writing from the first INSERT until the commit (#46 review).
            analysis = _analyze_file(row, pages)
            db.add_all(chunks)
            db.flush()
            index_chunks(db, chunks)
            _drop_chunks(db, old_chunks)
            row.flagged = any(c.flagged for c in chunks)
            if row.flagged:
                db.add(
                    SafetyEventRow(
                        user_id=row.user_id,
                        kind=SafetyKind.injection_in_file.value,
                        detail=f"file {row.id} {row.name}: {found}"[:500],
                    )
                )
            if analysis is not None:
                if not row.tags:
                    row.tags = _normalize_tags(analysis.tags, limit=5)
                row.cheat_sheet = FileCheatSheet(
                    file_id=row.id, formulas=analysis.formulas, terms=analysis.terms
                ).model_dump()
            row.status, row.error = FileStatus.ready.value, None
            db.commit()
        except Exception as exc:  # noqa: BLE001 - any parser failure becomes a retryable error
            db.rollback()
            row = db.get(StoredFileRow, file_id)
            if row is not None:
                row.status = FileStatus.failed.value
                row.error = f"Could not read this file ({type(exc).__name__})"
                db.commit()


def _closest_chunk(text: str, chunks: list[ChunkRow]) -> int:
    """The id of the chunk that shares the most words with `text`; first one on a tie."""
    wanted = set(re.findall(r"\w+", _fold(text)))
    best = max(chunks, key=lambda c: (len(wanted & set(re.findall(r"\w+", _fold(c.text)))), -c.id))
    return best.id


def reprocess_files(file_type: str) -> int:
    """Process every ready file of one type again after a parser change (BUG-10: DOCX pages),
    keeping what cites its chunks: each old chunk maps to the new chunk of the same file that
    shares the most words, and questions and attempt copies follow the map (LIB-02, LIB-05).
    Run with `python -m src.seed --reprocess docx`. Returns the number of files."""
    with SessionLocal() as db:
        ids = list(
            db.scalars(
                select(StoredFileRow.id).where(
                    StoredFileRow.file_type == file_type,
                    StoredFileRow.status == FileStatus.ready.value,
                )
            )
        )
    for file_id in ids:
        with SessionLocal() as db:
            old = {
                c.id: c.text
                for c in db.scalars(select(ChunkRow).where(ChunkRow.file_id == file_id))
            }
            linked = {
                q.id: q.source_chunk_id
                for q in db.scalars(select(QuestionRow).where(QuestionRow.source_chunk_id.in_(old)))
            }
            row = db.get(StoredFileRow, file_id)
            owner = row.user_id
            row.summary = row.cheat_sheet = None  # both point at the old pages
            db.commit()
        process_file(file_id)
        with SessionLocal() as db:
            new = list(db.scalars(select(ChunkRow).where(ChunkRow.file_id == file_id)))
            moved = (
                {old_id: _closest_chunk(text, new) for old_id, text in old.items()} if new else {}
            )
            for question_id, old_id in linked.items():
                db.get(QuestionRow, question_id).source_chunk_id = moved.get(old_id)
            for attempt in db.scalars(select(AttemptRow).where(AttemptRow.user_id == owner)):
                copies = attempt.questions or []
                if any(q.get("source_chunk_id") in old for q in copies):
                    attempt.questions = [
                        {**q, "source_chunk_id": moved.get(q["source_chunk_id"])}
                        if q.get("source_chunk_id") in old
                        else q
                        for q in copies
                    ]
            db.commit()
    return len(ids)


def retry_file(db: Session, user: UserRow, file_id: int) -> StoredFileRow:
    """Put a failed file back into processing (LIB-02). Any other status is refused: rebuilding
    the chunks of a ready file would take away the source of its exam questions (BUG-08)."""
    row = owned_file(db, user, file_id)
    if row.status != FileStatus.failed.value:
        raise AppError("FILE_NOT_FAILED", "Only a file that failed can be processed again", 409)
    row.status, row.error = FileStatus.processing.value, None
    db.commit()
    return row


def update_file(db: Session, user: UserRow, file_id: int, body: StoredFileUpdate) -> StoredFileRow:
    """Rename, move or tag a file (LIB-04, LIB-07)."""
    row = owned_file(db, user, file_id)
    changes = body.model_dump(exclude_unset=True)
    if changes.get("folder_id") is not None:
        _owned_folder(db, user, changes["folder_id"])
    if changes.get("name"):
        row.name = changes["name"].strip()
    if "folder_id" in changes:
        row.folder_id = changes["folder_id"]
    if changes.get("tags") is not None:
        row.tags = _normalize_tags(changes["tags"])
    db.commit()
    return row


def _delete_file_row(db: Session, row: StoredFileRow) -> None:
    _clear_chunks(db, row)
    Path(row.storage_path).unlink(missing_ok=True)
    ocr_path(Path(row.storage_path)).unlink(missing_ok=True)
    db.delete(row)


def delete_user_files(db: Session, user_id: int) -> None:
    """Delete every file of a user with its chunks, index rows, bytes and the text read from
    photos, then the user's empty upload folder; does not commit (ACC-10, R7)."""
    for row in db.scalars(select(StoredFileRow).where(StoredFileRow.user_id == user_id)).all():
        _delete_file_row(db, row)
    db.flush()
    folder = get_settings().UPLOAD_DIR / str(user_id)
    if folder.is_dir() and not any(folder.iterdir()):
        folder.rmdir()


def delete_shared_files(db: Session) -> int:
    """Delete every file with no owner (the dropped shared library) with its chunks, index rows
    and bytes; questions keep a null source, as in LIB-07. One-time clean-up (ADR 0015)."""
    rows = list(db.scalars(select(StoredFileRow).where(StoredFileRow.user_id.is_(None))))
    for row in rows:
        _delete_file_row(db, row)
    db.commit()
    shared_dir = get_settings().UPLOAD_DIR / "shared"
    if shared_dir.is_dir() and not any(shared_dir.iterdir()):
        shared_dir.rmdir()
    return len(rows)


def delete_file(db: Session, user: UserRow, file_id: int) -> None:
    """Delete a file, its chunks, index rows and bytes; questions keep a null source (LIB-07)."""
    _delete_file_row(db, owned_file(db, user, file_id))
    db.commit()


def _ready(row: StoredFileRow) -> None:
    if row.status != FileStatus.ready.value:
        raise AppError("FILE_NOT_READY", "This file is still processing or failed", 409)


def page_text(db: Session, user: UserRow, file_id: int, page: int) -> PageText:
    """Extracted text of one page for the built-in viewer (LIB-05, CHT-03)."""
    row = readable_file(db, user, file_id)
    _ready(row)
    pages = extract_pages(Path(row.storage_path), row.file_type)
    if not 1 <= page <= len(pages):
        raise AppError("NOT_FOUND", "Page not found", 404)
    return PageText(file_id=row.id, page=page, page_count=len(pages), text=pages[page - 1])


# --- Outline (CHT-17): what a lesson plan sees of the whole file ---

OUTLINE_MAX_PAGES = 60  # longer files are sampled evenly
OUTLINE_LINE_CHARS = 160
_PAGE_NUMBER_LINE = re.compile(r"^\W*\d{1,3}\W*$")


def _outline_line(text: str, lines: int = 2) -> str:
    """The first `lines` real lines of a passage (no bare page numbers), joined, shortened."""
    found = []
    for line in text.splitlines():
        line = " ".join(line.split()).strip(" •-*#>")
        if line and not _PAGE_NUMBER_LINE.match(line) and not line.startswith("[Hình"):
            found.append(line)
        if len(found) == lines:
            break
    return " | ".join(found)[:OUTLINE_LINE_CHARS]


def file_outline(db: Session, row: StoredFileRow) -> list[str]:
    """One line per page of a file: its heading or first lines, and its pictures' first lines
    ("p. 3: 1. KINH TẾ HỌC | Kinh tế học (Economics) ... · picture: Biểu đồ ..."). Built from the
    stored passages, never the whole text (AGENTS.md 6.6); flagged passages are left out."""
    chunks = db.scalars(
        select(ChunkRow)
        .where(ChunkRow.file_id == row.id, ChunkRow.flagged.is_(False))
        .order_by(ChunkRow.page, ChunkRow.chunk_index)
    ).all()
    pages: dict[int, dict[str, list[str]]] = {}
    for chunk in chunks:
        entry = pages.setdefault(chunk.page, {"text": [], "figure": []})
        if chunk.kind == ChunkKind.figure.value:
            body = chunk.text.split("\n", 1)[-1]
            entry["figure"].append(_outline_line(body, 1)[:90])
        elif not entry["text"]:
            entry["text"].append(_outline_line(chunk.text))
    numbers = sorted(pages)
    if len(numbers) > OUTLINE_MAX_PAGES:
        step = len(numbers) / OUTLINE_MAX_PAGES
        numbers = [numbers[int(i * step)] for i in range(OUTLINE_MAX_PAGES)]
    lines = []
    for page in numbers:
        entry = pages[page]
        line = f"p. {page}: {entry['text'][0] if entry['text'] else '(picture only)'}"
        if entry["figure"]:
            line += " · picture: " + "; ".join(f for f in entry["figure"][:2] if f)
        lines.append(line)
    return lines


# --- Summary (LIB-08) ---


def _summary_chunks(db: Session, row: StoredFileRow) -> list[ChunkRow]:
    chunks = list(
        db.scalars(
            select(ChunkRow).where(ChunkRow.file_id == row.id).order_by(ChunkRow.chunk_index)
        )
    )
    if len(chunks) <= SUMMARY_CHUNKS:
        return chunks
    step = len(chunks) / SUMMARY_CHUNKS  # spread over the whole file, never send it all (R7)
    return [chunks[int(i * step)] for i in range(SUMMARY_CHUNKS)]


def _fallback_summary(row: StoredFileRow, chunks: list[ChunkRow]) -> FileSummary:
    """Deterministic summary when the AI is unavailable: first sentences + frequent terms."""
    bullets = []
    for chunk in chunks[:5]:
        sentence = re.split(r"(?<=[.!?])\s", chunk.text.strip(), maxsplit=1)[0]
        bullets.append(PagedItem(text=sentence[:200], page=chunk.page))
    counts: Counter[str] = Counter()
    first_page: dict[str, int] = {}
    for chunk in chunks:
        for word in _WORD.findall(chunk.text):
            key = _fold(word)
            if key in STOPWORDS or key in COMMON_WORDS:
                continue
            counts[key] += 1
            first_page.setdefault(key, chunk.page)
    terms = [PagedItem(text=w, page=first_page[w]) for w, _ in counts.most_common(10)]
    return FileSummary(file_id=row.id, bullets=bullets, key_terms=terms)


def file_summary(db: Session, user: UserRow, file_id: int) -> FileSummary:
    """Five bullets + ten key terms with pages, generated once and cached (LIB-08)."""
    row = readable_file(db, user, file_id)
    _ready(row)
    if row.summary:
        return FileSummary.model_validate(row.summary)
    chunks = _summary_chunks(db, row)
    sources = "\n".join(source_tag(c.text, id=c.id, file=row.name, page=c.page) for c in chunks)
    try:
        summary = get_llm().generate_json(
            load_prompt("summarize_file"), f"file_id: {row.id}\n{sources}", FileSummary
        )
        pages = {c.page for c in chunks}
        summary = summary.model_copy(
            update={
                "file_id": row.id,
                "bullets": [b for b in summary.bullets if b.page in pages],
                "key_terms": [t for t in summary.key_terms if t.page in pages],
            }
        )
    except LLMError:
        summary = _fallback_summary(row, chunks)
    row.summary = summary.model_dump()
    db.commit()
    return summary


def _normalize_tags(raw_tags: list[str], limit: int | None = None) -> list[str]:
    """Typed and AI tags cleaned the same way: lowercase, no "#", words split by one space
    ("#Linked_List" -> "linked list"), no repeats, sorted (LIB-04, LIB-08)."""
    cleaned: list[str] = []
    for tag in raw_tags:
        norm = " ".join(tag.strip().lstrip("#").replace("_", " ").lower().split())
        if norm and norm not in cleaned:
            cleaned.append(norm)
    return sorted(cleaned[:limit])


def _analyze_file(row: StoredFileRow, pages: list[str]) -> FileAnalysis | None:
    """Extract auto-tags, LaTeX formulas, and key definitions from the first 1-2 pages."""
    sample_pages = pages[:2]
    if not sample_pages:
        return None
    sources = "\n".join(
        source_tag(text[:4000], id=p, file=row.name, page=p)
        for p, text in enumerate(sample_pages, start=1)
        if text.strip()
    )
    if not sources:
        return None
    try:
        analysis = get_llm().generate_json(
            load_prompt("analyze_file"), f"file_name: {row.name}\n{sources}", FileAnalysis
        )
    except LLMError:
        return None
    valid_pages = set(range(1, len(sample_pages) + 1))
    return FileAnalysis(
        tags=analysis.tags,
        formulas=[f for f in analysis.formulas if f.page in valid_pages][:15],
        terms=[t for t in analysis.terms if t.page in valid_pages][:15],
    )


def file_cheat_sheet(db: Session, user: UserRow, file_id: int) -> FileCheatSheet:
    """Extracted formulas (LaTeX) and key definitions, cached on the file row (LIB-08)."""
    row = readable_file(db, user, file_id)
    _ready(row)
    if row.cheat_sheet:
        return FileCheatSheet.model_validate(row.cheat_sheet)
    pages = extract_pages(Path(row.storage_path), row.file_type)
    analysis = _analyze_file(row, pages)
    if analysis is None:
        return FileCheatSheet(file_id=row.id, formulas=[], terms=[])
    sheet = FileCheatSheet(file_id=row.id, formulas=analysis.formulas, terms=analysis.terms)
    row.cheat_sheet = sheet.model_dump()
    db.commit()
    return sheet


def update_file_cheat_sheet(
    db: Session, user: UserRow, file_id: int, body: FileCheatSheetUpdate
) -> FileCheatSheet:
    """Add or remove formulas and definitions in a file's cheat sheet (LIB-08)."""
    row = owned_file(db, user, file_id)
    _ready(row)
    current = (
        FileCheatSheet.model_validate(row.cheat_sheet)
        if row.cheat_sheet
        else FileCheatSheet(file_id=row.id, formulas=[], terms=[])
    )
    max_page = row.page_count or 1

    formulas = current.formulas
    if body.formulas is not None:
        cleaned_formulas: list[FormulaItem] = []
        for item in body.formulas:
            name = item.name.strip()
            latex = item.latex.strip()
            if not name or not latex:
                raise AppError("VALIDATION_ERROR", "Formula name and LaTeX are required", 422)
            page = max(1, min(item.page, max_page))
            cleaned_formulas.append(
                FormulaItem(
                    name=name,
                    latex=latex,
                    description=item.description.strip(),
                    page=page,
                )
            )
        formulas = cleaned_formulas

    terms = current.terms
    if body.terms is not None:
        cleaned_terms: list[TermItem] = []
        for item in body.terms:
            term = item.term.strip()
            definition = item.definition.strip()
            if not term or not definition:
                raise AppError("VALIDATION_ERROR", "Term and definition are required", 422)
            page = max(1, min(item.page, max_page))
            cleaned_terms.append(TermItem(term=term, definition=definition, page=page))
        terms = cleaned_terms

    updated = FileCheatSheet(file_id=row.id, formulas=formulas, terms=terms)
    row.cheat_sheet = updated.model_dump()
    db.commit()
    return updated


def chunk_source(db: Session, user: UserRow, chunk_id: int) -> Source:
    """File, page and passage of one chunk, for source chips on exam results (EXM-10, CHT-03)."""
    chunk = db.get(ChunkRow, chunk_id)
    if chunk is None:
        raise AppError("NOT_FOUND", "Source no longer available", 404)
    row = readable_file(db, user, chunk.file_id)
    return Source(
        file_id=row.id,
        file_name=row.name,
        page=chunk.page,
        chunk_id=chunk.id,
        score=1.0,
        snippet=chunk.text[:300],
    )
