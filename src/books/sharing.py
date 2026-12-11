"""Sharing a Book with classmates (v2 WP17, Book note "Sharing — edit together").

Roles: the **owner** (`Book.user_id`) invites, changes roles and deletes; **editors** edit;
**viewers** read and study. Each member chooses whether to schedule the Book and has their own
stars, progress and weak points (all of those are per user already). When the owner leaves or
deletes their account, ownership passes to the longest-standing editor. AI used inside a shared
Book is the asking member's own (the provider chain reads the user of the request).
"""

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from src.core.errors import AppError
from src.models.schemas import BookMember, BookMemberCreate, BookRole, NotificationType
from src.models.tables import BookMemberRow, BookRow, UserRow

RANK = {BookRole.viewer.value: 1, BookRole.editor.value: 2, BookRole.owner.value: 3}
NEED_RANK = {"view": 1, "edit": 2, "owner": 3}


def role_of(db: Session, user: UserRow, book: BookRow) -> str | None:
    """The user's role in a Book, or None."""
    if book.user_id == user.id:
        return BookRole.owner.value
    row = db.scalar(
        select(BookMemberRow).where(
            BookMemberRow.book_id == book.id, BookMemberRow.user_id == user.id
        )
    )
    return row.role if row else None


def allowed(db: Session, user: UserRow, book: BookRow, need: str) -> bool:
    """May the user `need` ("view", "edit", "owner") this Book? (seam S2 with roles)"""
    role = role_of(db, user, book)
    return role is not None and RANK[role] >= NEED_RANK[need]


def scheduled_for(db: Session, user: UserRow, book: BookRow, asset=None) -> bool:
    """Does this student plan the Book? The owner by the Book's (or the asset's) choice, a
    member by their own (each member separately)."""
    if book.user_id == user.id:
        return bool(book.schedule or (asset is not None and asset.schedule))
    row = db.scalar(
        select(BookMemberRow).where(
            BookMemberRow.book_id == book.id, BookMemberRow.user_id == user.id
        )
    )
    return bool(row and row.schedule)


def visible_book_ids(user: UserRow):
    """Subquery: Books the user owns or is a member of (also in the trash: callers filter)."""
    member = select(BookMemberRow.book_id).where(BookMemberRow.user_id == user.id)
    return select(BookRow.id).where(or_(BookRow.user_id == user.id, BookRow.id.in_(member)))


def members(db: Session, user: UserRow, book_id: int) -> list[BookMember]:
    """The owner (first, from the Book) and the members, oldest first."""
    from src.books.service import get_book_for

    book = get_book_for(db, user, book_id)
    rows = db.scalars(
        select(BookMemberRow)
        .where(BookMemberRow.book_id == book.id)
        .order_by(BookMemberRow.joined_at, BookMemberRow.id)
    ).all()
    owner = BookMember(id=0, book_id=book.id, user_id=book.user_id, role=BookRole.owner,
                       schedule=book.schedule, joined_at=book.created_at)  # fmt: skip
    return [owner, *(BookMember.model_validate(r) for r in rows)]


def invite(db: Session, user: UserRow, book_id: int, body: BookMemberCreate) -> BookMember:
    """The owner adds a classmate by email; the classmate is told by a notification. An unknown
    email or the owner's own → 404 / 409. Commits."""
    from src.books.service import get_book_for
    from src.notifications.service import _add

    book = get_book_for(db, user, book_id, "owner")
    guest = db.scalar(select(UserRow).where(UserRow.email == body.email.lower()))
    if guest is None:
        raise AppError("NOT_FOUND", "No StudyMate account with that email", 404)
    if guest.id == book.user_id:
        raise AppError("ALREADY_MEMBER", "That is you: you own this Book", 409)
    row = db.scalar(
        select(BookMemberRow).where(
            BookMemberRow.book_id == book.id, BookMemberRow.user_id == guest.id
        )
    )
    if row is not None:
        raise AppError("ALREADY_MEMBER", "Already a member of this Book", 409)
    row = BookMemberRow(book_id=book.id, user_id=guest.id, role=body.role)
    db.add(row)
    db.flush()
    text = (f"{user.name} shared the Book “{book.name}” with you" if guest.language != "vi"
            else f"{user.name} đã chia sẻ sách “{book.name}” với bạn")  # fmt: skip
    _add(db, guest, NotificationType.plan_changed, text, f"/books/{book.id}", f"share:{book.id}")
    db.commit()
    return BookMember.model_validate(row)


def _member(db: Session, book: BookRow, member_user_id: int) -> BookMemberRow:
    row = db.scalar(
        select(BookMemberRow).where(
            BookMemberRow.book_id == book.id, BookMemberRow.user_id == member_user_id
        )
    )
    if row is None:
        raise AppError("NOT_FOUND", "Member not found", 404)
    return row


def set_role(
    db: Session, user: UserRow, book_id: int, member_user_id: int, role: str
) -> BookMember:
    """The owner makes a member an editor or a viewer. Commits."""
    from src.books.service import get_book_for

    book = get_book_for(db, user, book_id, "owner")
    row = _member(db, book, member_user_id)
    row.role = role
    db.commit()
    return BookMember.model_validate(row)


def remove(db: Session, user: UserRow, book_id: int, member_user_id: int) -> None:
    """The owner removes a member, or a member leaves. The owner leaving hands the Book to the
    longest-standing editor (`leave`). Commits."""
    from src.books.service import get_book_for

    book = get_book_for(db, user, book_id)
    if member_user_id == book.user_id:
        if user.id != book.user_id:
            raise AppError("NOT_FOUND", "Member not found", 404)
        hand_over(db, book)
        db.commit()
        return
    if user.id not in (book.user_id, member_user_id):
        raise AppError("NOT_FOUND", "Member not found", 404)
    db.delete(_member(db, book, member_user_id))
    db.commit()


def hand_over(db: Session, book: BookRow) -> bool:
    """The owner goes: the longest-standing editor owns the Book now (Book note). False when no
    editor is left (the Book then goes with its owner). Does not commit."""
    editor = db.scalars(
        select(BookMemberRow)
        .where(BookMemberRow.book_id == book.id, BookMemberRow.role == BookRole.editor.value)
        .order_by(BookMemberRow.joined_at, BookMemberRow.id)
    ).first()
    if editor is None:
        raise AppError("NO_EDITOR", "Make someone an editor before you leave this Book", 409)
    from src.books.service import unsorted_course

    heir = db.get(UserRow, editor.user_id)
    book.user_id = heir.id
    book.course_id = unsorted_course(db, heir).id  # the old Course was the owner's: it goes too
    db.delete(editor)
    db.flush()
    return True


def before_account_delete(db: Session, user: UserRow) -> None:
    """Shared Books of a leaving owner pass to their longest-standing editor; Books without an
    editor go with the account (ACC-10). Does not commit."""
    shared = db.scalars(
        select(BookRow).where(
            BookRow.user_id == user.id,
            BookRow.id.in_(
                select(BookMemberRow.book_id).where(BookMemberRow.role == BookRole.editor.value)
            ),
        )
    ).all()
    for book in shared:
        hand_over(db, book)


def set_my_schedule(db: Session, user: UserRow, book_id: int, schedule: bool) -> BookMember:
    """A member chooses whether to schedule a shared Book for themself (each member separately).
    The owner uses the Book's own `schedule`. Commits."""
    from src.books.service import follow_plan, get_book_for

    book = get_book_for(db, user, book_id)
    if book.user_id == user.id:
        book.schedule = schedule
        db.commit()
        follow_plan(db, user, book)
        return members(db, user, book_id)[0]
    row = _member(db, book, user.id)
    row.schedule = schedule
    db.commit()
    follow_plan(db, user, book)
    return BookMember.model_validate(row)
