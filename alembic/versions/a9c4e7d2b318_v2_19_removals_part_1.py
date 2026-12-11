"""v2.19 removals part 1: coins, wallet, shop, folders (WP20, D24, D25)

Revision ID: a9c4e7d2b318
Revises: f2a6c81d9e35
Create Date: 2026-12-12 01:20:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

import src.db
from alembic import op

revision: str = "a9c4e7d2b318"
down_revision: str | None = "f2a6c81d9e35"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Drop the coin and shop tables, the attempt reward and the Library folders."""
    op.drop_table("coin_events")
    op.drop_table("owned_items")
    op.drop_table("wallets")
    with op.batch_alter_table("attempts") as batch:
        batch.drop_column("reward")
    with op.batch_alter_table("files") as batch:
        batch.drop_index("ix_files_folder_id")
        batch.drop_column("folder_id")
    op.drop_table("folders")


def downgrade() -> None:
    """Bring the tables back empty (coins, items and folders are not restored)."""
    op.create_table(
        "folders",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"),
                  nullable=False, index=True),
        sa.Column("course_id", sa.Integer(), sa.ForeignKey("courses.id", ondelete="SET NULL"),
                  nullable=True, index=True),
        sa.Column("name", sa.String(length=80), nullable=False),
    )  # fmt: skip
    with op.batch_alter_table("files") as batch:
        batch.add_column(sa.Column("folder_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(
            "fk_files_folder_id", "folders", ["folder_id"], ["id"], ondelete="SET NULL"
        )
        batch.create_index("ix_files_folder_id", ["folder_id"])
    with op.batch_alter_table("attempts") as batch:
        batch.add_column(sa.Column("reward", sa.JSON(), nullable=True))
    op.create_table(
        "wallets",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("coins", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("answer_streak", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("best_answer_streak", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("equipped", sa.JSON(), nullable=False, server_default="[]"),
    )  # fmt: skip
    op.create_table(
        "coin_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"),
                  nullable=False, index=True),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(length=20), nullable=False),
        sa.Column("attempt_id", sa.Integer(), sa.ForeignKey("attempts.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("item_id", sa.String(length=40), nullable=True),
        sa.Column("created_at", src.db.UTCDateTime(), nullable=False),
    )  # fmt: skip
    op.create_table(
        "owned_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"),
                  nullable=False, index=True),
        sa.Column("item_id", sa.String(length=40), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False, server_default="0"),
        sa.UniqueConstraint("user_id", "item_id"),
    )  # fmt: skip
