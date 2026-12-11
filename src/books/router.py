"""Books API routes (v2, ADR 0020). Owner: Khôi (Knowledge track). Contract: docs/api.md "Books"."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from src.auth.deps import current_user, writable_user
from src.books import service
from src.db import get_db
from src.models.schemas import Book, BookCard, BookCreate, BookStatus, BookUpdate
from src.models.tables import BookRow, UserRow

router = APIRouter(tags=["books"])


@router.post("/books", response_model=Book, status_code=201)
def create_book(
    body: BookCreate, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> BookRow:
    """Create an empty Book; no Course → the Unsorted Course (BOOK)."""
    return service.create_book(db, user, body)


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
