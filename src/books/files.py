"""The bytes of an uploaded file: type, size and quota checks, text decoding, storage (v2 WP05).

Moved from `src/library/service.py` so that Books do not depend on the Library, which WP20
removes; the Library imports these functions until then.
"""

import logging
import unicodedata
import uuid
from collections.abc import Iterable
from pathlib import Path
from urllib.parse import quote

import httpx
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
_log = logging.getLogger("studymate.storage")


def _supabase_config() -> tuple[str, str, str] | None:
    """Return (base_url, service_role_key, bucket) when Supabase Storage is configured."""
    settings = get_settings()
    url = settings.SUPABASE_URL.strip().rstrip("/")
    key = settings.SUPABASE_SERVICE_ROLE_KEY.strip()
    bucket = settings.SUPABASE_STORAGE_BUCKET.strip() or "uploads"
    return (url, key, bucket) if url and key else None


def _storage_key(path: str | Path) -> str:
    """Stable object key inside Supabase Storage derived from a local upload path."""
    raw = str(path).replace("\\", "/")
    upload_prefix = str(get_settings().UPLOAD_DIR).replace("\\", "/").strip("/")
    if upload_prefix and raw.startswith(upload_prefix + "/"):
        return raw[len(upload_prefix) + 1 :]
    if upload_prefix and f"/{upload_prefix}/" in raw:
        return raw.split(f"/{upload_prefix}/", 1)[1]
    parts = Path(raw).parts
    return "/".join(parts[-2:]) if len(parts) >= 2 else Path(raw).name


def _supabase_headers(key: str, extra: dict[str, str] | None = None) -> dict[str, str]:
    headers = {"apikey": key, "Authorization": f"Bearer {key}"}
    if extra:
        headers.update(extra)
    return headers


def _supabase_upload(
    path: Path, data: bytes, content_type: str = "application/octet-stream"
) -> None:
    cfg = _supabase_config()
    if not cfg:
        return
    base_url, key, bucket = cfg
    obj_key = quote(_storage_key(path), safe="/")
    url = f"{base_url}/storage/v1/object/{bucket}/{obj_key}"
    try:
        res = httpx.post(
            url,
            content=data,
            headers=_supabase_headers(key, {"Content-Type": content_type, "x-upsert": "true"}),
            timeout=30.0,
        )
        if res.status_code >= 400:
            _log.warning("Supabase Storage upload failed (%s): %s", res.status_code, res.text[:200])
    except httpx.HTTPError as exc:
        _log.warning("Supabase Storage upload error: %s", exc)


def _supabase_download(path: Path) -> bool:
    cfg = _supabase_config()
    if not cfg:
        return False
    base_url, key, bucket = cfg
    obj_key = quote(_storage_key(path), safe="/")
    url = f"{base_url}/storage/v1/object/{bucket}/{obj_key}"
    try:
        res = httpx.get(url, headers=_supabase_headers(key), timeout=30.0)
        if res.status_code == 200:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(res.content)
            return True
    except httpx.HTTPError as exc:
        _log.warning("Supabase Storage download error: %s", exc)
    return False


def _supabase_delete(paths: list[Path]) -> None:
    cfg = _supabase_config()
    if not cfg or not paths:
        return
    base_url, key, bucket = cfg
    prefixes = [_storage_key(p) for p in paths]
    url = f"{base_url}/storage/v1/object/{bucket}"
    try:
        httpx.request(
            "DELETE",
            url,
            json={"prefixes": prefixes},
            headers=_supabase_headers(key, {"Content-Type": "application/json"}),
            timeout=15.0,
        )
    except httpx.HTTPError as exc:
        _log.warning("Supabase Storage delete error: %s", exc)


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
    """Save the bytes locally and mirror to Supabase Storage when configured."""
    folder = get_settings().UPLOAD_DIR / str(user_id)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{uuid.uuid4().hex}.{file_type}"
    path.write_bytes(data)
    _supabase_upload(path, data, MIME_TYPES.get(file_type, "application/octet-stream"))
    return path


def write_ocr_sidecar(path: Path, text: str) -> Path:
    """Write an image's extracted OCR text next to it and mirror to Supabase Storage."""
    sidecar = ocr_path(path)
    sidecar.parent.mkdir(parents=True, exist_ok=True)
    sidecar.write_text(text, encoding="utf-8")
    _supabase_upload(sidecar, text.encode("utf-8"), "text/plain; charset=utf-8")
    return sidecar


def ensure_local(storage_path: str | Path) -> Path:
    """Ensure a stored file is present on local disk (pulling from Supabase Storage if needed)."""
    path = Path(storage_path)
    if not path.is_file():
        _supabase_download(path)
    sidecar = ocr_path(path)
    if path.suffix.lower().lstrip(".") in IMAGE_FILE_TYPES and not sidecar.is_file():
        _supabase_download(sidecar)
    return path


def unlink_all(paths: Iterable[str | Path]) -> None:
    """Remove stored bytes and OCR sidecars locally and from Supabase Storage."""
    to_remove: list[Path] = []
    for path in map(Path, paths):
        sidecar = ocr_path(path)
        path.unlink(missing_ok=True)
        sidecar.unlink(missing_ok=True)
        to_remove.extend([path, sidecar])
    _supabase_delete(to_remove)


def book_file_paths(db: Session, book_id: int) -> list[str]:
    """Where a Book's original files are: their rows go with the Book (cascade), the bytes must
    be removed by hand."""
    query = select(StoredFileRow.storage_path).where(StoredFileRow.book_id == book_id)
    return list(db.scalars(query))
