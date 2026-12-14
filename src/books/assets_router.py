"""Asset API routes (v2, ADR 0020). Owner: Khôi (Knowledge). Contract: docs/api.md "Assets"."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from src.auth.deps import current_user, writable_user
from src.books import assets as service
from src.books import ocr, organize
from src.db import get_db
from src.models.schemas import (
    Asset,
    AssetCopy,
    AssetCreate,
    AssetLink,
    AssetLinkCreate,
    AssetUpdate,
    AssetVersion,
    ComparisonGrade,
    ComparisonGradeRequest,
    CsvImport,
    LinkAssetCreate,
    RelatedAsset,
    SearchHit,
    SessionNoteCreate,
)
from src.models.tables import AssetLinkRow, AssetRow, AssetVersionRow, UserRow
from src.retrieval.assets import search_assets

router = APIRouter(tags=["assets"])


@router.get("/assets/search", response_model=list[SearchHit])
def search(
    q: str,
    book_id: list[int] | None = Query(None),
    asset_id: list[int] | None = Query(None),
    course_id: int | None = None,
    limit: int = Query(6, ge=1, le=20),
    user: UserRow = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[SearchHit]:
    """Passages of the student's assets for a query, varied by MMR, with the asset and the source
    file page (A19, v2 WP13)."""
    return search_assets(db, user.id, q, limit, asset_id, book_id, course_id)


@router.post("/assets/{asset_id}/read", response_model=Asset)
def read_picture(
    asset_id: int, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> AssetRow:
    """Read a picture asset now: local OCR (PaddleOCR + VietOCR), AI only when OCR gives up or
    is unsure (A03, v2 WP19). Pictures are also read on their own by a lazy job."""
    return ocr.read_asset(db, user, asset_id)


@router.get("/assets/{asset_id}/related", response_model=list[RelatedAsset])
def related(
    asset_id: int, user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> list[RelatedAsset]:
    """The assets most like this one in its Book (A02, v2 WP13)."""
    return organize.related(db, user, asset_id)


@router.get("/books/{book_id}/assets", response_model=list[Asset])
def list_assets(
    book_id: int,
    trash: bool = False,
    user: UserRow = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[AssetRow]:
    """The Book's assets; `trash=true` lists its trash (AST)."""
    return service.list_assets(db, user, book_id, trash)


@router.post("/books/{book_id}/assets", response_model=Asset, status_code=201)
def create_asset(
    book_id: int,
    body: AssetCreate,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> AssetRow:
    """Create an asset in any format (AST)."""
    return service.create_asset(db, user, book_id, body)


@router.post("/books/{book_id}/assets/link", response_model=Asset, status_code=201)
def create_link_asset(
    book_id: int,
    body: LinkAssetCreate,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> AssetRow:
    """A pasted web link becomes a Links asset (AST)."""
    return service.link_asset(db, user, book_id, body)


@router.post("/books/{book_id}/assets/import-csv", response_model=Asset, status_code=201)
def import_cards(
    book_id: int,
    body: CsvImport,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> AssetRow:
    """Anki / Quizlet export → a flash-card asset (AST)."""
    return service.import_csv(db, user, book_id, body)


@router.get("/assets/{asset_id}", response_model=Asset)
def get_asset(
    asset_id: int, user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> AssetRow:
    """One asset (AST)."""
    return service.get_asset_for(db, user, asset_id)


@router.patch("/assets/{asset_id}", response_model=Asset)
def update_asset(
    asset_id: int,
    body: AssetUpdate,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> AssetRow:
    """Edit an asset; title or content changes save a new version (AST)."""
    return service.update_asset(db, user, asset_id, body)


@router.post("/assets/{asset_id}/grade", response_model=ComparisonGrade)
def grade_comparison(
    asset_id: int,
    body: ComparisonGradeRequest,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> ComparisonGrade:
    """Grade the panels of a comparison against its reference panel (A16, WP07)."""
    from src.practice.comparison import grade_asset

    return grade_asset(db, user, asset_id, body)


@router.delete("/assets/{asset_id}", status_code=204)
def delete_asset(
    asset_id: int, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> None:
    """Move an asset to the trash (AST)."""
    service.trash_asset(db, user, asset_id)


@router.post("/assets/{asset_id}/restore", response_model=Asset)
def restore_asset(
    asset_id: int, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> AssetRow:
    """Take an asset out of the trash (AST)."""
    return service.restore_asset(db, user, asset_id)


@router.get("/assets/{asset_id}/versions", response_model=list[AssetVersion])
def list_versions(
    asset_id: int, user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> list[AssetVersionRow]:
    """The asset's saved versions, newest first (AST)."""
    return service.list_versions(db, user, asset_id)


@router.post("/assets/{asset_id}/versions/{version}/restore", response_model=Asset)
def restore_version(
    asset_id: int,
    version: int,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> AssetRow:
    """Bring back an older version, saved as a new one (AST)."""
    return service.restore_version(db, user, asset_id, version)


@router.post("/assets/{asset_id}/copy", response_model=Asset, status_code=201)
def copy_asset(
    asset_id: int,
    body: AssetCopy,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> AssetRow:
    """Copy an asset into another Book (AST)."""
    return service.copy_asset(db, user, asset_id, body.book_id)


@router.post("/assets/{asset_id}/ai-notes/{note_id}/accept", response_model=Asset)
def accept_ai_note(
    asset_id: int,
    note_id: str,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> AssetRow:
    """Move a note from the AI column into the content, as a new version (AST)."""
    return service.accept_note(db, user, asset_id, note_id)


@router.post("/assets/{asset_id}/expand", response_model=Asset, status_code=201)
def expand_asset(
    asset_id: int,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> AssetRow:
    """Expand a thin note or slide into a detailed AI study note card (keeps original)."""
    return service.expand_asset(db, user, asset_id)


@router.post("/assets/{asset_id}/ai-rewrite", response_model=Asset)
def ai_rewrite_asset(
    asset_id: int,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> AssetRow:
    """Re-run AI formatting & enrichment for one chapter card from its source file pages."""
    from src.books.ai_build import rewrite_asset_with_ai

    return rewrite_asset_with_ai(db, user, asset_id)


@router.get("/books/{book_id}/links", response_model=list[AssetLink])
def list_links(
    book_id: int, user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> list[AssetLinkRow]:
    """The Book's arrows (AST)."""
    return service.list_links(db, user, book_id)


@router.post("/books/{book_id}/links", response_model=AssetLink, status_code=201)
def create_link(
    book_id: int,
    body: AssetLinkCreate,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> AssetLinkRow:
    """Draw an arrow between two assets of the Book, with an optional label (AST)."""
    return service.create_link(db, user, book_id, body)


@router.delete("/links/{link_id}", status_code=204)
def delete_link(
    link_id: int, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> None:
    """Remove an arrow (AST)."""
    service.delete_link(db, user, link_id)


@router.post("/sessions/{session_id}/note", response_model=Asset, status_code=201)
def create_session_note(
    session_id: int,
    body: SessionNoteCreate,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> AssetRow:
    """The "Session note" button after a mission → a Text box asset (AST)."""
    return service.session_note(db, user, session_id, body.text)
