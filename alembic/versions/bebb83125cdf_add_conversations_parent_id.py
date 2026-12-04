"""add conversations parent_id

Revision ID: bebb83125cdf
Revises: eb5b8bb6edd8
Create Date: 2026-12-04 14:09:44.211026
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "bebb83125cdf"
down_revision: str | None = "eb5b8bb6edd8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_FK_NAME = "fk_conversations_parent_id"


def upgrade() -> None:
    """Add parent_id column, index and self-FK to conversations."""
    with op.batch_alter_table("conversations") as batch_op:
        batch_op.add_column(sa.Column("parent_id", sa.Integer(), nullable=True))
        batch_op.create_index(op.f("ix_conversations_parent_id"), ["parent_id"], unique=False)
        batch_op.create_foreign_key(
            _FK_NAME, "conversations", ["parent_id"], ["id"], ondelete="CASCADE"
        )


def downgrade() -> None:
    """Remove parent_id column, index and self-FK from conversations."""
    with op.batch_alter_table("conversations") as batch_op:
        batch_op.drop_constraint(_FK_NAME, type_="foreignkey")
        batch_op.drop_index(op.f("ix_conversations_parent_id"))
        batch_op.drop_column("parent_id")
