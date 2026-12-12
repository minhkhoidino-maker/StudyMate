"""v2.19 removals part 2: unit quiz answers of the chat lesson mode (WP20, D24 item 6)

Revision ID: b7d3f1a9c642
Revises: a9c4e7d2b318
Create Date: 2026-12-12 02:10:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

import src.db
from alembic import op

revision: str = "b7d3f1a9c642"
down_revision: str | None = "a9c4e7d2b318"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """The chat's unit quiz moved to the Lecture module: its answers table goes."""
    op.drop_table("lesson_answers")


def downgrade() -> None:
    """Bring the table back empty."""
    op.create_table(
        "lesson_answers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"),
                  nullable=False, index=True),
        sa.Column("lesson_id", sa.Integer(),
                  sa.ForeignKey("lesson_states.id", ondelete="CASCADE"), nullable=False,
                  index=True),
        sa.Column("topic", sa.String(length=120), nullable=False),
        sa.Column("item_type", sa.String(length=20), nullable=False),
        sa.Column("correct", sa.Boolean(), nullable=False),
        sa.Column("credit", sa.Float(), nullable=False),
        sa.Column("answered_at", src.db.UTCDateTime(), nullable=False),
    )  # fmt: skip
