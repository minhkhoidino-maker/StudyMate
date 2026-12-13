"""Who may use a Book: only its owner (seam S2). Sharing a Book with classmates was removed
(2026-12-13): nothing is shared, so every check is "is this the owner's Book"."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.models.tables import BookRow, UserRow


def allowed(db: Session, user: UserRow, book: BookRow, need: str = "view") -> bool:
    """May the user `need` ("view", "edit", "owner") this Book? Only the owner may (seam S2)."""
    return book.user_id == user.id


def scheduled_for(db: Session, user: UserRow, book: BookRow, asset=None) -> bool:
    """Does this student plan the Book? The owner, by the Book's (or the asset's) choice."""
    return book.user_id == user.id and bool(book.schedule or (asset is not None and asset.schedule))


def visible_book_ids(user: UserRow):
    """Subquery: the Books the user owns (also in the trash: callers filter)."""
    return select(BookRow.id).where(BookRow.user_id == user.id)
