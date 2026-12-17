"""Books API routes (v2, ADR 0020). Owner: Khôi (Knowledge track). Contract: docs/api.md "Books"."""

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, UploadFile
from sqlalchemy.orm import Session

from src.auth.ai_usage import ai_feature
from src.auth.deps import current_user, writable_user
from src.books import (
    files,
    link_preview,
    organize,
    service,
    task_link,  # noqa: F401  registers the A06 retry job
)
from src.books import upload as upload_service
from src.db import get_db
from src.models.schemas import (
    AiFeature,
    Asset,
    BoardState,
    Book,
    BookAiBuildRequest,
    BookCard,
    BookCreate,
    BookGraph,
    BookStatus,
    BookUpdate,
    BookUpload,
    CourseBookCreate,
    OrganizeResult,
    ShelfLayout,
    ShelfLayoutUpdate,
    UploadMode,
)
from src.models.tables import AssetRow, BookRow, UserRow

router = APIRouter(tags=["books"])


@router.post("/books", response_model=Book, status_code=201)
def create_book(
    body: BookCreate, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> BookRow:
    """Create an empty Book; no Course → the Unsorted Course (BOOK)."""
    return service.create_book(db, user, body)


@router.get("/books/link-preview")
def preview_link(
    url: str,
    user: UserRow = Depends(current_user),
) -> dict[str, str]:
    """Fetch public OpenGraph metadata for a Whiteboard link card (SSRF-guarded)."""
    return link_preview.fetch_link_preview(url)


@router.post(
    "/books/upload",
    response_model=BookUpload,
    status_code=201,
    dependencies=[Depends(ai_feature(AiFeature.library))],  # SET-05: count AI use
)
def upload_file(
    background: BackgroundTasks,
    file: UploadFile = File(...),
    mode: UploadMode = Form(UploadMode.new_book),
    book_id: int | None = Form(None),
    asset_id: int | None = Form(None),
    course_id: int | None = Form(None),
    ai_build: bool | None = Form(None),
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> dict:
    """A file → a new Book, new assets in a Book, or more of one asset (A13, WP05)."""
    name = file.filename or ""
    files.book_file_type(name)
    data = file.file.read(files.max_upload_bytes() + 1)  # never more than one byte past the limit
    result = upload_service.upload(
        db, user, name, data, mode, book_id, asset_id, course_id, ai_build=ai_build
    )
    ai_jobs = result.pop("_ai_jobs", None)
    if ai_jobs:
        from src.books.ai_build import fill_chapters_background

        background.add_task(fill_chapters_background, user.id, result["book"].id, ai_jobs)
    pictures = [a.id for a in result["assets"] if getattr(a, "format", None) == "image"]
    if pictures:  # read them right after the reply instead of waiting for the 2-minute job (A03)
        background.add_task(_read_pictures, db.get_bind(), user.id, pictures)
    return result


@router.post("/books/{book_id}/files", response_model=Asset, status_code=201)
def attach_book_file(
    book_id: int,
    file: UploadFile = File(...),
    title: str | None = Form(None),
    description: str = Form(""),
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> AssetRow:
    """Attach a study document directly as one downloadable File card in a Book (v2.24)."""
    name = file.filename or ""
    files.doc_card_file_type(name)
    data = file.file.read(files.max_upload_bytes() + 1)
    return upload_service.attach_file(db, user, book_id, name, data, title, description)


@router.post("/books/{book_id}/ai-build", response_model=list[Asset], status_code=201)
def ai_build_book(
    book_id: int,
    background: BackgroundTasks,
    body: BookAiBuildRequest | None = None,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> list[AssetRow]:
    """Build/rebuild a Book's whiteboard from file, or supplement (append) cards with AI."""
    from src.books.ai_build import (
        fill_chapters_background,
        rebuild_book_from_files,
        supplement_book_with_ai,
    )

    req = body or BookAiBuildRequest()
    if req.mode == "append":
        return supplement_book_with_ai(db, user, book_id, req.instruction)
    created, ai_jobs = rebuild_book_from_files(db, user, book_id)
    if ai_jobs:
        background.add_task(fill_chapters_background, user.id, book_id, ai_jobs)
    return created


def _read_pictures(bind, user_id: int, asset_ids: list[int]) -> None:
    """OCR, then AI when OCR is missing or unsure, for pictures just uploaded (A03). A failure
    leaves the picture to the background job."""
    from src.books import ocr

    with Session(bind=bind) as db:
        user = db.get(UserRow, user_id)
        for asset_id in asset_ids:
            try:
                ocr.read_asset(db, user, asset_id, only_new=True)
            except Exception:  # noqa: BLE001 - the job tries again later
                db.rollback()


@router.post("/books/from-course", response_model=BookUpload, status_code=201)
def save_course(
    body: CourseBookCreate,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> dict:
    """Save a web course as a Book, one asset per chapter (A13, CHT-16, WP05)."""
    return upload_service.book_from_course(db, user, body)


@router.get("/books", response_model=list[Book])
def list_books(
    course_id: int | None = None,
    status: BookStatus | None = None,
    trash: bool = False,
    include_archived: bool = False,
    sort: service.Sort = "deadline",
    user: UserRow = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[BookRow]:
    """The student's Books; `trash=true` lists the trash instead (BOOK)."""
    return service.list_books(db, user, course_id, status, trash, include_archived, sort)


@router.get("/books/cards", response_model=list[BookCard])
def list_book_cards(
    course_id: int | None = None,
    sort: service.Sort = "deadline",
    user: UserRow = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[BookCard]:
    """Book cards for the Dashboard and a Course's Books tab (BOOK)."""
    books = service.list_books(db, user, course_id, sort=sort)
    return [service.book_card(db, user, b) for b in books]


@router.get("/books/shelf", response_model=ShelfLayout)
def get_books_shelf(
    user: UserRow = Depends(current_user),
    db: Session = Depends(get_db),
) -> ShelfLayout:
    """Multi-wing 3D bookshelf placements for the student's visible Books (BOOK)."""
    return service.get_shelf_layout(db, user)


@router.patch("/books/shelf", response_model=ShelfLayout)
def update_books_shelf(
    body: ShelfLayoutUpdate,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> ShelfLayout:
    """Persist moves or swaps of Books across bays and Gallery Wings (BOOK)."""
    return service.update_shelf_layout(db, user, body)


@router.get("/books/{book_id}", response_model=Book)
def get_book(
    book_id: int, user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> BookRow:
    """One Book (BOOK)."""
    book = service.get_book_for(db, user, book_id)
    if service.refresh_status(db, book):
        db.commit()
    return book


@router.get("/books/{book_id}/card", response_model=BookCard)
def get_book_card(
    book_id: int, user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> BookCard:
    """One Book's card (BOOK)."""
    book = service.get_book_for(db, user, book_id)
    if service.refresh_status(db, book):
        db.commit()
    return service.book_card(db, user, book)


@router.patch("/books/{book_id}", response_model=Book)
def update_book(
    book_id: int,
    body: BookUpdate,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> BookRow:
    """Edit a Book: name, Course, deadline, schedule choice, page settings, board (BOOK)."""
    return service.update_book(db, user, book_id, body)


@router.delete("/books/{book_id}", status_code=204)
def delete_book(
    book_id: int, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> None:
    """Move a Book to the trash for 30 days (BOOK)."""
    service.trash_book(db, user, book_id)


@router.post("/books/{book_id}/restore", response_model=Book)
def restore_book(
    book_id: int, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> BookRow:
    """Take a Book back out of the trash (BOOK)."""
    return service.restore_book(db, user, book_id)


@router.post("/books/{book_id}/done", response_model=Book)
def mark_book_done(
    book_id: int, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> BookRow:
    """The done button: the flag totals the Book's stars (BOOK)."""
    return service.mark_done(db, user, book_id)


@router.post("/books/{book_id}/organize", response_model=OrganizeResult)
def organize_book(
    book_id: int,
    suggest_arrows: bool = True,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> OrganizeResult:
    """The Organize button: layout (and optional suggested arrows), applied at once (A02, WP13)."""
    return organize.organize(db, user, book_id, suggest_arrows_flag=suggest_arrows)


@router.post("/books/{book_id}/organize/undo", response_model=BoardState)
def undo_organize(
    book_id: int, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> BoardState:
    """Undo the last Organize exactly; arrows drawn since stay (A02, WP13)."""
    return organize.undo(db, user, book_id)


@router.get("/books/{book_id}/graph", response_model=BookGraph)
def book_graph(
    book_id: int, user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> BookGraph:
    """The Book's graph view: assets with positions, groups, key terms, and arrows (A02, WP13)."""
    return organize.graph(db, user, book_id)
