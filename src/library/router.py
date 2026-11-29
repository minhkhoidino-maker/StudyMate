"""Library API routes. Owner: member 3. Contract: docs/api.md."""

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from src.auth.ai_usage import ai_feature
from src.auth.deps import current_user, writable_user
from src.core.config import get_settings
from src.db import get_db
from src.library import service
from src.models.schemas import (
    IMAGE_FILE_TYPES,
    MAX_FILE_BYTES,
    AiFeature,
    FileCheatSheet,
    FileCheatSheetUpdate,
    FileSummary,
    Folder,
    FolderCreate,
    PageText,
    SearchHit,
    Source,
    StorageUsage,
    StoredFile,
    StoredFileUpdate,
)
from src.models.tables import FolderRow, StoredFileRow, UserRow
from src.retrieval.search import search

INLINE_FILE_TYPES = ("pdf", *IMAGE_FILE_TYPES)  # shown in the viewer, never HTML or Office files

router = APIRouter(
    tags=["library"],
    dependencies=[Depends(ai_feature(AiFeature.library))],  # SET-05: count AI use
)


@router.get("/folders", response_model=list[Folder])
def get_folders(
    user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> list[FolderRow]:
    """List folders (LIB-04)."""
    return service.list_folders(db, user)


@router.post("/folders", response_model=Folder, status_code=201)
def create_folder(
    body: FolderCreate, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> FolderRow:
    """Create a folder (LIB-04)."""
    return service.create_folder(db, user, body)


@router.patch("/folders/{folder_id}", response_model=Folder)
def update_folder(
    folder_id: int,
    body: FolderCreate,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> FolderRow:
    """Rename a folder (LIB-04)."""
    return service.update_folder(db, user, folder_id, body)


@router.delete("/folders/{folder_id}", status_code=204)
def delete_folder(
    folder_id: int,
    files: str = "move_to_root",
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> None:
    """Delete a folder; files move to the root or are deleted (LIB-04)."""
    service.delete_folder(db, user, folder_id, files)


@router.post("/files", response_model=StoredFile, status_code=202)
async def upload_file(
    background: BackgroundTasks,
    file: UploadFile = File(...),
    folder_id: int | None = Form(None),
    course_id: int | None = Form(None),
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> StoredFileRow:
    """Upload a file; it is processed in the background (LIB-01, LIB-02)."""
    service.file_type_of(file.filename or "")
    limit = min(MAX_FILE_BYTES, get_settings().MAX_FILE_MB * 1024 * 1024)
    data = await file.read(limit + 1)  # never read more than one byte past the limit
    row = service.save_upload(db, user, file.filename or "", data, folder_id, course_id)
    background.add_task(service.process_file, row.id)
    return row


@router.get("/files", response_model=list[StoredFile])
def list_files(
    folder_id: int | None = None,
    course_id: int | None = None,
    tag: str | None = None,
    user: UserRow = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[StoredFileRow]:
    """List own files, with files needing review prioritized at the top (LIB-04)."""
    return service.list_files(db, user, folder_id, course_id, tag)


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
    """Rename, move or tag a file (LIB-04, LIB-07)."""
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
    show = inline and row.file_type in INLINE_FILE_TYPES
    return FileResponse(
        row.storage_path,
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


@router.get("/search", response_model=list[SearchHit])
def search_files(
    q: str = Query(min_length=1, max_length=500),
    course_id: int | None = None,
    file_type: str | None = None,
    tag: str | None = None,
    limit: int = Query(10, ge=1, le=50),
    user: UserRow = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[SearchHit]:
    """Ranked passages from the user's files (LIB-06)."""
    return search(db, user.id, q, limit, course_id=course_id, file_type=file_type, tag=tag)


@router.get("/storage", response_model=StorageUsage)
def get_storage_usage(
    user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> StorageUsage:
    """Storage used vs quota (LIB-09)."""
    return service.storage_usage(db, user)


@router.get("/chunks/{chunk_id}", response_model=Source)
def get_chunk_source(
    chunk_id: int, user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> Source:
    """Where a passage comes from: file, page, snippet (EXM-10, CHT-03)."""
    return service.chunk_source(db, user, chunk_id)
