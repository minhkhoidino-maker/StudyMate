"""SQLAlchemy tables. One class per schema in schemas.py (name + "Row").

Columns mirror src/models/schemas.py. Columns marked "internal" exist only in the database
and are never returned by the API. Change this file only together with schemas.py.
"""

from datetime import date, datetime, time, timedelta

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    Time,
    UniqueConstraint,
    func,
    select,
)
from sqlalchemy.orm import Mapped, column_property, mapped_column

from src.db import Base, UTCDateTime, utcnow

# --- Account ---


class UserRow(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    language: Mapped[str] = mapped_column(String(20), default="vi")
    theme: Mapped[str] = mapped_column(String(20), default="system")
    school_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    study_goal: Mapped[str | None] = mapped_column(String(200), nullable=True)
    weekly_target_hours: Mapped[float | None] = mapped_column(Float, nullable=True)
    onboarding_done: Mapped[bool] = mapped_column(Boolean, default=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    save_chat_history: Mapped[bool] = mapped_column(Boolean, default=True)  # v1.2: SET-05
    learner_level: Mapped[str | None] = mapped_column(String(20), nullable=True)  # v1.17: ACC-12
    learner_level_source: Mapped[str | None] = mapped_column(String(20), nullable=True)  # v1.17
    failed_logins: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class AuthSessionRow(Base):
    __tablename__ = "auth_sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime)
    remember_me: Mapped[bool] = mapped_column(Boolean, default=False)
    last_seen_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class PasswordResetRow(Base):
    __tablename__ = "password_resets"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime)
    used: Mapped[bool] = mapped_column(Boolean, default=False)


class StudyPreferencesRow(Base):
    __tablename__ = "study_preferences"
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    session_minutes: Mapped[int] = mapped_column(Integer, default=60)
    max_hours_per_day: Mapped[float] = mapped_column(Float, default=4)
    break_minutes: Mapped[int] = mapped_column(Integer, default=10)
    buffer_days_before_exam: Mapped[int] = mapped_column(Integer, default=1)
    preferred_start: Mapped[time | None] = mapped_column(Time, nullable=True)
    preferred_end: Mapped[time | None] = mapped_column(Time, nullable=True)
    class_buffer_hours: Mapped[float] = mapped_column(Float, default=2.0)
    daily_rest_intervals: Mapped[list] = mapped_column(
        JSON,
        default=lambda: [
            {"start": "11:00:00", "end": "13:00:00"},
            {"start": "17:00:00", "end": "19:00:00"},
        ],
    )
    aquarium_scene: Mapped[str] = mapped_column(String(20), default="lively")  # v1.17: SET-07
    chat_backdrop: Mapped[bool] = mapped_column(Boolean, default=True)  # v1.18: SET-07


class UserAiKeyRow(Base):  # v1.11: the student's own AI key, encrypted (IDEA-005)
    __tablename__ = "user_ai_keys"
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    provider: Mapped[str] = mapped_column(String(20))
    model: Mapped[str] = mapped_column(String(120))
    key_encrypted: Mapped[str] = mapped_column(Text)  # Fernet token, key derived from SECRET_KEY
    key_hint: Mapped[str] = mapped_column(String(8))
    status: Mapped[str] = mapped_column(String(10), default="ok")
    message: Mapped[str] = mapped_column(String(200), default="")
    models: Mapped[list] = mapped_column(JSON, default=list)
    checked_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class NotificationPreferencesRow(Base):
    __tablename__ = "notification_preferences"
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    session_reminder: Mapped[bool] = mapped_column(Boolean, default=True)
    deadline_alert: Mapped[bool] = mapped_column(Boolean, default=True)
    reminder_lead_minutes: Mapped[int] = mapped_column(Integer, default=10)
    email_digest: Mapped[bool] = mapped_column(Boolean, default=False)


# --- Courses and schedule ---


class CourseRow(Base):
    __tablename__ = "courses"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(String(20))
    name: Mapped[str] = mapped_column(String(120))
    credits: Mapped[int] = mapped_column(Integer, default=3)
    color: Mapped[str] = mapped_column(String(7), default="#4C6FFF")
    archived: Mapped[bool] = mapped_column(Boolean, default=False)


class FreeSlotRow(Base):
    __tablename__ = "free_slots"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(20))
    weekday: Mapped[int | None] = mapped_column(Integer, nullable=True)
    on_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    start: Mapped[time]
    end: Mapped[time]
    course_id: Mapped[int | None] = mapped_column(
        ForeignKey("courses.id", ondelete="SET NULL"), index=True, nullable=True
    )  # v1.16
    label: Mapped[str | None] = mapped_column(String(120), nullable=True)  # v1.16


class TaskRow(Base):
    __tablename__ = "tasks"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(120))
    type: Mapped[str] = mapped_column(String(20))
    deadline: Mapped[datetime] = mapped_column(UTCDateTime)
    est_hours: Mapped[float]
    hours_done: Mapped[float] = mapped_column(Float, default=0)
    priority: Mapped[str] = mapped_column(String(20), default="normal")
    status: Mapped[str] = mapped_column(String(20), default="todo")
    optional: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class StudyPlanRow(Base):
    __tablename__ = "study_plans"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    version: Mapped[int]
    accepted: Mapped[bool] = mapped_column(Boolean, default=False)
    shortfalls: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class StudySessionRow(Base):
    __tablename__ = "study_sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(
        ForeignKey("study_plans.id", ondelete="CASCADE"), index=True
    )
    task_id: Mapped[int] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"), index=True)
    on_date: Mapped[date]
    start: Mapped[time]
    end: Mapped[time]
    status: Mapped[str] = mapped_column(String(20), default="planned")
    locked: Mapped[bool] = mapped_column(Boolean, default=False)
    actual_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reason: Mapped[str] = mapped_column(String(300), default="")
    score: Mapped[float | None] = mapped_column(Float, nullable=True)


# --- Library and exams ---


class FolderRow(Base):
    __tablename__ = "folders"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    course_id: Mapped[int | None] = mapped_column(
        ForeignKey("courses.id", ondelete="SET NULL"), index=True, nullable=True
    )
    name: Mapped[str] = mapped_column(String(80))


class StoredFileRow(Base):
    __tablename__ = "files"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=True
    )
    folder_id: Mapped[int | None] = mapped_column(
        ForeignKey("folders.id", ondelete="SET NULL"), index=True, nullable=True
    )
    course_id: Mapped[int | None] = mapped_column(
        ForeignKey("courses.id", ondelete="SET NULL"), index=True, nullable=True
    )
    name: Mapped[str] = mapped_column(String(255))
    file_type: Mapped[str] = mapped_column(String(10))
    size_bytes: Mapped[int]
    storage_path: Mapped[str] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(20), default="processing")
    error: Mapped[str | None] = mapped_column(String(300), nullable=True)
    page_count: Mapped[int | None] = mapped_column(nullable=True)
    flagged: Mapped[bool] = mapped_column(Boolean, default=False)
    ocr_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)  # v1.2: LIB-13
    source: Mapped[str | None] = mapped_column(String(300), nullable=True)
    license: Mapped[str | None] = mapped_column(String(100), nullable=True)
    tags: Mapped[list] = mapped_column(JSON, default=list)
    summary: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    cheat_sheet: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    last_opened_at: Mapped[datetime | None] = mapped_column(
        UTCDateTime, nullable=True, default=utcnow
    )
    uploaded_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    @property
    def needs_review(self) -> bool:
        if self.status != "ready":
            return False
        ref = self.last_opened_at or self.uploaded_at
        if ref is None:
            return False
        return (utcnow() - ref) > timedelta(days=7)


class ChunkRow(Base):
    __tablename__ = "chunks"
    # v1.18: ids of deleted chunks are never given out again (src/db.py upgrades old databases)
    __table_args__ = {"sqlite_autoincrement": True}
    id: Mapped[int] = mapped_column(primary_key=True)
    file_id: Mapped[int] = mapped_column(ForeignKey("files.id", ondelete="CASCADE"), index=True)
    page: Mapped[int]
    chunk_index: Mapped[int]
    text: Mapped[str] = mapped_column(Text)
    flagged: Mapped[bool] = mapped_column(Boolean, default=False)
    embedding: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    kind: Mapped[str] = mapped_column(String(20), default="text")  # v1.17: LIB-14, LIB-15
    line_start: Mapped[int | None] = mapped_column(Integer, nullable=True)  # v1.17: LIB-14
    line_end: Mapped[int | None] = mapped_column(Integer, nullable=True)  # v1.17: LIB-14


class ExamRow(Base):
    __tablename__ = "exams"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    course_id: Mapped[int | None] = mapped_column(
        ForeignKey("courses.id", ondelete="SET NULL"), index=True, nullable=True
    )
    title: Mapped[str] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(20), default="draft")
    source_file_ids: Mapped[list] = mapped_column(JSON, default=list)
    settings: Mapped[dict] = mapped_column(JSON, default=dict)
    topic: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class QuestionRow(Base):
    __tablename__ = "questions"
    id: Mapped[int] = mapped_column(primary_key=True)
    exam_id: Mapped[int] = mapped_column(ForeignKey("exams.id", ondelete="CASCADE"), index=True)
    position: Mapped[int]
    type: Mapped[str]
    text: Mapped[str] = mapped_column(Text)
    options: Mapped[list] = mapped_column(JSON, default=list)
    correct_answer: Mapped[str] = mapped_column(Text)
    explanation: Mapped[str] = mapped_column(Text)
    topic: Mapped[str] = mapped_column(String(120), default="")
    source_chunk_id: Mapped[int | None] = mapped_column(
        ForeignKey("chunks.id", ondelete="SET NULL"), index=True, nullable=True
    )
    edited: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(20), default="unverified")
    report_reason: Mapped[str | None] = mapped_column(String(20), nullable=True)
    original_answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    variants: Mapped[list] = mapped_column(JSON, default=list)
    # internal: AI explanations already written, keyed by the normalized student answer (EXM-22)
    why_cache: Mapped[dict] = mapped_column(JSON, default=dict)
    rubric: Mapped[list] = mapped_column(JSON, default=list)  # v1.6: EXM-24


# Exam.question_count / verified_count: counted in the same SELECT that loads the exam, so an
# exam card never shows settings.num_questions for an exam that has lost or dropped questions.
ExamRow.question_count = column_property(
    select(func.count(QuestionRow.id))
    .where(QuestionRow.exam_id == ExamRow.id, QuestionRow.status != "rejected")
    .correlate_except(QuestionRow)
    .scalar_subquery()
)
ExamRow.verified_count = column_property(
    select(func.count(QuestionRow.id))
    .where(QuestionRow.exam_id == ExamRow.id, QuestionRow.status == "verified")
    .correlate_except(QuestionRow)
    .scalar_subquery()
)


class AttemptRow(Base):
    __tablename__ = "attempts"
    id: Mapped[int] = mapped_column(primary_key=True)
    exam_id: Mapped[int] = mapped_column(ForeignKey("exams.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    mode: Mapped[str] = mapped_column(String(20), default="practice")
    started_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    submitted_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    answers: Mapped[list] = mapped_column(JSON, default=list)
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    questions: Mapped[list] = mapped_column(JSON, default=list)  # copy asked in this attempt
    reward: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # v1.6: PRG-06


# --- Chat, notifications, observability ---


class ConversationRow(Base):
    __tablename__ = "conversations"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(120))
    pinned: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    # v1.22: a side chat's main conversation (CHT-19); deleted with it
    parent_id: Mapped[int | None] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), nullable=True, index=True
    )


class MessageRow(Base):
    __tablename__ = "messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[int] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[str] = mapped_column(String(20))
    text: Mapped[str] = mapped_column(Text)
    route: Mapped[str | None] = mapped_column(String(50), nullable=True)
    sources: Mapped[list] = mapped_column(JSON, default=list)
    action: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    web_sources: Mapped[list] = mapped_column(JSON, default=list)  # v1.10 (IDEA-001 Phase 5)
    parts: Mapped[list | None] = mapped_column(JSON, default=list, nullable=True)  # v1.17: CHT-17
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class LessonStateRow(Base):  # v1.17: CHT-17 one lesson, cram or solve session of a conversation
    __tablename__ = "lesson_states"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    conversation_id: Mapped[int] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(10), default="active")
    topic: Mapped[str] = mapped_column(String(120), default="")
    file_ids: Mapped[list] = mapped_column(JSON, default=list)
    level: Mapped[str | None] = mapped_column(String(20), nullable=True)
    focus: Mapped[str | None] = mapped_column(String(20), nullable=True)
    unit_plan: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    cram_plan: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    solve_plan: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    current_unit: Mapped[int] = mapped_column(Integer, default=1)
    current_sub_unit: Mapped[int] = mapped_column(Integer, default=1)
    progress: Mapped[list] = mapped_column(JSON, default=list)
    attempts: Mapped[dict] = mapped_column(JSON, default=dict)
    integrity: Mapped[str] = mapped_column(String(20), default="unknown")
    learn_intent: Mapped[str | None] = mapped_column(String(20), nullable=True)
    revisit_declined_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    pending_quiz: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # v1.19: CHT-17
    pending_quiz_id: Mapped[str | None] = mapped_column(String(60), nullable=True)  # v1.19
    started_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)


class LessonAnswerRow(Base):  # v1.17: graded unit-quiz answers; count toward PRG-02 / PRG-05
    __tablename__ = "lesson_answers"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    lesson_id: Mapped[int] = mapped_column(
        ForeignKey("lesson_states.id", ondelete="CASCADE"), index=True
    )
    topic: Mapped[str] = mapped_column(String(120))
    item_type: Mapped[str] = mapped_column(String(20))
    correct: Mapped[bool] = mapped_column(Boolean)
    credit: Mapped[float] = mapped_column(Float)
    answered_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class FeedbackRow(Base):
    __tablename__ = "feedback"
    id: Mapped[int] = mapped_column(primary_key=True)
    message_id: Mapped[int] = mapped_column(
        ForeignKey("messages.id", ondelete="CASCADE"), index=True, unique=True
    )
    rating: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str | None] = mapped_column(String(20), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class NotificationRow(Base):
    __tablename__ = "notifications"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    type: Mapped[str] = mapped_column(String(30))
    text: Mapped[str] = mapped_column(String(300))
    link: Mapped[str] = mapped_column(String(200))
    read: Mapped[bool] = mapped_column(Boolean, default=False)
    dedupe_key: Mapped[str] = mapped_column(String(120), default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    __table_args__ = (UniqueConstraint("user_id", "dedupe_key"),)


class RequestLogRow(Base):
    __tablename__ = "request_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    conversation_id: Mapped[int] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), index=True
    )
    message_id: Mapped[int | None] = mapped_column(
        ForeignKey("messages.id", ondelete="SET NULL"), nullable=True
    )
    route: Mapped[str] = mapped_column(String(50))
    decided_by: Mapped[str] = mapped_column(String(10))
    confidence: Mapped[float] = mapped_column(Float)
    checks_passed: Mapped[list] = mapped_column(JSON, default=list)
    llm_calls: Mapped[int] = mapped_column(Integer, default=0)
    latency_ms: Mapped[int] = mapped_column(Integer)
    error_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    provider: Mapped[str | None] = mapped_column(String(20), nullable=True)  # v1.12
    tokens_in: Mapped[int] = mapped_column(Integer, default=0)  # v1.12
    tokens_out: Mapped[int] = mapped_column(Integer, default=0)  # v1.12


class AiUsageLogRow(Base):  # v1.13: one AI-using action outside chat (SET-05)
    __tablename__ = "ai_usage_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    feature: Mapped[str] = mapped_column(String(20))
    provider: Mapped[str | None] = mapped_column(String(20), nullable=True)
    llm_calls: Mapped[int] = mapped_column(Integer, default=0)
    tokens_in: Mapped[int] = mapped_column(Integer, default=0)
    tokens_out: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)


class SafetyEventRow(Base):
    __tablename__ = "safety_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    kind: Mapped[str] = mapped_column(String(30))
    detail: Mapped[str] = mapped_column(String(500))
    ref: Mapped[str | None] = mapped_column(String(60), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


# --- Coins, shop and the penguin mascot (v1.6: PRG-06, PRG-07, PRG-08) ---


class WalletRow(Base):
    __tablename__ = "wallets"
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    coins: Mapped[int] = mapped_column(Integer, default=0)
    answer_streak: Mapped[int] = mapped_column(Integer, default=0)
    best_answer_streak: Mapped[int] = mapped_column(Integer, default=0)
    equipped: Mapped[list] = mapped_column(JSON, default=list)


class CoinEventRow(Base):
    __tablename__ = "coin_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    amount: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(20))
    attempt_id: Mapped[int | None] = mapped_column(
        ForeignKey("attempts.id", ondelete="SET NULL"), nullable=True
    )
    item_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class OwnedItemRow(Base):
    __tablename__ = "owned_items"
    __table_args__ = (UniqueConstraint("user_id", "item_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    item_id: Mapped[str] = mapped_column(String(40))
    quantity: Mapped[int] = mapped_column(Integer, default=0)
