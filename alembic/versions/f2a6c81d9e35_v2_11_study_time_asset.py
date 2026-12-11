"""v2.11 study time per asset (A22 → A01)

Revision ID: f2a6c81d9e35
Revises: e7f19a3c6b24
Create Date: 2026-12-11 21:40:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "f2a6c81d9e35"
down_revision: str | None = "e7f19a3c6b24"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Study minutes can name the asset they were spent on."""
    with op.batch_alter_table("study_time_events") as batch:
        batch.add_column(sa.Column("asset_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(
            "fk_study_time_events_asset_id", "assets", ["asset_id"], ["id"], ondelete="SET NULL"
        )


def downgrade() -> None:
    """Drop the asset of study minutes."""
    with op.batch_alter_table("study_time_events") as batch:
        batch.drop_constraint("fk_study_time_events_asset_id", type_="foreignkey")
        batch.drop_column("asset_id")
