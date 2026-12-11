"""Seam S9 (v2 WP07): what the student knows per topic. A topic is an asset of a Book (D17)."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.db import utcnow
from src.models.schemas import LinkKind, TopicState
from src.models.tables import AssetLinkRow, AssetRow, MasteryStateRow, UserRow
from src.practice import mastery


def _needs(db: Session, weak: set[int]) -> dict[int, list[int]]:
    """Weak topic -> the assets it builds on, from the prerequisite arrows ("from" comes first)."""
    if not weak:
        return {}
    links = db.execute(
        select(AssetLinkRow.to_asset_id, AssetLinkRow.from_asset_id).where(
            AssetLinkRow.kind == LinkKind.prerequisite.value, AssetLinkRow.to_asset_id.in_(weak)
        )
    )
    needs: dict[int, list[int]] = {}
    for later, earlier in links:
        needs.setdefault(later, []).append(earlier)
    return needs


def topic_states(
    db: Session,
    user: UserRow,
    course_id: int | None = None,
    book_id: int | None = None,
    weak_only: bool = False,
) -> list[TopicState]:
    """The student's own mastery of every asset they answered questions on, weakest first (A08).
    Topics whose asset is in the trash are left out."""
    query = (
        select(MasteryStateRow, AssetRow.title)
        .join(AssetRow, AssetRow.id == MasteryStateRow.asset_id)
        .where(
            MasteryStateRow.user_id == user.id,
            MasteryStateRow.answers > 0,
            AssetRow.deleted_at.is_(None),
        )
    )
    if course_id is not None:
        query = query.where(MasteryStateRow.course_id == course_id)
    if book_id is not None:
        query = query.where(MasteryStateRow.book_id == book_id)
    if weak_only:
        query = query.where(MasteryStateRow.weak.is_(True))
    now = utcnow()
    rows = db.execute(query).all()
    weak = set(
        db.scalars(
            select(MasteryStateRow.asset_id)
            .join(AssetRow, AssetRow.id == MasteryStateRow.asset_id)
            .where(
                MasteryStateRow.user_id == user.id,
                MasteryStateRow.weak.is_(True),
                AssetRow.deleted_at.is_(None),
            )
        )
    )
    needs = _needs(db, weak)
    states = [
        TopicState(
            asset_id=row.asset_id,
            title=title,
            book_id=row.book_id,
            course_id=row.course_id,
            mastery=round(mastery.current(row.p_mastered, row.last_seen_at, now), 3),
            confidence=round(mastery.confidence(row.answers), 3),
            answers=row.answers,
            weak=row.weak,
            strong=mastery.is_strong(row.p_mastered, row.answers),
            weak_since=row.weak_since,
            last_seen_at=row.last_seen_at,
            review_first=mastery.review_first(row.asset_id, weak, needs) if row.weak else None,
        )
        for row, title in rows
    ]
    return sorted(states, key=lambda state: (state.mastery, state.asset_id))


def weak_topics(db: Session, user: UserRow, course_id: int | None = None) -> list[TopicState]:
    """The assets to review, weakest first (S9, A08)."""
    return topic_states(db, user, course_id, weak_only=True)
