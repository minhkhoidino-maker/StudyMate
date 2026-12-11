"""Books (v2, ADR 0020): a study place for one subject, made of assets on a whiteboard.

Spec: docs/v2/02 Core objects/Book.md. A Book belongs to a Course; a Book with no fitting Course
goes to the student's "Unsorted" Course. Closed, a Book is a card ("description paper"); a deleted
Book stays in the trash for 30 days. Every route reaches a Book only through `get_book_for`
(seam S2): owner-only now, roles come with sharing (WP17).
"""

from datetime import datetime, timedelta
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.books.files import book_file_paths, unlink_all
from src.core import jobs
from src.core.errors import AppError
from src.db import utcnow
from src.models.schemas import BookCard, BookCreate, BookSource, BookStatus, BookUpdate
from src.models.tables import (
    AssetRow,
    BookMemberRow,
    BookRow,
    CourseRow,
    StarEventRow,
    TaskRow,
    UserRow,
)

TRASH_DAYS = 30  # Book note: the trash keeps a deleted Book for 30 days
UNSORTED_CODE = "UNS"
UNSORTED_NAME = {"vi": "Chưa phân loại", "en": "Unsorted"}
Need = Literal["view", "edit", "owner"]
Sort = Literal["deadline", "created", "name"]


# --- Courses -----------------------------------------------------------------------------------


def unsorted_course(db: Session, user: UserRow) -> CourseRow:
    """The student's "Unsorted" Course, created the first time it is needed (BOOK, Book note)."""
    course = db.scalar(
        select(CourseRow).where(CourseRow.user_id == user.id, CourseRow.unsorted.is_(True))
    )
    if course is None:
        course = CourseRow(
            user_id=user.id,
            code=UNSORTED_CODE,
            name=UNSORTED_NAME.get(user.language, UNSORTED_NAME["en"]),
            color="#8A8F98",
            unsorted=True,
        )
        db.add(course)
        db.flush()
    return course


def owned_course(db: Session, user: UserRow, course_id: int | None) -> CourseRow:
    """The student's Course, or the Unsorted Course when `course_id` is None; else 404."""
    if course_id is None:
        return unsorted_course(db, user)
    course = db.get(CourseRow, course_id)
    if course is None or course.user_id != user.id:
        raise AppError("NOT_FOUND", "Course not found", 404)
    return course


# --- Access (seam S2) --------------------------------------------------------------------------


def get_book_for(
    db: Session,
    user: UserRow,
    book_id: int,
    need: Need = "view",
    include_deleted: bool = False,
) -> BookRow:
    """The Book if `user` may `need` it, else 404 — not found and "someone else's" look the
    same (AGENTS.md 5.2). Seam S2: owner-only until sharing (WP17) adds editor/viewer roles.
    A Book in the trash is reachable only with `include_deleted` (restore)."""
    book = db.get(BookRow, book_id)
    if book is None or book.user_id != user.id:
        raise AppError("NOT_FOUND", "Book not found", 404)
    if book.deleted_at is not None and not include_deleted:
        raise AppError("NOT_FOUND", "Book not found", 404)
    return book


# --- Status and the flag -----------------------------------------------------------------------


def _aware(value: datetime | None) -> datetime | None:
    if value is not None and value.tzinfo is None:  # SQLite drops the timezone on some paths
        from datetime import UTC

        return value.replace(tzinfo=UTC)
    return value


def book_stars(db: Session, user_id: int, book_id: int) -> float:
    """Stars one student earned in one Book (A15 events; private to that student)."""
    total = db.scalar(
        select(func.coalesce(func.sum(StarEventRow.amount), 0)).where(
            StarEventRow.user_id == user_id, StarEventRow.book_id == book_id
        )
    )
    return float(total or 0)


def close_flag(db: Session, book: BookRow, status: BookStatus, now: datetime) -> None:
    """The flag (Book note): at done or late, total the owner's stars in the Book. Late never
    takes stars away; it only labels the card."""
    book.status = status.value
    book.finished_at = book.finished_at or now
    book.stars_total = book_stars(db, book.user_id, book.id)


def refresh_status(db: Session, book: BookRow, now: datetime | None = None) -> bool:
    """Deadline passed and not done → late (flag closes); deadline moved later → active again.
    Returns True when something changed (the caller commits)."""
    now = now or utcnow()
    deadline = _aware(book.deadline)
    if book.status == BookStatus.done.value:
        return False
    if deadline is not None and deadline <= now:
        if book.status != BookStatus.late.value:
            close_flag(db, book, BookStatus.late, now)
            return True
        return False
    if book.status == BookStatus.late.value:  # the student moved the deadline: open again
        book.status, book.finished_at = BookStatus.active.value, None
        return True
    return False


# --- CRUD --------------------------------------------------------------------------------------


def create_book(
    db: Session,
    user: UserRow,
    body: BookCreate,
    source: BookSource = BookSource.manual,
    commit: bool = True,
) -> BookRow:
    """Create an empty Book; no Course → the Unsorted Course (BOOK)."""
    course = owned_course(db, user, body.course_id)
    data = body.model_dump(exclude={"course_id"})
    book = BookRow(user_id=user.id, course_id=course.id, source=source.value, **data)
    db.add(book)
    db.flush()
    refresh_status(db, book)
    if commit:
        db.commit()
    return book


def list_books(
    db: Session,
    user: UserRow,
    course_id: int | None = None,
    status: BookStatus | None = None,
    include_deleted: bool = False,
    include_archived: bool = False,
    sort: Sort = "deadline",
) -> list[BookRow]:
    """The student's Books. Trashed Books only with `include_deleted` (the trash view); Books
    of archived Courses only with `include_archived` (the archive), like their tasks (BOOK)."""
    query = select(BookRow).join(CourseRow, CourseRow.id == BookRow.course_id)
    query = query.where(BookRow.user_id == user.id)
    if course_id is not None:
        query = query.where(BookRow.course_id == course_id)
    if include_deleted:
        query = query.where(BookRow.deleted_at.is_not(None))
    else:
        query = query.where(BookRow.deleted_at.is_(None))
    if not include_archived:
        query = query.where(CourseRow.archived.is_(False))
    books = list(db.scalars(query))
    changed = [b for b in books if refresh_status(db, b)]
    if changed:
        db.commit()
    if status is not None:
        books = [b for b in books if b.status == status.value]
    far = datetime.max.replace(tzinfo=_aware(utcnow()).tzinfo)
    keys = {
        "deadline": lambda b: (_aware(b.deadline) or far, _aware(b.created_at), b.id),
        "created": lambda b: (-(_aware(b.created_at).timestamp()), b.id),
        "name": lambda b: (b.name.lower(), b.id),
    }
    return sorted(books, key=keys[sort])


def update_book(db: Session, user: UserRow, book_id: int, body: BookUpdate) -> BookRow:
    """Edit a Book; done and late Books stay editable (Book note). `course_id: null` moves the
    Book to the Unsorted Course."""
    book = get_book_for(db, user, book_id, "edit")
    changes = body.model_dump(exclude_unset=True)
    if "course_id" in changes:
        book.course_id = owned_course(db, user, changes.pop("course_id")).id
    if "board" in changes and changes["board"] is not None:
        changes["board"] = body.board.model_dump(mode="json")
    for field, value in changes.items():
        setattr(book, field, value)
    refresh_status(db, book)
    db.commit()
    return book


def trash_book(db: Session, user: UserRow, book_id: int) -> None:
    """Move a Book to the trash for 30 days (only the owner may)."""
    book = get_book_for(db, user, book_id, "owner")
    book.deleted_at = utcnow()
    db.commit()


def restore_book(db: Session, user: UserRow, book_id: int) -> BookRow:
    """Take a Book back out of the trash (idempotent)."""
    book = get_book_for(db, user, book_id, "owner", include_deleted=True)
    book.deleted_at = None
    db.commit()
    return book


def mark_done(db: Session, user: UserRow, book_id: int) -> BookRow:
    """The done button: the flag closes and totals the Book's stars (Book note)."""
    book = get_book_for(db, user, book_id, "edit")
    if book.status != BookStatus.done.value:
        book.finished_at = None  # a late Book finished now: its finish time is now
        close_flag(db, book, BookStatus.done, utcnow())
        db.commit()
    return book


# --- The card ----------------------------------------------------------------------------------


def book_card(db: Session, user: UserRow, book: BookRow) -> BookCard:
    """The closed Book as a "description paper" (Book note, answer sheet #10)."""
    course = db.get(CourseRow, book.course_id)
    assets = list(
        db.scalars(
            select(AssetRow).where(AssetRow.book_id == book.id, AssetRow.deleted_at.is_(None))
        )
    )
    done = sum(1 for a in assets if a.done)
    minutes_left = sum(
        float((a.measure or {}).get("completion_minutes", 0) or 0) for a in assets if not a.done
    )
    linked = db.scalar(select(func.count(TaskRow.id)).where(TaskRow.book_id == book.id)) or 0
    members = (
        db.scalar(select(func.count(BookMemberRow.id)).where(BookMemberRow.book_id == book.id)) or 0
    )
    if book.user_id == user.id:
        scheduled = book.schedule
    else:  # a classmate's own choice (WP17)
        member = db.scalar(
            select(BookMemberRow).where(
                BookMemberRow.book_id == book.id, BookMemberRow.user_id == user.id
            )
        )
        scheduled = bool(member and member.schedule)
    return BookCard(
        book=book,
        course_code=course.code,
        course_name=course.name,
        course_color=course.color,
        assets_count=len(assets),
        assets_done=done,
        percent_studied=round(100 * done / len(assets), 1) if assets else 0,
        minutes_left=round(minutes_left, 1),
        stars=book_stars(db, user.id, book.id),
        linked_tasks=linked,
        scheduled=scheduled,
        members_count=members,
    )


# --- Lazy job: empty the trash -----------------------------------------------------------------


@jobs.register("books.purge_trash", every=timedelta(hours=6))
def purge_trash(db: Session, user: UserRow, now: datetime) -> None:
    """Delete for good the student's Books that sat in the trash for 30 days, with their assets
    and original files (cascade). Stars stay: they are effort and are never taken back (Star
    note)."""
    cutoff = now - timedelta(days=TRASH_DAYS)
    old = db.scalars(
        select(BookRow).where(
            BookRow.user_id == user.id,
            BookRow.deleted_at.is_not(None),
            BookRow.deleted_at <= cutoff,
        )
    ).all()
    paths = [path for book in old for path in book_file_paths(db, book.id)]
    for book in old:
        db.delete(book)
    if old:
        db.commit()
        unlink_all(paths)
