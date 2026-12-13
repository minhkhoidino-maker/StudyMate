"""Books API routes (v2, ADR 0020). Owner: Khôi (Knowledge track). Contract: docs/api.md "Books"."""

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, UploadFile
from sqlalchemy.orm import Session

from src.auth.ai_usage import ai_feature
from src.auth.deps import current_user, writable_user
from src.books import (
    files,
    organize,
    service,
    sharing,
    task_link,  # noqa: F401  registers the A06 retry job
)
from src.books import upload as upload_service
from src.db import get_db
from src.models.schemas import (
    AiFeature,
    BoardState,
    Book,
    BookCard,
    BookCreate,
    BookGraph,
    BookMember,
    BookMemberCreate,
    BookMemberUpdate,
    BookStatus,
    BookUpdate,
    BookUpload,
    CourseBookCreate,
    MemberSchedule,
    OrganizeResult,
    ShelfLayout,
    ShelfLayoutUpdate,
    UploadMode,
)
from src.models.tables import BookRow, UserRow

router = APIRouter(tags=["books"])


@router.post("/books", response_model=Book, status_code=201)
def create_book(
    body: BookCreate, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> BookRow:
    """Create an empty Book; no Course → the Unsorted Course (BOOK)."""
    return service.create_book(db, user, body)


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
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> dict:
    """A file → a new Book, new assets in a Book, or more of one asset (A13, WP05)."""
    name = file.filename or ""
    files.book_file_type(name)
    data = file.file.read(files.max_upload_bytes() + 1)  # never more than one byte past the limit
    result = upload_service.upload(db, user, name, data, mode, book_id, asset_id, course_id)
    pictures = [a.id for a in result["assets"] if getattr(a, "format", None) == "image"]
    if pictures:  # read them right after the reply instead of waiting for the 2-minute job (A03)
        background.add_task(_read_pictures, db.get_bind(), user.id, pictures)
    return result


def _read_pictures(bind, user_id: int, asset_ids: list[int]) -> None:
    """OCR, then AI when OCR is missing or unsure, for pictures just uploaded (A03). A failure
    leaves the picture to the background job."""
    from src.books import ocr

    with Session(bind=bind) as db:
        user = db.get(UserRow, user_id)
        for asset_id in asset_ids:
            try:
                ocr.read_asset(db, user, asset_id)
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
    book_id: int, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> OrganizeResult:
    """The Organize button: suggested arrows, groups and a layout, applied at once (A02, WP13)."""
    return organize.organize(db, user, book_id)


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


@router.get("/books/{book_id}/members", response_model=list[BookMember])
def list_members(
    book_id: int, user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> list[BookMember]:
    """The owner first, then the members, oldest first (sharing, WP17)."""
    return sharing.members(db, user, book_id)


@router.post("/books/{book_id}/members", response_model=BookMember, status_code=201)
def invite_member(
    book_id: int,
    body: BookMemberCreate,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> BookMember:
    """The owner shares the Book with a classmate by email (sharing, WP17)."""
    return sharing.invite(db, user, book_id, body)


@router.patch("/books/{book_id}/members/{member_user_id}", response_model=BookMember)
def set_member_role(
    book_id: int,
    member_user_id: int,
    body: BookMemberUpdate,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> BookMember:
    """The owner makes a member an editor or a viewer (sharing, WP17)."""
    return sharing.set_role(db, user, book_id, member_user_id, body.role)


@router.delete("/books/{book_id}/members/{member_user_id}", status_code=204)
def remove_member(
    book_id: int,
    member_user_id: int,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> None:
    """The owner removes a member, or a member leaves; the owner leaving hands the Book to the
    longest-standing editor (sharing, WP17)."""
    sharing.remove(db, user, book_id, member_user_id)


@router.put("/books/{book_id}/my-schedule", response_model=BookMember)
def set_my_schedule(
    book_id: int,
    body: MemberSchedule,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> BookMember:
    """Each member chooses whether to schedule a shared Book for themself (sharing, WP17)."""
    return sharing.set_my_schedule(db, user, book_id, body.schedule)
