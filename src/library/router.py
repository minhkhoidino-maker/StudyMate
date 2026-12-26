"""Library API routes. Owner: member 3. Contract: docs/api.md."""

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from src.auth.ai_usage import ai_feature
from src.auth.deps import current_user, writable_user
from src.books.files import ensure_local, max_upload_bytes, storage_usage
from src.core.errors import AppError
from src.db import get_db
from src.library import service
from src.models.schemas import (
    IMAGE_FILE_TYPES,
    AiFeature,
    FileCheatSheet,
    FileCheatSheetUpdate,
    FileSummary,
    PageText,
    Source,
    StorageUsage,
    StoredFile,
    StoredFileUpdate,
)
from src.models.tables import StoredFileRow, UserRow

INLINE_FILE_TYPES = ("pdf", *IMAGE_FILE_TYPES)  # shown in the viewer, never HTML or Office files

router = APIRouter(
    tags=["library"],
    dependencies=[Depends(ai_feature(AiFeature.library))],  # SET-05: count AI use
)


@router.post("/files", response_model=StoredFile, status_code=202)
async def upload_file(
    background: BackgroundTasks,
    file: UploadFile = File(...),
    course_id: int | None = Form(None),
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> StoredFileRow:
    """Upload a file; it is processed in the background (LIB-01, LIB-02)."""
    service.file_type_of(file.filename or "")
    data = await file.read(max_upload_bytes() + 1)  # never read more than one byte past the limit
    row = service.save_upload(db, user, file.filename or "", data, course_id)
    background.add_task(service.process_file, row.id)
    return row


@router.get("/files", response_model=list[StoredFile])
def list_files(
    course_id: int | None = None,
    tag: str | None = None,
    user: UserRow = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[StoredFileRow]:
    """List own files, with files needing review prioritized at the top (LIB-04)."""
    return service.list_files(db, user, course_id, tag)


@router.get("/files/{file_id}", response_model=StoredFile)
def get_file(
    file_id: int, user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> StoredFileRow:
    """One file's metadata and status (LIB-05)."""
    return service.readable_file(db, user, file_id)


@router.post("/files/{file_id}/open", response_model=StoredFile)
def open_file(
    file_id: int, user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> StoredFileRow:
    """Record that a file was opened, resetting its review reminder (LIB-05)."""
    return service.mark_file_opened(db, user, file_id)


@router.patch("/files/{file_id}", response_model=StoredFile)
def update_file(
    file_id: int,
    body: StoredFileUpdate,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> StoredFileRow:
    """Rename or tag a file (LIB-04, LIB-07; folders went in v2, D25)."""
    return service.update_file(db, user, file_id, body)


@router.delete("/files/{file_id}", status_code=204)
def delete_file(
    file_id: int, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> None:
    """Delete a file with its chunks and index rows (LIB-07)."""
    service.delete_file(db, user, file_id)


@router.get("/files/{file_id}/download", response_class=FileResponse)
def download_file(
    file_id: int,
    inline: bool = Query(False),
    user: UserRow = Depends(current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    """Original bytes, for download and the PDF viewer (LIB-05, LIB-07).

    `inline=true` lets the viewer show a PDF or photo in the page; a file sent as an attachment
    is saved by the browser instead, which left the viewer's frame empty. Other types stay
    attachments.
    """
    row = service.readable_file(db, user, file_id)
    path = ensure_local(row.storage_path)
    if not path.is_file():
        raise AppError("NOT_FOUND", "File content is not available on this server", 404)
    show = inline and row.file_type in INLINE_FILE_TYPES
    return FileResponse(
        path,
        filename=row.name,
        content_disposition_type="inline" if show else "attachment",
    )


@router.get("/files/{file_id}/pages/{page}", response_model=PageText)
def get_page(
    file_id: int,
    page: int,
    user: UserRow = Depends(current_user),
    db: Session = Depends(get_db),
) -> PageText:
    """Extracted text of one page (LIB-05, CHT-03)."""
    return service.page_text(db, user, file_id, page)


@router.post("/files/{file_id}/retry", response_model=StoredFile, status_code=202)
def retry_file(
    file_id: int,
    background: BackgroundTasks,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> StoredFileRow:
    """Process a failed file again (LIB-02)."""
    row = service.retry_file(db, user, file_id)
    background.add_task(service.process_file, row.id)
    return row


@router.get("/files/{file_id}/summary", response_model=FileSummary)
def get_summary(
    file_id: int, user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> FileSummary:
    """Five bullets and ten key terms with pages (LIB-08)."""
    return service.file_summary(db, user, file_id)


@router.get("/files/{file_id}/cheat-sheet", response_model=FileCheatSheet)
def get_cheat_sheet(
    file_id: int, user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> FileCheatSheet:
    """Extracted LaTeX formulas and key definitions for quick reference (LIB-08)."""
    return service.file_cheat_sheet(db, user, file_id)


@router.patch("/files/{file_id}/cheat-sheet", response_model=FileCheatSheet)
def update_cheat_sheet(
    file_id: int,
    body: FileCheatSheetUpdate,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> FileCheatSheet:
    """Manually add or remove formulas and definitions in a file's cheat sheet (LIB-08)."""
    return service.update_file_cheat_sheet(db, user, file_id, body)


@router.get("/storage", response_model=StorageUsage)
def get_storage_usage(
    user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> StorageUsage:
    """Storage used vs quota (LIB-09)."""
    return storage_usage(db, user)


@router.get("/chunks/{chunk_id}", response_model=Source)
def get_chunk_source(
    chunk_id: int, user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> Source:
    """Where a passage comes from: file, page, snippet (EXM-10, CHT-03)."""
    return service.chunk_source(db, user, chunk_id)
