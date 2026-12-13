"""v2.20 AI-generated lecture outline, lazy lesson content, highlight notes and outdated flag

Revision ID: c8e2a4b6d109
Revises: b7d3f1a9c642
Create Date: 2026-12-13 16:45:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

import src.db
from alembic import op

revision: str = "c8e2a4b6d109"
down_revision: str | None = "b7d3f1a9c642"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add AI lecture content, highlight notes and outdated flag columns."""
    op.add_column(
        "lectures",
        sa.Column("outdated", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "lecture_units",
        sa.Column("summary", sa.Text(), nullable=False, server_default=""),
    )
    op.add_column(
        "lecture_lessons",
        sa.Column("objective", sa.Text(), nullable=False, server_default=""),
    )
    op.add_column(
        "lecture_lessons",
        sa.Column("estimated_minutes", sa.Integer(), nullable=False, server_default="15"),
    )
    op.add_column(
        "lecture_lessons",
        sa.Column("missing_concepts", sa.JSON(), nullable=True),
    )
    op.add_column(
        "lecture_lessons",
        sa.Column("content_markdown", sa.Text(), nullable=True),
    )
    op.add_column(
        "lecture_lessons",
        sa.Column("ai_notes", sa.JSON(), nullable=True),
    )
    op.add_column(
        "lecture_lessons",
        sa.Column("generated_at", src.db.UTCDateTime(), nullable=True),
    )


def downgrade() -> None:
    """Drop the AI lecture columns."""
    op.drop_column("lecture_lessons", "generated_at")
    op.drop_column("lecture_lessons", "ai_notes")
    op.drop_column("lecture_lessons", "content_markdown")
    op.drop_column("lecture_lessons", "missing_concepts")
    op.drop_column("lecture_lessons", "estimated_minutes")
    op.drop_column("lecture_lessons", "objective")
    op.drop_column("lecture_units", "summary")
    op.drop_column("lectures", "outdated")
