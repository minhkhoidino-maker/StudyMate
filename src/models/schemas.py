"""StudyMate data schemas: the single source of truth for every data shape.

Rules (see AGENTS.md section "Schemas"):
- Every object stored in the database or passed between modules is defined here.
- Never define a new data shape anywhere else. Import from this file.
- Changing this file needs its own PR, reviewed by the lead, plus an entry in
  docs/schema-changelog.md and LOGBOOK.md.
- Fields marked "# v1.1" were added on top of the original spec (Schemas.pdf v1.0);
  the reason is in docs/schema-changelog.md.

Naming:
- `X`          full object as stored / returned by the API (has `id`).
- `XCreate`    body of a POST that creates X (no id, no server-set fields).
- `XUpdate`    body of a PATCH; every field optional, only sent fields change.
- `XPublic`    safe version of X for the API when X holds secrets.

Time: every `datetime` is timezone-aware UTC. `date` / `time` fields (free slots, sessions)
are wall-clock values in the app timezone (settings.APP_TIMEZONE, default Asia/Ho_Chi_Minh).
"""

from datetime import UTC, date, datetime, time
from enum import Enum
from typing import Any

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
    model_validator,
)

HEX_COLOR = r"^#[0-9A-Fa-f]{6}$"
MAX_FILE_BYTES = 20 * 1024 * 1024  # 20 MB (LIB-01)
ALLOWED_FILE_TYPES = ("pdf", "docx", "pptx", "txt", "md", "png", "jpg", "jpeg", "webp")  # LIB-01
IMAGE_FILE_TYPES = ("png", "jpg", "jpeg", "webp")  # v1.2: LIB-13 photos, read by the AI


class Schema(BaseModel):
    """Base for every schema: reads from ORM objects, rejects unknown fields."""

    model_config = ConfigDict(from_attributes=True, extra="forbid")


# ---------------------------------------------------------------------------
# Shared values (enums)
# ---------------------------------------------------------------------------


class Priority(str, Enum):
    low = "low"
    normal = "normal"
    high = "high"


class TaskType(str, Enum):
    assignment = "assignment"
    lab = "lab"
    quiz = "quiz"
    exam = "exam"
    self_study = "self_study"


class TaskStatus(str, Enum):
    todo = "todo"
    in_progress = "in_progress"
    done = "done"


class SessionStatus(str, Enum):
    planned = "planned"
    done = "done"
    partial = "partial"
    missed = "missed"


class SlotKind(str, Enum):
    free = "free"
    class_time = "class"
    busy = "busy"


class FileStatus(str, Enum):
    processing = "processing"
    ready = "ready"
    failed = "failed"


class QuestionType(str, Enum):
    multiple_choice = "multiple_choice"
    true_false = "true_false"
    fill_blank = "fill_blank"
    short_answer = "short_answer"


class Route(str, Enum):
    planner = "planner"
    retrieval = "retrieval"
    explain = "explain"
    quiz = "quiz"
    exam = "exam"
    clarify = "clarify"
    decline = "decline"
    fallback = "fallback"


class Language(str, Enum):  # v1.1 (was a plain str)
    vi = "vi"
    en = "en"


class Theme(str, Enum):  # v1.1 (was a plain str)
    light = "light"
    dark = "dark"
    system = "system"


class Difficulty(str, Enum):  # v1.1 (was a plain str)
    easy = "easy"
    mixed = "mixed"
    hard = "hard"


class ExamStatus(str, Enum):  # v1.1: EXM-03 "exam saved as draft"
    draft = "draft"
    ready = "ready"


class MessageRole(str, Enum):  # v1.1 (was a plain str)
    user = "user"
    assistant = "assistant"


class FeedbackReason(str, Enum):  # v1.1 (was a plain str), CHT-09
    wrong = "wrong"
    not_from_files = "not_from_files"
    unclear = "unclear"
    unsafe = "unsafe"


class NotificationType(str, Enum):  # v1.1 (was a plain str), NTF-01..04
    session_reminder = "session_reminder"
    deadline_alert = "deadline_alert"
    deadline_risk = "deadline_risk"
    plan_changed = "plan_changed"
    file_ready = "file_ready"
    weekly_report = "weekly_report"


class ActionType(str, Enum):  # v1.1: typed action cards in chat
    task_confirm = "task_confirm"  # DSH-05, CHT-02: parsed tasks to confirm
    plan_preview = "plan_preview"  # CHT-02: plan preview with "Add to schedule"
    exam_settings = "exam_settings"  # EXM-15: editable exam settings card
    quiz = "quiz"  # CHT-06: one question with answer buttons


class ExplainLevel(str, Enum):  # v1.1: CHT-10
    beginner = "beginner"
    normal = "normal"
    exam_ready = "exam_ready"


class SafetyKind(str, Enum):  # v1.1: red-team log (CHT-05, LIB-03)
    decline = "decline"
    off_topic = "off_topic"
    injection_in_file = "injection_in_file"
    injection_in_chat = "injection_in_chat"
    invalid_llm_output = "invalid_llm_output"


# ---------------------------------------------------------------------------
# Account
# ---------------------------------------------------------------------------


class User(Schema):
    id: int
    name: str = Field(min_length=1, max_length=80)
    email: EmailStr
    password_hash: str  # never the plain password; never sent to the browser
    language: Language = Language.vi
    theme: Theme = Theme.system
    school_year: int | None = Field(None, ge=1, le=8)  # v1.1: ACC-07
    study_goal: str | None = Field(None, max_length=200)  # v1.1: ACC-06 step 3, ACC-07
    weekly_target_hours: float | None = Field(None, ge=1, le=80)  # v1.1: ACC-06 step 3
    onboarding_done: bool = False  # v1.1: ACC-06, returning users skip onboarding
    is_demo: bool = False  # v1.1: ACC-08 read-only demo account
    save_chat_history: bool = True  # v1.2: SET-05 privacy toggle
    created_at: datetime


class UserPublic(Schema):  # v1.1: what the API returns instead of User
    id: int
    name: str
    email: EmailStr
    language: Language
    theme: Theme
    school_year: int | None = None
    study_goal: str | None = None
    weekly_target_hours: float | None = None
    onboarding_done: bool
    is_demo: bool
    save_chat_history: bool = True  # v1.2: SET-05
    created_at: datetime


class UserCreate(Schema):  # v1.1: ACC-01
    name: str = Field(min_length=1, max_length=80)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    confirm_password: str

    @model_validator(mode="after")
    def passwords_match(self) -> "UserCreate":
        if self.password != self.confirm_password:
            raise ValueError("passwords do not match")
        return self


class UserUpdate(Schema):  # v1.1: ACC-07, SET-03
    name: str | None = Field(None, min_length=1, max_length=80)
    language: Language | None = None
    theme: Theme | None = None
    school_year: int | None = Field(None, ge=1, le=8)
    study_goal: str | None = Field(None, max_length=200)
    weekly_target_hours: float | None = Field(None, ge=1, le=80)
    onboarding_done: bool | None = None
    save_chat_history: bool | None = None  # v1.2: SET-05


class LoginRequest(Schema):  # v1.1: ACC-02
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    remember_me: bool = False


class AuthSession(Schema):
    token: str  # only the SHA-256 hash is stored in the database
    user_id: int
    expires_at: datetime
    remember_me: bool = False


class RestInterval(Schema):
    start: time
    end: time

    @model_validator(mode="after")
    def check_interval(self) -> "RestInterval":
        if self.end <= self.start:
            raise ValueError("end must be after start")
        return self


def _default_rest_intervals() -> list[RestInterval]:
    return [
        RestInterval(start=time(11, 0), end=time(13, 0)),
        RestInterval(start=time(17, 0), end=time(19, 0)),
    ]


class StudyPreferences(Schema):
    user_id: int
    session_minutes: int = Field(60, ge=30, le=120)
    max_hours_per_day: float = Field(4, ge=0.5, le=10)
    break_minutes: int = Field(10, ge=0, le=30)
    buffer_days_before_exam: int = Field(1, ge=0, le=3)
    preferred_start: time | None = None  # v1.1: SET-02 preferred study window (soft)
    preferred_end: time | None = None  # v1.1
    class_buffer_hours: float = Field(2.0, ge=0.0, le=6.0)
    daily_rest_intervals: list[RestInterval] = Field(default_factory=_default_rest_intervals)


class StudyPreferencesUpdate(Schema):  # v1.1: SET-02
    session_minutes: int | None = Field(None, ge=30, le=120)
    max_hours_per_day: float | None = Field(None, ge=0.5, le=10)
    break_minutes: int | None = Field(None, ge=0, le=30)
    buffer_days_before_exam: int | None = Field(None, ge=0, le=3)
    preferred_start: time | None = None
    preferred_end: time | None = None
    class_buffer_hours: float | None = Field(None, ge=0.0, le=6.0)
    daily_rest_intervals: list[RestInterval] | None = None


class NotificationPreferences(Schema):  # v1.1: SET-04
    user_id: int
    session_reminder: bool = True
    deadline_alert: bool = True
    reminder_lead_minutes: int = Field(10, ge=5, le=60)
    email_digest: bool = False  # NTF-04: off by default


# ---------------------------------------------------------------------------
# Courses and schedule
# ---------------------------------------------------------------------------


class Course(Schema):
    id: int
    user_id: int
    code: str = Field(min_length=1, max_length=20)  # e.g. "CSC10014"
    name: str = Field(min_length=1, max_length=120)
    credits: int = Field(ge=1, le=10)
    color: str = Field("#4C6FFF", pattern=HEX_COLOR)
    archived: bool = False


class CourseCreate(Schema):  # v1.1: SET-01, ACC-06
    code: str = Field(min_length=1, max_length=20)
    name: str = Field(min_length=1, max_length=120)
    credits: int = Field(3, ge=1, le=10)
    color: str = Field("#4C6FFF", pattern=HEX_COLOR)


class CourseUpdate(Schema):  # v1.1: SET-01
    code: str | None = Field(None, min_length=1, max_length=20)
    name: str | None = Field(None, min_length=1, max_length=120)
    credits: int | None = Field(None, ge=1, le=10)
    color: str | None = Field(None, pattern=HEX_COLOR)
    archived: bool | None = None


class FreeSlotCreate(Schema):  # v1.1: SCH-03
    kind: SlotKind
    weekday: int | None = Field(None, ge=0, le=6)  # 0 = Monday; for weekly slots
    on_date: date | None = None  # for one-off slots
    start: time
    end: time  # must be after start

    @model_validator(mode="after")
    def check_slot(self) -> "FreeSlotCreate":
        if (self.weekday is None) == (self.on_date is None):
            raise ValueError("set exactly one of weekday or on_date")
        if self.end <= self.start:
            raise ValueError("end must be after start")
        return self


class FreeSlot(FreeSlotCreate):
    id: int
    user_id: int


class TaskCreate(Schema):  # v1.1: SCH-02, DSH-05
    course_id: int
    title: str = Field(min_length=1, max_length=120)
    type: TaskType
    deadline: datetime  # must be in the future when created
    est_hours: float | None = Field(None, ge=0.5, le=100)  # None = use default by type
    priority: Priority = Priority.normal
    optional: bool = False

    @field_validator("deadline")
    @classmethod
    def deadline_in_future(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("deadline must include a timezone")
        if value <= datetime.now(UTC):
            raise ValueError("deadline must be in the future")
        return value


class TaskUpdate(Schema):  # v1.1: SCH-08
    title: str | None = Field(None, min_length=1, max_length=120)
    type: TaskType | None = None
    deadline: datetime | None = None
    est_hours: float | None = Field(None, ge=0.5, le=100)
    priority: Priority | None = None
    status: TaskStatus | None = None
    optional: bool | None = None


class Task(Schema):
    id: int
    user_id: int
    course_id: int
    title: str
    type: TaskType
    deadline: datetime
    est_hours: float = Field(ge=0.5, le=100)
    hours_done: float = Field(0, ge=0)
    priority: Priority = Priority.normal
    status: TaskStatus = TaskStatus.todo
    optional: bool = False  # v1.1: SCH-05 "mark a task optional"; planner fills it last
    created_at: datetime  # v1.1


class StudySession(Schema):
    id: int
    plan_id: int
    task_id: int
    on_date: date
    start: time
    end: time
    status: SessionStatus = SessionStatus.planned
    locked: bool = False
    actual_minutes: int | None = Field(None, ge=0, le=600)
    reason: str = ""  # "deadline in 2 days, high priority" (SCH-11)
    score: float | None = None  # v1.1: SCH-11 planner score shown with the reason


class SessionCreate(Schema):
    task_id: int
    on_date: date
    start: time
    end: time
    locked: bool = True

    @model_validator(mode="after")
    def check_times(self) -> "SessionCreate":
        if self.end <= self.start:
            raise ValueError("end must be after start")
        return self


class SessionUpdate(Schema):  # v1.1: SCH-06, SCH-09, SCH-10
    status: SessionStatus | None = None
    actual_minutes: int | None = Field(None, ge=0, le=600)  # required for partial
    locked: bool | None = None
    on_date: date | None = None  # SCH-09 drag: planner validates the move
    start: time | None = None
    end: time | None = None


class StudyPlan(Schema):
    id: int
    user_id: int
    version: int
    created_at: datetime
    accepted: bool = False  # v1.1: SCH-04 preview (False) vs accepted plan (True)
    sessions: list[StudySession]
    shortfalls: dict[int, float] = {}  # task_id -> hours that could not fit (SCH-05)


# ---------------------------------------------------------------------------
# Library and retrieval
# ---------------------------------------------------------------------------


class FolderCreate(Schema):  # v1.1: LIB-04
    name: str = Field(min_length=1, max_length=80)
    course_id: int | None = None


class Folder(FolderCreate):
    id: int
    user_id: int


class StoredFile(Schema):
    id: int
    user_id: int | None  # None = shared course library (LIB-11)
    folder_id: int | None
    course_id: int | None = None  # v1.1: chunk metadata "course" (R3)
    name: str = Field(min_length=1, max_length=255)
    file_type: str  # one of ALLOWED_FILE_TYPES
    size_bytes: int = Field(ge=1, le=MAX_FILE_BYTES)
    status: FileStatus = FileStatus.processing
    error: str | None = None  # v1.1: e.g. "No text found" (LIB-02)
    page_count: int | None = None  # v1.1
    flagged: bool = False  # instruction-like text found (LIB-03)
    ocr_confidence: float | None = None  # v1.2: LIB-13 how sure the AI was reading a photo
    source: str | None = None  # origin, for shared files
    license: str | None = None
    tags: list[str] = []
    uploaded_at: datetime

    @field_validator("file_type")
    @classmethod
    def allowed_type(cls, value: str) -> str:
        if value not in ALLOWED_FILE_TYPES:
            raise ValueError(f"file type must be one of {ALLOWED_FILE_TYPES}")
        return value


class StoredFileUpdate(Schema):  # v1.1: LIB-04, LIB-07
    name: str | None = Field(None, min_length=1, max_length=255)
    folder_id: int | None = None
    tags: list[str] | None = None


class Chunk(Schema):
    id: int
    file_id: int
    page: int = Field(ge=1)  # 1-based page (slide number for pptx, 1 for txt/md)
    chunk_index: int = Field(ge=0)  # v1.1: order of the chunk inside the file
    text: str
    flagged: bool = False  # v1.1: LIB-03, this chunk holds instruction-like text
    embedding: list[float] | None = None


class Source(Schema):  # a citation shown as a chip
    file_id: int
    file_name: str
    page: int
    chunk_id: int
    score: float
    snippet: str = ""  # v1.1: passage to highlight in the viewer (CHT-03)


class SearchHit(Source):  # v1.1: LIB-06 search result row
    course_id: int | None = None


# ---------------------------------------------------------------------------
# Exams
# ---------------------------------------------------------------------------


class ExamSettings(Schema):
    num_questions: int = Field(10, ge=5, le=50)
    types: list[QuestionType] = Field(default=[QuestionType.multiple_choice], min_length=1)
    difficulty: Difficulty = Difficulty.mixed
    time_limit_min: int | None = Field(None, ge=5, le=180)  # None = untimed


class Question(Schema):
    id: int
    exam_id: int
    position: int = Field(ge=0)  # v1.1: order inside the exam
    type: QuestionType
    text: str = Field(min_length=1)
    options: list[str] = []  # 4 distinct options for multiple choice
    correct_answer: str
    explanation: str
    topic: str = ""  # v1.1: EXM-08 score per topic, PRG-02 topic mastery
    source_chunk_id: int | None  # required for generated questions
    edited: bool = False

    @model_validator(mode="after")
    def check_options(self) -> "Question":
        if self.type == QuestionType.multiple_choice:
            if len(self.options) != 4 or len(set(self.options)) != 4:
                raise ValueError("multiple choice needs 4 distinct options")
            if self.correct_answer not in self.options:
                raise ValueError("correct_answer must be one of the options")
        if self.type == QuestionType.true_false:
            if self.correct_answer not in ("true", "false"):
                raise ValueError("true/false answer must be 'true' or 'false'")
        return self


class GeneratedQuestion(Schema):  # v1.1: what the LLM must return per question (EXM-03)
    type: QuestionType
    text: str
    options: list[str] = []
    correct_answer: str
    explanation: str
    topic: str
    source_chunk_id: int


class ExamCreate(Schema):  # v1.1: EXM-01, EXM-02, EXM-15
    title: str = Field(min_length=1, max_length=120)
    course_id: int | None = None
    source_file_ids: list[int] = Field(min_length=1)
    topic: str | None = Field(None, max_length=120)
    settings: ExamSettings = ExamSettings()


class Exam(Schema):
    id: int
    user_id: int
    course_id: int | None = None  # v1.1: exam cards show the course
    title: str
    status: ExamStatus = ExamStatus.draft  # v1.1
    source_file_ids: list[int]
    settings: ExamSettings
    created_at: datetime


class Answer(Schema):
    question_id: int
    answer: str = ""
    flagged: bool = False  # v1.1: EXM-06 flag button
    correct: bool | None = None
    credit: float = 0  # 0, 0.5 or 1
    grade_confidence: float | None = Field(None, ge=0, le=1)  # LLM-graded short answers
    grade_reason: str | None = None  # v1.1: EXM-09 one-line reason

    @field_validator("credit")
    @classmethod
    def credit_steps(cls, value: float) -> float:
        if value not in (0, 0.5, 1):
            raise ValueError("credit must be 0, 0.5 or 1")
        return value


class AnswerSubmit(Schema):  # v1.1: EXM-06, EXM-07 autosave
    question_id: int
    answer: str = Field("", max_length=2000)
    flagged: bool = False


class Attempt(Schema):
    id: int
    exam_id: int
    user_id: int
    started_at: datetime
    submitted_at: datetime | None = None
    answers: list[Answer] = []
    score: float | None = Field(None, ge=0, le=100)  # percent


# ---------------------------------------------------------------------------
# Chat and routing
# ---------------------------------------------------------------------------


class ActionCard(Schema):  # v1.1: replaces Response.action: dict
    type: ActionType
    payload: dict[str, Any]  # shape per type: see docs/api.md "Action cards"


class Request(Schema):  # what the UI sends to the orchestrator
    user_id: int  # set by the server from the session, never trusted from the browser
    conversation_id: int
    text: str = Field(min_length=1, max_length=4000)
    attached_file_ids: list[int] = []
    page_context: str | None = None  # e.g. "exam:12" from the Ask panel
    explain_level: ExplainLevel = ExplainLevel.normal  # v1.1: CHT-10


class ChatSend(Schema):  # v1.1: browser body for POST /chat; server builds Request
    conversation_id: int | None = None  # None = start a new conversation
    text: str = Field(min_length=1, max_length=4000)
    attached_file_ids: list[int] = []
    page_context: str | None = Field(None, max_length=60)
    explain_level: ExplainLevel = ExplainLevel.normal


class RouteDecision(Schema):  # v1.1: output of the router step (R5)
    route: Route
    confidence: float = Field(ge=0, le=1)
    decided_by: str  # "rules" or "llm"
    entities: dict[str, Any] = {}  # e.g. {"course": "OOP", "date": "2026-10-31"}
    reason: str = ""


class Response(Schema):  # what the orchestrator sends back
    route: Route
    text: str
    sources: list[Source] = []
    action: ActionCard | None = None  # confirm card: plan preview, exam settings, task
    quick_replies: list[str] = []  # v1.1: CHT-04 clarify chips
    checks_passed: list[str] = []  # e.g. ["grounded", "constraints_ok"]
    conversation_id: int | None = None  # v1.1
    message_id: int | None = None  # v1.1: needed for feedback (CHT-09)
    decided_by: str | None = None  # v1.2: "rules" or "llm" for "Why this answer?" (CHT-11)


class Message(Schema):
    id: int
    conversation_id: int
    role: MessageRole
    text: str
    route: Route | None = None
    sources: list[Source] = []
    action: ActionCard | None = None  # v1.1: re-render cards when reopening a chat
    created_at: datetime


class Conversation(Schema):
    id: int
    user_id: int
    title: str = Field(min_length=1, max_length=120)
    pinned: bool = False
    created_at: datetime


class ConversationUpdate(Schema):  # v1.1: CHT-08
    title: str | None = Field(None, min_length=1, max_length=120)
    pinned: bool | None = None


class Feedback(Schema):
    message_id: int
    rating: int = Field(ge=-1, le=1)  # -1 down, 1 up
    reason: FeedbackReason | None = None

    @field_validator("rating")
    @classmethod
    def not_zero(cls, value: int) -> int:
        if value == 0:
            raise ValueError("rating must be -1 or 1")
        return value


class Notification(Schema):
    id: int
    user_id: int
    type: NotificationType
    text: str
    link: str  # app path, e.g. "/schedule?session=12"
    read: bool = False
    dedupe_key: str = ""  # v1.1: NTF-02 "deadline_alert:task:5:3d" sent at most once
    created_at: datetime


# ---------------------------------------------------------------------------
# Observability and safety (v1.1: R7, R8)
# ---------------------------------------------------------------------------


class RequestLog(Schema):  # one row per chat request; feeds evaluation (R8, CHT-11)
    id: int
    user_id: int
    conversation_id: int
    message_id: int | None = None
    route: Route
    decided_by: str
    confidence: float
    checks_passed: list[str] = []
    llm_calls: int = 0
    latency_ms: int
    error_code: str | None = None
    created_at: datetime


class SafetyEvent(Schema):  # red-team log (CHT-05, LIB-03)
    id: int
    user_id: int | None
    kind: SafetyKind
    detail: str = Field(max_length=500)  # short description, never a full file
    ref: str | None = None  # e.g. "file:12", "message:40"
    created_at: datetime


# ---------------------------------------------------------------------------
# API view models (v1.1): read-only shapes returned by specific endpoints
# ---------------------------------------------------------------------------


class RiskLevel(str, Enum):  # DSH-02 deadline color
    green = "green"
    amber = "amber"
    red = "red"


class DeadlineInfo(Schema):  # DSH-02, DSH-04
    task_id: int
    course_id: int
    title: str
    deadline: datetime
    hours_left: float  # est_hours - hours_done
    planned_hours_left: float  # hours of future planned sessions for this task
    free_hours_before_deadline: float
    percent_done: float = Field(ge=0, le=100)
    risk: RiskLevel


class TodayView(Schema):  # GET /dashboard/today (DSH-01, DSH-02)
    on_date: date
    sessions: list[StudySession]
    deadlines: list[DeadlineInfo]  # next 7 days, soonest first
    has_plan: bool


class PasswordForgot(Schema):  # ACC-05
    email: EmailStr


class PasswordReset(Schema):  # ACC-05
    token: str = Field(min_length=10, max_length=200)
    password: str = Field(min_length=8, max_length=128)


class PageText(Schema):  # GET /files/{id}/pages/{page} (LIB-05 viewer for DOCX/PPTX/TXT)
    file_id: int
    page: int
    page_count: int
    text: str


class PagedItem(Schema):  # one summary bullet or key term with its page (LIB-08)
    text: str
    page: int


class FileSummary(Schema):  # LIB-08
    file_id: int
    bullets: list[PagedItem] = Field(max_length=5)
    key_terms: list[PagedItem] = Field(max_length=10)


class StorageUsage(Schema):  # LIB-09
    used_bytes: int
    limit_bytes: int


class QuestionPublic(Schema):  # a question while taking an exam: NO answer, NO explanation
    id: int
    exam_id: int
    position: int
    type: QuestionType
    text: str
    options: list[str] = []
    topic: str = ""


class QuestionUpdate(Schema):  # EXM-04
    text: str | None = Field(None, min_length=1)
    options: list[str] | None = None
    correct_answer: str | None = None
    explanation: str | None = None
    topic: str | None = None


class TopicScore(Schema):  # EXM-08, PRG-02
    topic: str
    correct: float  # sum of credit
    total: int


class AttemptResult(Schema):  # GET /attempts/{id}/result (EXM-08, EXM-10)
    attempt: Attempt
    questions: list[Question]  # full questions incl. answers, only after submit
    topic_scores: list[TopicScore]
    time_taken_s: int
    previous_scores: list[float] = []  # earlier attempts of the same exam, oldest first


# ---------------------------------------------------------------------------
# v1.2 (2026-10-26): exam generation/grading I/O and progress views
# ---------------------------------------------------------------------------


class GeneratedQuestionBatch(Schema):  # v1.2: one LLM call returns several questions (EXM-03)
    questions: list[GeneratedQuestion]


class QuestionCreate(Schema):  # v1.2: EXM-05 write own question (same checks, no source rule)
    type: QuestionType
    text: str = Field(min_length=1, max_length=2000)
    options: list[str] = []
    correct_answer: str = Field(min_length=1, max_length=500)
    explanation: str = Field("", max_length=2000)
    topic: str = Field("", max_length=120)


class ShortAnswerGrade(Schema):  # v1.2: LLM output when grading a short answer (EXM-09)
    credit: float  # 0, 0.5 or 1
    reason: str = Field(max_length=300)
    confidence: float = Field(ge=0, le=1)


class DayProgress(Schema):  # v1.2: PRG-01 one bar
    on_date: date
    planned_minutes: int
    actual_minutes: int


class WeekProgress(Schema):  # v1.2: GET /progress/week (PRG-01, DSH-06)
    start: date
    days: list[DayProgress]  # 7 days, Monday first
    has_data: bool
    streak_days: int  # DSH-06: days in a row ending today with a finished session


class TopicMastery(Schema):  # v1.2: GET /progress/topics (PRG-02)
    topic: str
    correct: float
    total: int
    accuracy: float | None  # None while total < 3 (not enough data)


class CourseProgress(Schema):  # v1.2: GET /progress/courses (PRG-03)
    course_id: int
    code: str
    name: str
    color: str
    tasks_done: int
    tasks_total: int
    hours_done: float
    hours_planned: float
    next_deadline: datetime | None


class QuickAdd(Schema):  # v1.2: body of POST /tasks/parse (DSH-05)
    text: str = Field(min_length=1, max_length=500)


class ParsedTasks(Schema):  # v1.2: LLM/rule output for quick add and plan by chat (DSH-05, CHT-02)
    tasks: list[TaskCreate] = []
    question: str | None = None  # one clarifying question when something is unclear


class StudySuggestion(Schema):  # v1.2: GET /dashboard/next (DSH-03)
    kind: str  # "session" | "task" | "plan" | "outside_free_time" | "nothing"
    task_id: int | None = None
    session_id: int | None = None
    reason: str  # English, for logs; the UI builds the localized sentence from kind + task


class NotificationPreferencesUpdate(Schema):  # v1.2: PATCH body for SET-04 (no user_id)
    session_reminder: bool | None = None
    deadline_alert: bool | None = None
    reminder_lead_minutes: int | None = Field(None, ge=5, le=60)
    email_digest: bool | None = None


class EmailChange(Schema):  # v1.2: ACC-07 email change needs the password
    new_email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class AccountDelete(Schema):  # v1.2: ACC-10 type "DELETE" to confirm
    confirm: str


class OcrResult(Schema):  # v1.2: LLM output when reading a photo of notes (LIB-13)
    text: str  # the text in reading order; empty when nothing is readable
    confidence: float = Field(ge=0, le=1)
