"""v2.21 AI-authored Quiz Game questions (MC/TF only) and lecture scope

Revision ID: d9f3b5c7e210
Revises: c8e2a4b6d109
Create Date: 2026-12-13 17:25:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "d9f3b5c7e210"
down_revision: str | None = "c8e2a4b6d109"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add `questions.by_ai` and `quiz_sessions.lecture_id`."""
    op.add_column(
        "questions",
        sa.Column("by_ai", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "quiz_sessions",
        sa.Column(
            "lecture_id",
            sa.Integer(),
            sa.ForeignKey("lectures.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )


def downgrade() -> None:
    """Drop `quiz_sessions.lecture_id` and `questions.by_ai`."""
    op.drop_column("quiz_sessions", "lecture_id")
    op.drop_column("questions", "by_ai")
