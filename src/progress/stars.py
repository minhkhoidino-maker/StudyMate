"""Star rewards (A15, seam S8) — STUB until WP09.

`award` has its final signature so Books, assets, exams and lectures can call it from today;
WP09 replaces the body with the A15 rules (measured size, effort checks, daily caps) and the
StarEvent write. Until then it gives no stars.
"""

from typing import Any

from sqlalchemy.orm import Session

from src.models.schemas import StarAction
from src.models.tables import StarEventRow, UserRow


def award(
    db: Session, user: UserRow, action: StarAction, inputs: dict[str, Any] | None = None
) -> StarEventRow | None:
    """Give stars for one learning action (A15, S8). Stub: no stars until WP09."""
    return None
