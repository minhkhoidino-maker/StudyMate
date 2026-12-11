"""v2.9 planner: rest-day exceptions, sessions placed by hand, plan confidence (A05)

Revision ID: d4e8b27c5a13
Revises: c3a1f0d92e47
Create Date: 2026-12-11 18:30:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

import src.db
from alembic import op

revision: str = "d4e8b27c5a13"
down_revision: str | None = "c3a1f0d92e47"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the planner columns of A05 part 1."""
    op.add_column(
        "study_preferences",
        sa.Column("study_dates", sa.JSON(), nullable=False, server_default="[]"),
    )
    op.add_column(
        "study_sessions",
        sa.Column("by_hand", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "study_plans",
        sa.Column("book_shortfalls", sa.JSON(), nullable=False, server_default="{}"),
    )
    op.add_column("study_plans", sa.Column("confidence", sa.Float(), nullable=True))
    op.add_column("study_plans", sa.Column("changed_at", src.db.UTCDateTime(), nullable=True))


def downgrade() -> None:
    """Drop the planner columns."""
    op.drop_column("study_plans", "changed_at")
    op.drop_column("study_plans", "confidence")
    op.drop_column("study_plans", "book_shortfalls")
    op.drop_column("study_sessions", "by_hand")
    op.drop_column("study_preferences", "study_dates")
