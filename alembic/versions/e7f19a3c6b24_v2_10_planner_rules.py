"""v2.10 planner: broken rules, deadline risk, lesson-hour exams, learned order (A05)

Revision ID: e7f19a3c6b24
Revises: d4e8b27c5a13
Create Date: 2026-12-11 20:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

import src.db
from alembic import op

revision: str = "e7f19a3c6b24"
down_revision: str | None = "d4e8b27c5a13"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the planner columns of A05 part 2 and the table of the learned order."""
    for table, name, kind, default in (
        ("study_preferences", "refused_rules", sa.JSON(), "[]"),
        ("study_preferences", "quiet_suggestions", sa.JSON(), "{}"),
        ("tasks", "on_lesson_hour", sa.Boolean(), sa.true()),
        ("study_plans", "risks", sa.JSON(), "[]"),
        ("study_plans", "load", sa.Float(), "1"),
        ("study_plans", "kept_rules", sa.JSON(), "[]"),
    ):
        op.add_column(table, sa.Column(name, kind, nullable=False, server_default=default))
    op.create_table(
        "order_pairs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("chosen", sa.JSON(), nullable=False),
        sa.Column("over", sa.JSON(), nullable=False),
        sa.Column("part_of_day", sa.String(length=10), nullable=False),
        sa.Column("created_at", src.db.UTCDateTime(), nullable=False),
    )
    op.create_index("ix_order_pairs_user_id", "order_pairs", ["user_id"])


def downgrade() -> None:
    """Drop them again."""
    op.drop_index("ix_order_pairs_user_id", table_name="order_pairs")
    op.drop_table("order_pairs")
    for table, name in (
        ("study_plans", "kept_rules"),
        ("study_plans", "load"),
        ("study_plans", "risks"),
        ("tasks", "on_lesson_hour"),
        ("study_preferences", "quiet_suggestions"),
        ("study_preferences", "refused_rules"),
    ):
        op.drop_column(table, name)
