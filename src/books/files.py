"""The bytes of an uploaded file: type, size and quota checks, text decoding, storage (v2 WP05).

Moved from `src/library/service.py` so that Books do not depend on the Library, which WP20
removes; the Library imports these functions until then.
"""

import unicodedata
import uuid
from collections.abc import Iterable
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.books.parsing import ocr_path
from src.core.config import get_settings
from src.core.errors import AppError
from src.models.schemas import (
    BOOK_FILE_TYPES,
    CODE_FILE_TYPES,
    DOC_CARD_FILE_TYPES,
    IMAGE_FILE_TYPES,
    MAX_FILE_BYTES,
    StorageUsage,
)
from src.models.tables import StoredFileRow, UserRow

TEXT_FILE_TYPES = ("txt", "md", "csv", "ipynb", *CODE_FILE_TYPES)
MIME_TYPES = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp"}


def max_upload_bytes() -> int:
    """The largest file accepted (LIB-01)."""
    return min(MAX_FILE_BYTES, get_settings().MAX_FILE_MB * 1024 * 1024)


def extension(name: str) -> str:
    """Lower-case extension without the dot."""
    return Path(name).suffix.lower().lstrip(".")


def book_file_type(name: str) -> str:
    """The type of a file a Book can be made from, or raise 415 (A13)."""
    ext = extension(name)
    if ext not in BOOK_FILE_TYPES:
        raise AppError(
            "FILE_TYPE_NOT_ALLOWED",
            "Only PDF, DOCX, PPTX, ODT, ODP, XLSX, CSV, IPYNB, TXT, MD, code files, photos "
            "(PNG, JPG, WEBP) and videos (MP4, WEBM) are allowed",
            415,
        )
    return ext


def doc_card_file_type(name: str) -> str:
    """Study document type allowed on a Book whiteboard File card (v2.24), else 415."""
    ext = extension(name)
    if ext not in DOC_CARD_FILE_TYPES:
        raise AppError(
            "FILE_TYPE_NOT_ALLOWED",
            "Only study document files (PDF, DOCX, PPTX, ODT, ODP, XLSX, CSV, IPYNB, TXT, MD) "
            "are allowed",
            415,
        )
    return ext


def decode_text(data: bytes) -> str | None:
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


def looks_like_image(data: bytes) -> bool:
    """Check the file signature, not just the extension, before a photo reaches the AI (R7)."""
    return (
        data.startswith(b"\x89PNG\r\n\x1a\n")
        or data.startswith(b"\xff\xd8\xff")
        or (data[:4] == b"RIFF" and data[8:12] == b"WEBP")
    )


def looks_like_video(data: bytes) -> bool:
    """MP4 ("ftyp" box) or WEBM (EBML header) by signature (R7)."""
    return data[4:8] == b"ftyp" or data.startswith(b"\x1a\x45\xdf\xa3")


def checked_bytes(file_type: str, data: bytes) -> bytes:
    """The bytes to store, after the size and content checks; text is stored as UTF-8
    (LIB-01)."""
    limit = max_upload_bytes()
    if len(data) > limit:
        raise AppError("FILE_TOO_LARGE", f"Files can be at most {limit // 2**20} MB", 413)
    if not data:
        raise AppError("VALIDATION_ERROR", "The file is empty", 422)
    if file_type in IMAGE_FILE_TYPES and not looks_like_image(data):
        raise AppError(
            "FILE_TYPE_NOT_ALLOWED", "This file is not a real PNG, JPG or WEBP image", 415
        )
    if file_type in ("mp4", "webm") and not looks_like_video(data):
        raise AppError("FILE_TYPE_NOT_ALLOWED", "This file is not a real MP4 or WEBM video", 415)
    if file_type in TEXT_FILE_TYPES:  # reject binary files disguised as code or plain text
        decoded = decode_text(data)
        if decoded is None:
            raise AppError(
                "FILE_TYPE_NOT_ALLOWED", "Binary file is not allowed as text or code", 415
            )
        data = decoded.encode("utf-8")
    return data


def storage_usage(db: Session, user: UserRow) -> StorageUsage:
    """Bytes used by the user's own files vs the quota (LIB-09)."""
    used = db.scalar(
        select(func.coalesce(func.sum(StoredFileRow.size_bytes), 0)).where(
            StoredFileRow.user_id == user.id
        )
    )
    return StorageUsage(used_bytes=used, limit_bytes=get_settings().USER_QUOTA_MB * 1024 * 1024)


def check_quota(db: Session, user: UserRow, new_bytes: int) -> None:
    """Refuse an upload that does not fit in the student's storage (LIB-09)."""
    usage = storage_usage(db, user)
    if usage.used_bytes + new_bytes > usage.limit_bytes:
        raise AppError("QUOTA_EXCEEDED", "Your storage is full. Delete files to upload more", 413)


def write_bytes(user_id: int, file_type: str, data: bytes) -> Path:
    """Save the bytes under a random name in the student's upload folder."""
    folder = get_settings().UPLOAD_DIR / str(user_id)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{uuid.uuid4().hex}.{file_type}"
    path.write_bytes(data)
    return path


def unlink_all(paths: Iterable[str | Path]) -> None:
    """Remove stored bytes and the text read from a photo next to them."""
    for path in map(Path, paths):
        path.unlink(missing_ok=True)
        ocr_path(path).unlink(missing_ok=True)


def book_file_paths(db: Session, book_id: int) -> list[str]:
    """Where a Book's original files are: their rows go with the Book (cascade), the bytes must
    be removed by hand."""
    query = select(StoredFileRow.storage_path).where(StoredFileRow.book_id == book_id)
    return list(db.scalars(query))
