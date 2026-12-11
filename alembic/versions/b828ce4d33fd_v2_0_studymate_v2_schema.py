"""v2.0 StudyMate v2 schema (ADR 0020)

Revision ID: b828ce4d33fd
Revises: bebb83125cdf
Create Date: 2026-12-11 14:45:50.854414
"""

from collections.abc import Sequence

import sqlalchemy as sa

import src.db
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b828ce4d33fd"
down_revision: str | None = "bebb83125cdf"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


_EMPTY = "[]"  # server default for new JSON list columns on existing rows


def upgrade() -> None:
    """Add the v2.0 tables (ADR 0020) and the v2 columns on existing tables."""
    # --- v2.0 tables ---
    op.create_table(
        "referee_logs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("algorithm", sa.String(length=10), nullable=False),
        sa.Column("input_hash", sa.String(length=64), nullable=False),
        sa.Column("algo_result", sa.JSON(), nullable=True),
        sa.Column("algo_confidence", sa.Float(), nullable=False),
        sa.Column("ai_result", sa.JSON(), nullable=True),
        sa.Column("algo_score", sa.Float(), nullable=True),
        sa.Column("ai_score", sa.Float(), nullable=True),
        sa.Column("metrics", sa.JSON(), nullable=False),
        sa.Column("outcome", sa.String(length=20), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column("provider", sa.String(length=60), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("created_at", src.db.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_referee_logs_algorithm"), "referee_logs", ["algorithm"], unique=False)
    op.create_index(
        op.f("ix_referee_logs_created_at"), "referee_logs", ["created_at"], unique=False
    )
    op.create_index(op.f("ix_referee_logs_user_id"), "referee_logs", ["user_id"], unique=False)
    op.create_table(
        "books",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("course_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("created_at", src.db.UTCDateTime(), nullable=False),
        sa.Column("deadline", src.db.UTCDateTime(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("finished_at", src.db.UTCDateTime(), nullable=True),
        sa.Column("stars_total", sa.Float(), nullable=False),
        sa.Column("source", sa.String(length=20), nullable=False),
        sa.Column("schedule", sa.Boolean(), nullable=False),
        sa.Column("protected_default", sa.Boolean(), nullable=False),
        sa.Column("auto_lecture_schedule", sa.Boolean(), nullable=False),
        sa.Column("board", sa.JSON(), nullable=False),
        sa.Column("deleted_at", src.db.UTCDateTime(), nullable=True),
        sa.ForeignKeyConstraint(["course_id"], ["courses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_books_course_id"), "books", ["course_id"], unique=False)
    op.create_index(op.f("ix_books_deleted_at"), "books", ["deleted_at"], unique=False)
    op.create_index(op.f("ix_books_user_id"), "books", ["user_id"], unique=False)
    op.create_table(
        "butler_actions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("conversation_id", sa.Integer(), nullable=True),
        sa.Column("plan_id", sa.String(length=40), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("action", sa.String(length=60), nullable=False),
        sa.Column("args", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("result", sa.JSON(), nullable=False),
        sa.Column("undo", sa.JSON(), nullable=False),
        sa.Column("created_ids", sa.JSON(), nullable=False),
        sa.Column("created_at", src.db.UTCDateTime(), nullable=False),
        sa.Column("applied_at", src.db.UTCDateTime(), nullable=True),
        sa.Column("undone_at", src.db.UTCDateTime(), nullable=True),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_butler_actions_conversation_id"),
        "butler_actions",
        ["conversation_id"],
        unique=False,
    )
    op.create_index(op.f("ix_butler_actions_plan_id"), "butler_actions", ["plan_id"], unique=False)
    op.create_index(op.f("ix_butler_actions_user_id"), "butler_actions", ["user_id"], unique=False)
    op.create_table(
        "lectures",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("course_id", sa.Integer(), nullable=False),
        sa.Column("book_ids", sa.JSON(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("scope", sa.String(length=10), nullable=False),
        sa.Column("schedule", sa.Boolean(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("changes", sa.JSON(), nullable=False),
        sa.Column("built_at", src.db.UTCDateTime(), nullable=True),
        sa.Column("created_at", src.db.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(["course_id"], ["courses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_lectures_course_id"), "lectures", ["course_id"], unique=False)
    op.create_index(op.f("ix_lectures_user_id"), "lectures", ["user_id"], unique=False)
    op.create_table(
        "assets",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("book_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("format", sa.String(length=20), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("content", sa.JSON(), nullable=False),
        sa.Column("created_by", sa.String(length=20), nullable=False),
        sa.Column("protected", sa.Boolean(), nullable=False),
        sa.Column("source", sa.JSON(), nullable=True),
        sa.Column("ai_notes", sa.JSON(), nullable=False),
        sa.Column("measure", sa.JSON(), nullable=True),
        sa.Column("user_rating", sa.JSON(), nullable=True),
        sa.Column("schedule", sa.Boolean(), nullable=False),
        sa.Column("done", sa.Boolean(), nullable=False),
        sa.Column("needs_review", sa.Boolean(), nullable=False),
        sa.Column("last_studied_at", src.db.UTCDateTime(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", src.db.UTCDateTime(), nullable=False),
        sa.Column("updated_at", src.db.UTCDateTime(), nullable=False),
        sa.Column("deleted_at", src.db.UTCDateTime(), nullable=True),
        sa.ForeignKeyConstraint(["book_id"], ["books.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_assets_book_id"), "assets", ["book_id"], unique=False)
    op.create_index(op.f("ix_assets_deleted_at"), "assets", ["deleted_at"], unique=False)
    op.create_index(op.f("ix_assets_user_id"), "assets", ["user_id"], unique=False)
    op.create_table(
        "book_members",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("book_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("role", sa.String(length=10), nullable=False),
        sa.Column("schedule", sa.Boolean(), nullable=False),
        sa.Column("joined_at", src.db.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(["book_id"], ["books.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("book_id", "user_id"),
    )
    op.create_index(op.f("ix_book_members_book_id"), "book_members", ["book_id"], unique=False)
    op.create_index(op.f("ix_book_members_user_id"), "book_members", ["user_id"], unique=False)
    op.create_table(
        "lecture_units",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("lecture_id", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("asset_ids", sa.JSON(), nullable=False),
        sa.Column("quiz_question_ids", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["lecture_id"], ["lectures.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_lecture_units_lecture_id"), "lecture_units", ["lecture_id"], unique=False
    )
    op.create_table(
        "quiz_sessions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("mode", sa.String(length=20), nullable=False),
        sa.Column("book_id", sa.Integer(), nullable=True),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("question_ids", sa.JSON(), nullable=False),
        sa.Column("answered", sa.Integer(), nullable=False),
        sa.Column("correct", sa.Float(), nullable=False),
        sa.Column("wrong_streak_limit", sa.Integer(), nullable=True),
        sa.Column("timer", sa.Boolean(), nullable=False),
        sa.Column("prepared_at", src.db.UTCDateTime(), nullable=True),
        sa.Column("started_at", src.db.UTCDateTime(), nullable=True),
        sa.Column("finished_at", src.db.UTCDateTime(), nullable=True),
        sa.Column("created_at", src.db.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(["book_id"], ["books.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_quiz_sessions_user_id"), "quiz_sessions", ["user_id"], unique=False)
    op.create_table(
        "study_time_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("source", sa.String(length=20), nullable=False),
        sa.Column("ref_id", sa.Integer(), nullable=True),
        sa.Column("book_id", sa.Integer(), nullable=True),
        sa.Column("course_id", sa.Integer(), nullable=True),
        sa.Column("on_date", sa.Date(), nullable=False),
        sa.Column("started_at", src.db.UTCDateTime(), nullable=False),
        sa.Column("ended_at", src.db.UTCDateTime(), nullable=False),
        sa.Column("minutes", sa.Float(), nullable=False),
        sa.ForeignKeyConstraint(["book_id"], ["books.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["course_id"], ["courses.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_study_time_events_on_date"), "study_time_events", ["on_date"], unique=False
    )
    op.create_index(
        op.f("ix_study_time_events_user_id"), "study_time_events", ["user_id"], unique=False
    )
    op.create_table(
        "asset_links",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("book_id", sa.Integer(), nullable=False),
        sa.Column("from_asset_id", sa.Integer(), nullable=False),
        sa.Column("to_asset_id", sa.Integer(), nullable=False),
        sa.Column("label", sa.String(length=60), nullable=True),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("by", sa.String(length=20), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("created_at", src.db.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(["book_id"], ["books.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["from_asset_id"], ["assets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["to_asset_id"], ["assets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("from_asset_id", "to_asset_id", "kind"),
    )
    op.create_index(op.f("ix_asset_links_book_id"), "asset_links", ["book_id"], unique=False)
    op.create_index(
        op.f("ix_asset_links_from_asset_id"), "asset_links", ["from_asset_id"], unique=False
    )
    op.create_index(
        op.f("ix_asset_links_to_asset_id"), "asset_links", ["to_asset_id"], unique=False
    )
    op.create_table(
        "asset_versions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("asset_id", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("content", sa.JSON(), nullable=False),
        sa.Column("changed_by", sa.String(length=20), nullable=False),
        sa.Column("changed_by_user_id", sa.Integer(), nullable=True),
        sa.Column("created_at", src.db.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(["asset_id"], ["assets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["changed_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("asset_id", "version"),
    )
    op.create_index(
        op.f("ix_asset_versions_asset_id"), "asset_versions", ["asset_id"], unique=False
    )
    op.create_index(
        op.f("ix_asset_versions_created_at"), "asset_versions", ["created_at"], unique=False
    )
    op.create_table(
        "lecture_lessons",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("lecture_id", sa.Integer(), nullable=False),
        sa.Column("unit_id", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("asset_ids", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=10), nullable=False),
        sa.Column("changed", sa.Boolean(), nullable=False),
        sa.Column("done_at", src.db.UTCDateTime(), nullable=True),
        sa.ForeignKeyConstraint(["lecture_id"], ["lectures.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["unit_id"], ["lecture_units.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_lecture_lessons_lecture_id"), "lecture_lessons", ["lecture_id"], unique=False
    )
    op.create_index(
        op.f("ix_lecture_lessons_unit_id"), "lecture_lessons", ["unit_id"], unique=False
    )
    op.create_table(
        "mastery_states",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("asset_id", sa.Integer(), nullable=False),
        sa.Column("book_id", sa.Integer(), nullable=True),
        sa.Column("course_id", sa.Integer(), nullable=True),
        sa.Column("p_mastered", sa.Float(), nullable=False),
        sa.Column("ability", sa.Float(), nullable=False),
        sa.Column("answers", sa.Integer(), nullable=False),
        sa.Column("correct", sa.Float(), nullable=False),
        sa.Column("weak", sa.Boolean(), nullable=False),
        sa.Column("weak_since", src.db.UTCDateTime(), nullable=True),
        sa.Column("last_seen_at", src.db.UTCDateTime(), nullable=True),
        sa.Column("updated_at", src.db.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(["asset_id"], ["assets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["book_id"], ["books.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["course_id"], ["courses.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "asset_id"),
    )
    op.create_index(
        op.f("ix_mastery_states_asset_id"), "mastery_states", ["asset_id"], unique=False
    )
    op.create_index(op.f("ix_mastery_states_user_id"), "mastery_states", ["user_id"], unique=False)
    op.create_table(
        "star_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("action", sa.String(length=20), nullable=False),
        sa.Column("amount", sa.Float(), nullable=False),
        sa.Column("book_id", sa.Integer(), nullable=True),
        sa.Column("course_id", sa.Integer(), nullable=True),
        sa.Column("asset_id", sa.Integer(), nullable=True),
        sa.Column("attempt_id", sa.Integer(), nullable=True),
        sa.Column("ref", sa.String(length=80), nullable=True),
        sa.Column("created_at", src.db.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(["asset_id"], ["assets.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["attempt_id"], ["attempts.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["book_id"], ["books.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["course_id"], ["courses.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_star_events_book_id"), "star_events", ["book_id"], unique=False)
    op.create_index(op.f("ix_star_events_created_at"), "star_events", ["created_at"], unique=False)
    op.create_index(op.f("ix_star_events_user_id"), "star_events", ["user_id"], unique=False)
    op.create_table(
        "answer_logs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("source", sa.String(length=20), nullable=False),
        sa.Column("question_id", sa.Integer(), nullable=True),
        sa.Column("asset_id", sa.Integer(), nullable=True),
        sa.Column("book_id", sa.Integer(), nullable=True),
        sa.Column("course_id", sa.Integer(), nullable=True),
        sa.Column("attempt_id", sa.Integer(), nullable=True),
        sa.Column("quiz_session_id", sa.Integer(), nullable=True),
        sa.Column("lesson_id", sa.Integer(), nullable=True),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column("credit", sa.Float(), nullable=False),
        sa.Column("grade_confidence", sa.Float(), nullable=False),
        sa.Column("certainty", sa.String(length=10), nullable=True),
        sa.Column("time_ms", sa.Integer(), nullable=True),
        sa.Column("flags", sa.JSON(), nullable=False),
        sa.Column("credit_weight", sa.Float(), nullable=False),
        sa.Column("created_at", src.db.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(["asset_id"], ["assets.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["attempt_id"], ["attempts.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["book_id"], ["books.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["course_id"], ["courses.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["lesson_id"], ["lecture_lessons.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["question_id"], ["questions.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["quiz_session_id"], ["quiz_sessions.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_answer_logs_asset_id"), "answer_logs", ["asset_id"], unique=False)
    op.create_index(op.f("ix_answer_logs_course_id"), "answer_logs", ["course_id"], unique=False)
    op.create_index(op.f("ix_answer_logs_created_at"), "answer_logs", ["created_at"], unique=False)
    op.create_index(
        op.f("ix_answer_logs_question_id"), "answer_logs", ["question_id"], unique=False
    )
    op.create_index(op.f("ix_answer_logs_user_id"), "answer_logs", ["user_id"], unique=False)
    op.create_table(
        "review_cards",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("question_id", sa.Integer(), nullable=False),
        sa.Column("asset_id", sa.Integer(), nullable=True),
        sa.Column("state", sa.String(length=12), nullable=False),
        sa.Column("stability", sa.Float(), nullable=False),
        sa.Column("difficulty", sa.Float(), nullable=False),
        sa.Column("reps", sa.Integer(), nullable=False),
        sa.Column("lapses", sa.Integer(), nullable=False),
        sa.Column("due_at", src.db.UTCDateTime(), nullable=True),
        sa.Column("last_review_at", src.db.UTCDateTime(), nullable=True),
        sa.ForeignKeyConstraint(["asset_id"], ["assets.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["question_id"], ["questions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "question_id"),
    )
    op.create_index(op.f("ix_review_cards_due_at"), "review_cards", ["due_at"], unique=False)
    op.create_index(op.f("ix_review_cards_user_id"), "review_cards", ["user_id"], unique=False)

    # --- v2.0 columns on existing tables (batch mode so SQLite can alter them) ---
    with op.batch_alter_table("users") as b:
        b.add_column(
            sa.Column("ai_enabled", sa.Boolean(), nullable=False, server_default=sa.true())
        )
    with op.batch_alter_table("courses") as b:
        b.add_column(sa.Column("unsorted", sa.Boolean(), nullable=False, server_default=sa.false()))
    with op.batch_alter_table("study_preferences") as b:
        b.add_column(sa.Column("rest_weekdays", sa.JSON(), nullable=False, server_default=_EMPTY))
        b.add_column(sa.Column("rest_dates", sa.JSON(), nullable=False, server_default=_EMPTY))
        b.add_column(
            sa.Column("spare_share", sa.Float(), nullable=False, server_default=sa.text("0.2"))
        )
    with op.batch_alter_table("tasks") as b:
        b.add_column(sa.Column("description", sa.Text(), nullable=False, server_default=""))
        b.add_column(sa.Column("book_id", sa.Integer(), nullable=True))
        b.add_column(sa.Column("asset_ids", sa.JSON(), nullable=False, server_default=_EMPTY))
        b.add_column(sa.Column("link_status", sa.String(length=10), nullable=True))
        b.add_column(sa.Column("link_confidence", sa.Float(), nullable=True))
        b.create_index("ix_tasks_book_id", ["book_id"], unique=False)
        b.create_foreign_key("fk_tasks_book_id", "books", ["book_id"], ["id"], ondelete="SET NULL")
    with op.batch_alter_table("study_plans") as b:
        b.add_column(sa.Column("changes", sa.JSON(), nullable=False, server_default=_EMPTY))
        b.add_column(sa.Column("rules_broken", sa.JSON(), nullable=False, server_default=_EMPTY))
    with op.batch_alter_table("study_sessions") as b:
        b.add_column(sa.Column("kind", sa.String(length=20), nullable=False, server_default="task"))
        b.add_column(sa.Column("book_id", sa.Integer(), nullable=True))
        b.add_column(sa.Column("asset_id", sa.Integer(), nullable=True))
        b.add_column(sa.Column("lesson_id", sa.Integer(), nullable=True))
        b.add_column(sa.Column("rules_broken", sa.JSON(), nullable=False, server_default=_EMPTY))
        b.alter_column("task_id", existing_type=sa.Integer(), nullable=True)
        b.create_index("ix_study_sessions_book_id", ["book_id"], unique=False)
        b.create_foreign_key(
            "fk_study_sessions_book_id", "books", ["book_id"], ["id"], ondelete="CASCADE"
        )
        b.create_foreign_key(
            "fk_study_sessions_asset_id", "assets", ["asset_id"], ["id"], ondelete="CASCADE"
        )
        b.create_foreign_key(
            "fk_study_sessions_lesson_id",
            "lecture_lessons",
            ["lesson_id"],
            ["id"],
            ondelete="CASCADE",
        )
    with op.batch_alter_table("files") as b:
        b.add_column(sa.Column("book_id", sa.Integer(), nullable=True))
        b.create_index("ix_files_book_id", ["book_id"], unique=False)
        b.create_foreign_key("fk_files_book_id", "books", ["book_id"], ["id"], ondelete="CASCADE")
    with op.batch_alter_table("chunks") as b:
        b.add_column(sa.Column("asset_id", sa.Integer(), nullable=True))
        b.alter_column("file_id", existing_type=sa.Integer(), nullable=True)
        b.create_index("ix_chunks_asset_id", ["asset_id"], unique=False)
        b.create_foreign_key(
            "fk_chunks_asset_id", "assets", ["asset_id"], ["id"], ondelete="CASCADE"
        )
    with op.batch_alter_table("exams") as b:
        b.add_column(sa.Column("source_book_ids", sa.JSON(), nullable=False, server_default=_EMPTY))
        b.add_column(
            sa.Column("source_asset_ids", sa.JSON(), nullable=False, server_default=_EMPTY)
        )
        b.add_column(sa.Column("level", sa.Integer(), nullable=True))
        b.add_column(sa.Column("star_value", sa.Float(), nullable=True))
        b.add_column(sa.Column("felt_level", sa.Integer(), nullable=True))
    with op.batch_alter_table("questions") as b:
        b.add_column(sa.Column("asset_id", sa.Integer(), nullable=True))
        b.add_column(sa.Column("book_id", sa.Integer(), nullable=True))
        b.add_column(sa.Column("difficulty_elo", sa.Float(), nullable=True))
        b.add_column(sa.Column("gen_confidence", sa.Float(), nullable=True))
        b.alter_column("exam_id", existing_type=sa.Integer(), nullable=True)
        b.create_index("ix_questions_asset_id", ["asset_id"], unique=False)
        b.create_index("ix_questions_book_id", ["book_id"], unique=False)
        b.create_foreign_key(
            "fk_questions_asset_id", "assets", ["asset_id"], ["id"], ondelete="SET NULL"
        )
        b.create_foreign_key(
            "fk_questions_book_id", "books", ["book_id"], ["id"], ondelete="CASCADE"
        )
    with op.batch_alter_table("notifications") as b:
        b.add_column(sa.Column("opened_at", src.db.UTCDateTime(), nullable=True))


def downgrade() -> None:
    """Remove the v2.0 tables and columns. Rows that only v2 allows (NULL task / exam / file)
    are deleted first so the NOT NULL constraints can come back."""
    op.execute("DELETE FROM study_sessions WHERE task_id IS NULL")
    op.execute("DELETE FROM questions WHERE exam_id IS NULL")
    op.execute("DELETE FROM chunks WHERE file_id IS NULL")
    with op.batch_alter_table("notifications") as b:
        b.drop_column("opened_at")
    with op.batch_alter_table("questions") as b:
        b.drop_constraint("fk_questions_book_id", type_="foreignkey")
        b.drop_constraint("fk_questions_asset_id", type_="foreignkey")
        b.drop_index("ix_questions_book_id")
        b.drop_index("ix_questions_asset_id")
        b.alter_column("exam_id", existing_type=sa.Integer(), nullable=False)
        for col in ("gen_confidence", "difficulty_elo", "book_id", "asset_id"):
            b.drop_column(col)
    with op.batch_alter_table("exams") as b:
        for col in ("felt_level", "star_value", "level", "source_asset_ids", "source_book_ids"):
            b.drop_column(col)
    with op.batch_alter_table("chunks") as b:
        b.drop_constraint("fk_chunks_asset_id", type_="foreignkey")
        b.drop_index("ix_chunks_asset_id")
        b.alter_column("file_id", existing_type=sa.Integer(), nullable=False)
        b.drop_column("asset_id")
    with op.batch_alter_table("files") as b:
        b.drop_constraint("fk_files_book_id", type_="foreignkey")
        b.drop_index("ix_files_book_id")
        b.drop_column("book_id")
    with op.batch_alter_table("study_sessions") as b:
        b.drop_constraint("fk_study_sessions_lesson_id", type_="foreignkey")
        b.drop_constraint("fk_study_sessions_asset_id", type_="foreignkey")
        b.drop_constraint("fk_study_sessions_book_id", type_="foreignkey")
        b.drop_index("ix_study_sessions_book_id")
        b.alter_column("task_id", existing_type=sa.Integer(), nullable=False)
        for col in ("rules_broken", "lesson_id", "asset_id", "book_id", "kind"):
            b.drop_column(col)
    with op.batch_alter_table("study_plans") as b:
        b.drop_column("rules_broken")
        b.drop_column("changes")
    with op.batch_alter_table("tasks") as b:
        b.drop_constraint("fk_tasks_book_id", type_="foreignkey")
        b.drop_index("ix_tasks_book_id")
        for col in ("link_confidence", "link_status", "asset_ids", "book_id", "description"):
            b.drop_column(col)
    with op.batch_alter_table("study_preferences") as b:
        for col in ("spare_share", "rest_dates", "rest_weekdays"):
            b.drop_column(col)
    with op.batch_alter_table("courses") as b:
        b.drop_column("unsorted")
    with op.batch_alter_table("users") as b:
        b.drop_column("ai_enabled")

    # --- v2.0 tables ---
    op.drop_index(op.f("ix_review_cards_user_id"), table_name="review_cards")
    op.drop_index(op.f("ix_review_cards_due_at"), table_name="review_cards")
    op.drop_table("review_cards")
    op.drop_index(op.f("ix_answer_logs_user_id"), table_name="answer_logs")
    op.drop_index(op.f("ix_answer_logs_question_id"), table_name="answer_logs")
    op.drop_index(op.f("ix_answer_logs_created_at"), table_name="answer_logs")
    op.drop_index(op.f("ix_answer_logs_course_id"), table_name="answer_logs")
    op.drop_index(op.f("ix_answer_logs_asset_id"), table_name="answer_logs")
    op.drop_table("answer_logs")
    op.drop_index(op.f("ix_star_events_user_id"), table_name="star_events")
    op.drop_index(op.f("ix_star_events_created_at"), table_name="star_events")
    op.drop_index(op.f("ix_star_events_book_id"), table_name="star_events")
    op.drop_table("star_events")
    op.drop_index(op.f("ix_mastery_states_user_id"), table_name="mastery_states")
    op.drop_index(op.f("ix_mastery_states_asset_id"), table_name="mastery_states")
    op.drop_table("mastery_states")
    op.drop_index(op.f("ix_lecture_lessons_unit_id"), table_name="lecture_lessons")
    op.drop_index(op.f("ix_lecture_lessons_lecture_id"), table_name="lecture_lessons")
    op.drop_table("lecture_lessons")
    op.drop_index(op.f("ix_asset_versions_created_at"), table_name="asset_versions")
    op.drop_index(op.f("ix_asset_versions_asset_id"), table_name="asset_versions")
    op.drop_table("asset_versions")
    op.drop_index(op.f("ix_asset_links_to_asset_id"), table_name="asset_links")
    op.drop_index(op.f("ix_asset_links_from_asset_id"), table_name="asset_links")
    op.drop_index(op.f("ix_asset_links_book_id"), table_name="asset_links")
    op.drop_table("asset_links")
    op.drop_index(op.f("ix_study_time_events_user_id"), table_name="study_time_events")
    op.drop_index(op.f("ix_study_time_events_on_date"), table_name="study_time_events")
    op.drop_table("study_time_events")
    op.drop_index(op.f("ix_quiz_sessions_user_id"), table_name="quiz_sessions")
    op.drop_table("quiz_sessions")
    op.drop_index(op.f("ix_lecture_units_lecture_id"), table_name="lecture_units")
    op.drop_table("lecture_units")
    op.drop_index(op.f("ix_book_members_user_id"), table_name="book_members")
    op.drop_index(op.f("ix_book_members_book_id"), table_name="book_members")
    op.drop_table("book_members")
    op.drop_index(op.f("ix_assets_user_id"), table_name="assets")
    op.drop_index(op.f("ix_assets_deleted_at"), table_name="assets")
    op.drop_index(op.f("ix_assets_book_id"), table_name="assets")
    op.drop_table("assets")
    op.drop_index(op.f("ix_lectures_user_id"), table_name="lectures")
    op.drop_index(op.f("ix_lectures_course_id"), table_name="lectures")
    op.drop_table("lectures")
    op.drop_index(op.f("ix_butler_actions_user_id"), table_name="butler_actions")
    op.drop_index(op.f("ix_butler_actions_plan_id"), table_name="butler_actions")
    op.drop_index(op.f("ix_butler_actions_conversation_id"), table_name="butler_actions")
    op.drop_table("butler_actions")
    op.drop_index(op.f("ix_books_user_id"), table_name="books")
    op.drop_index(op.f("ix_books_deleted_at"), table_name="books")
    op.drop_index(op.f("ix_books_course_id"), table_name="books")
    op.drop_table("books")
    op.drop_index(op.f("ix_referee_logs_user_id"), table_name="referee_logs")
    op.drop_index(op.f("ix_referee_logs_created_at"), table_name="referee_logs")
    op.drop_index(op.f("ix_referee_logs_algorithm"), table_name="referee_logs")
    op.drop_table("referee_logs")
