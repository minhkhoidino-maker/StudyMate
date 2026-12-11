"""v2.8 star levels per student (A04)

Revision ID: c3a1f0d92e47
Revises: b828ce4d33fd
Create Date: 2026-12-11 18:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "c3a1f0d92e47"
down_revision: str | None = "b828ce4d33fd"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add study_preferences.star_levels."""
    op.add_column(
        "study_preferences",
        sa.Column("star_levels", sa.JSON(), nullable=False, server_default="[]"),
    )


def downgrade() -> None:
    """Drop study_preferences.star_levels."""
    op.drop_column("study_preferences", "star_levels")
