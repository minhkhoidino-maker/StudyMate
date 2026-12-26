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
from typing import Annotated, Any, Literal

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
# v1.17: LIB-14 source code, read as text and chunked by lines
CODE_FILE_TYPES = (
    "py", "js", "ts", "jsx", "tsx", "java", "c", "h", "cpp", "hpp",
    "cs", "go", "rs", "kt", "php", "rb", "sql", "sh",
)  # fmt: skip
ALLOWED_FILE_TYPES = (
    "pdf",
    "docx",
    "pptx",
    "odp",  # v1.23: OpenDocument slides (LibreOffice Impress), LIB-01
    "txt",
    "md",
    "png",
    "jpg",
    "jpeg",
    "webp",
    *CODE_FILE_TYPES,
)  # LIB-01; v1.17: + code files (LIB-14); v1.23: + odp
IMAGE_FILE_TYPES = ("png", "jpg", "jpeg", "webp")  # v1.2: LIB-13 photos, read by the AI
VIDEO_FILE_TYPES = ("mp4", "webm")  # v2.4: uploaded video → Video asset (A13)
BOOK_FILE_TYPES = (  # v2.4: what POST /books/upload reads (A13, Q1 "Special files")
    *ALLOWED_FILE_TYPES, "odt", "xlsx", "csv", "ipynb", *VIDEO_FILE_TYPES,
)  # fmt: skip
DOC_CARD_FILE_TYPES = (  # v2.24: study document attachments on a Book whiteboard File card
    "pdf", "docx", "pptx", "odt", "odp", "xlsx", "csv", "ipynb", "txt", "md",
)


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
    essay = "essay"  # v1.6: EXM-24 long answer graded by rubric, typed or from a photo


class Route(str, Enum):
    planner = "planner"
    retrieval = "retrieval"
    explain = "explain"
    quiz = "quiz"
    exam = "exam"
    clarify = "clarify"
    decline = "decline"
    fallback = "fallback"
    general = "general"  # v1.7: short harmless general question (CHT-05, ADR 0006)
    web = "web"  # v1.10: "tìm trên mạng": answer from web search results (IDEA-001 Phase 5)


class Language(str, Enum):  # v1.1 (was a plain str)
    vi = "vi"
    en = "en"


class Theme(str, Enum):  # v1.1 (was a plain str)
    light = "light"
    dark = "dark"
    system = "system"


class Difficulty(str, Enum):  # v1.1 (was a plain str)
    easy = "easy"
    medium = "medium"  # v1.5: EXM-02 four levels
    hard = "hard"
    mixed = "mixed"


class GradedBy(str, Enum):  # v1.6: EXM-09 who decided a free-text grade
    rules = "rules"  # deterministic matching was sure; no AI call
    ai = "ai"
    fallback = "fallback"  # the AI was not available: keyword match, "check yourself"


CREDIT_STEPS = (0, 0.25, 0.5, 0.75, 1)  # v1.6: quarters for rubric-graded essays (EXM-24)


class ExamStatus(str, Enum):  # v1.1: EXM-03 "exam saved as draft"
    draft = "draft"
    ready = "ready"


class AttemptMode(str, Enum):  # v1.5: EXM-16, EXM-18, EXM-23
    practice = "practice"  # feedback after each question, untimed; verifies the questions
    exam = "exam"  # verified questions only, reworded, timed, feedback after submit
    survival = "survival"  # one question at a time until the third wrong answer


class QuestionStatus(str, Enum):  # v1.5: EXM-16, EXM-17
    unverified = "unverified"  # the student has not seen the answer yet
    verified = "verified"  # seen in practice and not reported, fixed, or written by the student
    reported = "reported"  # reported as wrong, waiting for the student's decision
    rejected = "rejected"  # dropped by the student: never asked again


class ReportReason(str, Enum):  # v1.5: EXM-17
    wrong_answer = "wrong_answer"
    unclear = "unclear"
    not_in_source = "not_in_source"


class ResolveAction(str, Enum):  # v1.5: EXM-17
    keep = "keep"  # the stored answer was right after all
    fix = "fix"  # replace the answer
    reject = "reject"  # drop the question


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
    low_day = "low_day"  # v2.11: A18 / D16, one 20:00 reminder on a low day
    review_due = "review_due"  # v2.19: Quiz game cards are due, sent at the A23 hour


class ActionType(str, Enum):  # v1.1: typed action cards in chat
    task_confirm = "task_confirm"  # DSH-05, CHT-02: parsed tasks to confirm
    plan_preview = "plan_preview"  # CHT-02: plan preview with "Add to schedule"
    exam_settings = "exam_settings"  # EXM-15: editable exam settings card
    quiz = "quiz"  # CHT-06: one question with answer buttons
    task_update = "task_update"  # v1.8: CHT-02 mark done / new deadline / priority, confirm first
    task_delete = "task_delete"  # v1.8: CHT-02, SCH-08 delete a task, confirm first
    session_change = "session_change"  # v1.8: CHT-02 move or skip a study session, confirm first
    task_pick = "task_pick"  # v1.8: CHT-02 several tasks match: the student picks one
    session_create = "session_create"  # v1.17: one new study session, confirm first
    # v1.22: one change shown on the schedule at once, saved only by its Save button (ADR 0019)
    schedule_draft = "schedule_draft"
    # v1.24: CHT-16 a course written from web sources; "Save to Library" stores it as a .md file
    course_save = "course_save"


class ChatActionOp(str, Enum):  # v1.8: what a chat message asks to change (CHT-02)
    task_done = "task_done"
    task_deadline = "task_deadline"
    task_priority = "task_priority"
    task_delete = "task_delete"
    session_move = "session_move"
    session_skip = "session_skip"
    progress = "progress"  # read only: "how much did I study this week?"


class SafetyKind(str, Enum):  # v1.1: red-team log (CHT-05, LIB-03)
    decline = "decline"
    off_topic = "off_topic"
    injection_in_file = "injection_in_file"
    injection_in_chat = "injection_in_chat"
    invalid_llm_output = "invalid_llm_output"
    graded_work = "graded_work"  # v2.15: answered with a learn nudge, kept as evidence (WP16)


class LearnerLevel(str, Enum):  # v1.17: ACC-12 who the student is; cards pick wording by it
    primary = "primary"  # 6-11
    middle = "middle"  # 11-15
    high = "high"  # 15-18
    university = "university"


class LevelSource(str, Enum):  # v1.17: ACC-12 how learner_level was set
    inferred = "inferred"  # guessed from messages/files; the student can correct it (chip)
    student = "student"  # chosen by the student; never overwritten by a guess


class AquariumScene(str, Enum):  # v1.17: SET-07 the animated aquarium scene, stored per account
    lively = "lively"
    calm = "calm"
    off = "off"


class ChunkKind(str, Enum):  # v1.17: LIB-14, LIB-15 what a chunk's text came from
    text = "text"
    slide = "slide"
    code = "code"  # source code, cut at line ends (line_start/line_end)
    image_ocr = "image_ocr"  # text read from a photo upload (LIB-13)
    figure = "figure"  # a picture inside a file, described by read_diagram (LIB-15)


def _not_null(value: Any) -> Any:
    """PATCH bodies: a field whose column is NOT NULL may be left out, never sent as null
    (v1.17, BUG-03: null used to reach the database and fail with 500)."""
    if value is None:
        raise ValueError("may be left out but not null")
    return value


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
    learner_level: LearnerLevel | None = None  # v1.17: ACC-12, None = not known yet
    learner_level_source: LevelSource | None = None  # v1.17: ACC-12
    ai_enabled: bool = True  # v2.0: the No-AI switch (ADR 0020, D10)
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
    learner_level: LearnerLevel | None = None  # v1.17: ACC-12
    learner_level_source: LevelSource | None = None  # v1.17: ACC-12
    ai_enabled: bool = True  # v2.0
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
    # v1.17: ACC-12 the student's own choice (the server then sets learner_level_source=student)
    learner_level: LearnerLevel | None = None
    ai_enabled: bool | None = None  # v2.0: the No-AI switch on the account page

    _no_null = field_validator(
        "name", "language", "theme", "onboarding_done", "save_chat_history", "ai_enabled"
    )(_not_null)  # v1.17: BUG-03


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
    aquarium_scene: AquariumScene = AquariumScene.lively  # v1.17: SET-07
    chat_backdrop: bool = True  # v1.18: SET-07 aquarium scene behind the chat, on or off
    rest_weekdays: list[int] = []  # v2.0: R6 weekly rest days, 0 = Monday
    rest_dates: list[date] = []  # v2.0: R6 specific rest dates (holidays)
    spare_share: float = Field(0.2, ge=0, le=0.5)  # v2.0: R34 spare room kept free
    study_dates: list[date] = []  # v2.9: R7 rest days the student opened with "Study today"
    refused_rules: list["PlanRule"] = []  # v2.10: R36 rules that may not be broken for a deadline

    @field_validator("rest_weekdays", "rest_dates", "study_dates", "refused_rules", mode="before")
    @classmethod
    def rest_default(cls, value: Any) -> Any:
        return value or []  # a column added to an existing local database is NULL


class AiKeyProvider(str, Enum):  # v1.11: the student's own AI key (IDEA-005)
    openai = "openai"
    openrouter = "openrouter"
    anthropic = "anthropic"
    gemini = "gemini"
    groq = "groq"
    mistral = "mistral"
    deepseek = "deepseek"


class AiKeyStatus(str, Enum):  # v1.11 (IDEA-005)
    ok = "ok"  # the last test call answered
    failed = "failed"  # the last test failed (wrong key, no credit, model gone...)


class AiKeyCreate(Schema):  # v1.11: PUT body; the key is tested before it is stored (IDEA-005)
    provider: AiKeyProvider
    api_key: str = Field(min_length=8, max_length=300)
    model: str | None = Field(None, max_length=120)  # None: the strongest model the key can use


class AiKeyUpdate(Schema):  # v1.11: pick another model of the same key (IDEA-005)
    model: str = Field(min_length=1, max_length=120)


class AiModelOption(Schema):  # v1.11: one model the key can use, ranked by code (IDEA-005)
    id: str
    score: int = Field(ge=0, le=100)  # estimated capability from the model's name


class AiKeyPublic(Schema):  # v1.11: what the app shows; never the key itself (IDEA-005)
    provider: AiKeyProvider
    model: str
    key_hint: str  # last 4 characters, e.g. "…a1b2"
    status: AiKeyStatus
    message: str = ""  # the provider's short error after a failed test
    models: list[AiModelOption] = []  # strongest first
    checked_at: datetime | None = None


class StudyPreferencesUpdate(Schema):  # v1.1: SET-02
    session_minutes: int | None = Field(None, ge=30, le=120)
    max_hours_per_day: float | None = Field(None, ge=0.5, le=10)
    break_minutes: int | None = Field(None, ge=0, le=30)
    buffer_days_before_exam: int | None = Field(None, ge=0, le=3)
    preferred_start: time | None = None
    preferred_end: time | None = None
    class_buffer_hours: float | None = Field(None, ge=0.0, le=6.0)
    daily_rest_intervals: list[RestInterval] | None = None
    aquarium_scene: AquariumScene | None = None  # v1.17: SET-07
    chat_backdrop: bool | None = None  # v1.18: SET-07
    rest_weekdays: list[Annotated[int, Field(ge=0, le=6)]] | None = None  # v2.0: R6
    rest_dates: list[date] | None = None  # v2.0: R6
    spare_share: float | None = Field(None, ge=0, le=0.5)  # v2.0: R34
    refused_rules: list["PlanRule"] | None = None  # v2.10: R36, the whole list

    _no_null = field_validator(
        "session_minutes",
        "max_hours_per_day",
        "break_minutes",
        "buffer_days_before_exam",
        "class_buffer_hours",
        "daily_rest_intervals",
        "aquarium_scene",
        "chat_backdrop",
        "refused_rules",
    )(_not_null)  # v1.17: BUG-03; preferred_start/end may be null (clears the window)

    @model_validator(mode="after")
    def window_in_order(self) -> "StudyPreferencesUpdate":
        """v1.17, BUG-16: a study window that ends before it starts was saved and then ignored.
        Only a body with both ends can be checked here; the service checks one end against
        the stored other end."""
        start, end = self.preferred_start, self.preferred_end
        if start is not None and end is not None and end <= start:
            raise ValueError("preferred_end must be after preferred_start")
        return self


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
    unsorted: bool = False  # v2.0: the default Course for Books that fit no Course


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

    _no_null = field_validator("code", "name", "credits", "color", "archived")(
        _not_null
    )  # v1.17: BUG-03


def _clean_optional_label(value: Any) -> Any:
    if isinstance(value, str):
        stripped = value.strip()
        return stripped or None
    return value


class FreeSlotCreate(Schema):  # v1.1: SCH-03
    kind: SlotKind
    weekday: int | None = Field(None, ge=0, le=6)  # 0 = Monday; for weekly slots
    on_date: date | None = None  # for one-off slots
    start: time
    end: time  # must be after start
    course_id: int | None = None  # v1.16: optional course for class slots
    label: str | None = Field(None, max_length=120)  # v1.16: optional note (room / busy reason)

    @field_validator("label", mode="before")
    @classmethod
    def clean_label(cls, value: Any) -> Any:
        return _clean_optional_label(value)

    @model_validator(mode="after")
    def check_slot(self) -> "FreeSlotCreate":
        if (self.weekday is None) == (self.on_date is None):
            raise ValueError("set exactly one of weekday or on_date")
        if self.end <= self.start:
            raise ValueError("end must be after start")
        if self.kind != SlotKind.class_time:
            self.course_id = None
        if self.kind == SlotKind.free:
            self.label = None
        return self


class FreeSlotUpdate(Schema):  # v1.16: edit course/label of a class or busy slot (SCH-03)
    course_id: int | None = None
    label: str | None = Field(None, max_length=120)

    @field_validator("label", mode="before")
    @classmethod
    def clean_label(cls, value: Any) -> Any:
        return _clean_optional_label(value)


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
    description: str = Field("", max_length=2000)  # v2.0: what to learn / do (A06 reads it)
    book_id: int | None = None  # v2.0: a link the student sets by hand (never changed by A06)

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
    description: str | None = Field(None, max_length=2000)  # v2.0
    book_id: int | None = None  # v2.0: link by hand
    asset_ids: list[int] | None = None  # v2.0: link by hand
    unlink: bool | None = None  # v2.0: remove the link (marks it unlinked by the student)
    on_lesson_hour: bool | None = None  # v2.10: R28, False takes an exam off its lesson hour

    @field_validator("deadline")
    @classmethod
    def deadline_has_timezone(cls, value: datetime | None) -> datetime | None:
        """v1.17, BUG-04: a naive deadline crashed PATCH /tasks with 500."""
        if value is not None and value.tzinfo is None:
            raise ValueError("deadline must include a timezone")
        return value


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
    description: str = ""  # v2.0
    book_id: int | None = None  # v2.0: A06 task ↔ Book link
    asset_ids: list[int] = []  # v2.0
    link_status: "TaskLinkStatus | None" = None  # v2.0
    link_confidence: float | None = Field(None, ge=0, le=1)  # v2.0
    on_lesson_hour: bool = True  # v2.10: R28, an exam may be placed on a class of its Course

    @field_validator("asset_ids", mode="before")
    @classmethod
    def asset_ids_default(cls, value: Any) -> Any:
        return value or []


class StudySession(Schema):
    id: int
    plan_id: int
    task_id: int | None = None  # v2.0: None for Book / asset / lesson / review missions
    kind: "SessionKind" = "task"  # v2.0
    book_id: int | None = None  # v2.0
    asset_id: int | None = None  # v2.0
    lesson_id: int | None = None  # v2.0
    rules_broken: list["PlanRule"] = []  # v2.0 (typed in v2.10): R53, to save a deadline
    by_hand: bool = False  # v2.9: placed or dragged by the student: automatic replans keep it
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
    changes: list["PlanChange"] = []  # v2.0: R44 what an automatic replan moved
    rules_broken: list["BrokenRule"] = []  # v2.0 (typed in v2.10): R53, for which work and when
    book_shortfalls: dict[int, float] = {}  # v2.9: book_id -> hours that could not fit (R45)
    confidence: float | None = Field(None, ge=0, le=1)  # v2.9: A05, how sure this plan is (R47)
    changed_at: datetime | None = None  # v2.9: when `changes` happened
    risks: list["DeadlineRisk"] = []  # v2.10: R35, R48 every deadline, soonest first
    load: float = 1  # v2.10: D16, this week's load (see planner.load)


class WorkPart(Schema):  # v2.9: an unfinished asset of a planned Book (A05, seam S5)
    asset_id: int
    minutes: float = Field(ge=0)  # A01 completion minutes still to study
    complexity: float = Field(0, ge=0, le=1)  # R14: complex material, shorter sessions


class WorkItem(Schema):  # v2.9: one thing the planner plans: an open task or a chosen Book (A05)
    key: str  # "task:5" or "book:3", see planner.work.session_key
    kind: "SessionKind" = "task"
    task_id: int | None = None
    book_id: int | None = None
    subject: str = ""  # R25: two items with the same subject do not follow each other
    title: str = ""
    type: TaskType = TaskType.self_study
    priority: Priority = Priority.normal
    optional: bool = False
    deadline: datetime | None = None  # None: after all work that has a deadline (R23)
    minutes: int = Field(0, ge=0)  # work left, sessions already planned not subtracted
    parts: list[WorkPart] = []  # the Book's unfinished assets, in reading order
    confidence: float = Field(1, ge=0, le=1)  # how sure `minutes` is
    since: datetime | None = None  # v2.10: R33, when the work was added
    total: int = Field(0, ge=0)  # v2.10: R33, all its minutes, the finished ones too
    credits: int | None = Field(None, ge=0, le=10)  # its Course's credits; more = more important


class OrderSide(Schema):  # v2.10: R57, what is known of one side of an `OrderPair`
    course_id: int | None = None
    type: TaskType | None = None  # None: a Book
    priority: Priority = Priority.normal
    hours_left: float | None = None  # to the deadline


class OrderPair(Schema):  # v2.10: R57, the student did `chosen` before `over`, planned earlier
    chosen: OrderSide
    over: OrderSide
    part_of_day: Literal["morning", "afternoon", "evening"]
    created_at: datetime


class PrioritySuggestion(Schema):  # v2.10: R57 "You usually do OOP first: make it high priority?"
    course_id: int
    course_code: str
    course_name: str
    task_ids: list[int]  # open tasks of the Course below high priority
    first: int  # how often the Course was done first ...
    chances: int  # ... in its last chances


class PrioritySuggestionAnswer(Schema):  # v2.10: R57
    course_id: int
    accept: bool  # False: do not ask again for 14 days


class LessonHour(Schema):  # v2.10: R28, an exam on a lesson hour; drawn on top of the class
    task_id: int
    course_id: int
    title: str
    type: TaskType  # the icon
    slot_id: int
    label: str | None = None  # the class's note (room)
    on_date: date
    start: time  # study for the exam is planned before this (R29)
    end: time
    exact: bool = True  # False: the deadline has no time, so the day's first class was taken


# ---------------------------------------------------------------------------
# Library and retrieval
# ---------------------------------------------------------------------------


class StoredFile(Schema):
    id: int
    user_id: int | None  # v1.15: always the owner; None only on old shared-library rows (ADR 0015)
    course_id: int | None = None  # v1.1: chunk metadata "course" (R3)
    name: str = Field(min_length=1, max_length=255)
    file_type: str  # one of BOOK_FILE_TYPES (the Library itself takes ALLOWED_FILE_TYPES)
    size_bytes: int = Field(ge=1, le=MAX_FILE_BYTES)
    status: FileStatus = FileStatus.processing
    error: str | None = None  # v1.1: e.g. "No text found" (LIB-02)
    page_count: int | None = None  # v1.1
    flagged: bool = False  # instruction-like text found (LIB-03)
    ocr_confidence: float | None = None  # v1.2: LIB-13 how sure the AI was reading a photo
    source: str | None = None  # origin and license were for the shared library; unused since
    license: str | None = None  # v1.15 (ADR 0015), kept so no column is dropped
    tags: list[str] = []
    last_opened_at: datetime | None = None  # v1.15: last POST /files/{id}/open (LIB-05)
    book_id: int | None = None  # v2.0: the Book this original file belongs to
    needs_review: bool = False  # v1.15: ready and > 7 days since opened/uploaded, computed
    uploaded_at: datetime

    @field_validator("file_type")
    @classmethod
    def allowed_type(cls, value: str) -> str:
        if value not in BOOK_FILE_TYPES:
            raise ValueError(f"file type must be one of {BOOK_FILE_TYPES}")
        return value


class StoredFileUpdate(Schema):  # v1.1: LIB-04, LIB-07
    name: str | None = Field(None, min_length=1, max_length=255)
    tags: list[str] | None = None


class Chunk(Schema):
    id: int
    file_id: int | None = None  # v2.0: None for chunks of an asset
    asset_id: int | None = None  # v2.0: A19 searches assets
    page: int = Field(ge=1)  # 1-based page (slide number for pptx, 1 for txt/md)
    chunk_index: int = Field(ge=0)  # v1.1: order of the chunk inside the file
    text: str
    flagged: bool = False  # v1.1: LIB-03, this chunk holds instruction-like text
    embedding: list[float] | None = None
    kind: ChunkKind = ChunkKind.text  # v1.17: LIB-14, LIB-15
    line_start: int | None = Field(None, ge=1)  # v1.17: LIB-14 code chunks, 1-based
    line_end: int | None = Field(None, ge=1)  # v1.17: LIB-14


class Source(Schema):  # a citation shown as a chip
    file_id: int | None  # v2.7: None when the source is an asset
    file_name: str  # v2.7: the asset's title when the source is an asset
    page: int
    chunk_id: int | None  # v2.7: None when the source is an asset
    score: float
    snippet: str = ""  # v1.1: passage to highlight in the viewer (CHT-03)
    asset_id: int | None = None  # v2.7
    book_id: int | None = None  # v2.7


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
    target_level: int | None = Field(None, ge=1, le=5)  # v2.0: the student's target level
    personalized: bool = True  # v2.7: more on weak assets, old mistakes again (exams from Books)


class Question(Schema):
    id: int
    exam_id: int | None = None  # v2.0: None for question-bank questions (Quiz game)
    asset_id: int | None = None  # v2.0: the source asset = the topic (D17)
    book_id: int | None = None  # v2.0
    difficulty_elo: float | None = None  # v2.0: A08 / A09 learned difficulty
    gen_confidence: float | None = Field(None, ge=0, le=1)  # v2.0: A07 confidence
    position: int = Field(ge=0)  # v1.1: order inside the exam
    type: QuestionType
    text: str = Field(min_length=1)
    options: list[str] = []  # 4 distinct options for multiple choice
    correct_answer: str
    explanation: str
    topic: str = ""  # v1.1: EXM-08 score per topic, PRG-02 topic mastery
    source_chunk_id: int | None  # required for generated questions
    edited: bool = False
    status: QuestionStatus = QuestionStatus.unverified  # v1.5: EXM-16, EXM-17
    report_reason: ReportReason | None = None  # v1.5: why it was reported (EXM-17)
    original_answer: str | None = None  # v1.5: the AI's answer before a fix (EXM-17)
    variants: list[str] = []  # v1.5: reworded texts that passed the checks (EXM-18)
    rubric: list["RubricCriterion"] = []  # v1.6: EXM-24 essay questions only

    @field_validator("variants", "rubric", mode="before")
    @classmethod
    def variants_default(cls, value: Any) -> Any:
        return value or []  # a column added to an existing local database is NULL

    @model_validator(mode="after")
    def check_options(self) -> "Question":
        if self.type == QuestionType.multiple_choice:
            if len(self.options) != 4 or len(set(self.options)) != 4:
                raise ValueError("multiple choice needs 4 distinct options")
            if self.correct_answer not in self.options:
                raise ValueError("correct_answer must be one of the options")
        if self.type == QuestionType.true_false:
            opts = [o.strip() for o in self.options if o and o.strip()]
            is_single = not opts or [o.lower() for o in opts] == ["true", "false"]
            if is_single:
                if self.correct_answer not in ("true", "false"):
                    raise ValueError("true/false answer must be 'true' or 'false'")
            else:
                if not (2 <= len(opts) <= 4) or len(set(opts)) != len(opts):
                    raise ValueError("multi-statement true/false needs 2 to 4 distinct statements")
                parts = self.correct_answer.split("|")
                if len(parts) != len(opts) or any(p not in ("true", "false") for p in parts):
                    raise ValueError("multi-statement true/false answer must match statements")
        return self


class GeneratedQuestion(Schema):  # v1.1: what the LLM must return per question (EXM-03)
    type: QuestionType
    text: str
    options: list[str] = []
    correct_answer: str
    explanation: str
    topic: str
    source_chunk_id: int
    rubric: list["RubricCriterion"] = []  # v1.6: EXM-24 essay questions only


class ExamAiDraft(Schema):  # v2.25: AI-authored Exam question (MC / TF / Short / Essay)
    type: Literal["multiple_choice", "true_false", "short_answer", "essay"]
    text: str = Field(min_length=8, max_length=1200)
    options: list[str] = []
    correct_answer: str = Field(min_length=1, max_length=2500)
    explanation: str = Field("", max_length=1400)
    topic: str = Field("", max_length=120)
    asset_id: int | None = None
    rubric: list["RubricCriterion"] = []


class ExamAiBatch(Schema):  # v2.25: AI batch of Exam questions (internal)
    questions: list[ExamAiDraft] = Field(min_length=1, max_length=25)


class ExamCreate(Schema):  # v1.1: EXM-01, EXM-02, EXM-15
    title: str = Field(min_length=1, max_length=120)
    course_id: int | None = None
    source_file_ids: list[int] = []  # Library files, or (v2.7) the three Book sources below
    source_book_ids: list[int] = Field(default_factory=list, max_length=50)  # v2.7
    source_asset_ids: list[int] = Field(default_factory=list, max_length=200)  # v2.7
    source_lecture_id: int | None = None
    source_unit_ids: list[int] = Field(default_factory=list, max_length=100)
    source_lesson_ids: list[int] = Field(default_factory=list, max_length=300)
    whole_course: bool = False  # v2.7: every Book of `course_id`
    topic: str | None = Field(None, max_length=120)
    settings: ExamSettings = ExamSettings()

    @model_validator(mode="after")
    def has_sources(self) -> "ExamCreate":
        books = bool(
            self.source_book_ids
            or self.source_asset_ids
            or self.whole_course
            or self.source_lecture_id
        )
        if not books and not self.source_file_ids:
            raise ValueError("choose at least one file, Book, asset or a whole Course")
        if books and self.source_file_ids:
            raise ValueError("an exam is made from files or from Books, not both")
        if self.whole_course and self.course_id is None:
            raise ValueError("whole_course needs course_id")
        if QuestionType.fill_blank in self.settings.types:
            raise ValueError("fill_blank is no longer supported in exams")
        return self


class QuestionDraft(Schema):  # v2.7: a question the rules made, before it is saved (A07)
    type: QuestionType
    text: str = Field(min_length=1)
    options: list[str] = []
    correct_answer: str
    explanation: str = ""
    topic: str = ""
    rubric: list["RubricCriterion"] = []
    asset_id: int
    book_id: int
    confidence: float = Field(ge=0, le=1)
    difficulty: float = Field(ge=0, le=1)  # first estimate (A09)
    reused: bool = False  # written by the student, or its answer is computed: never reworded


class FeltLevel(Schema):  # v2.7: PUT /exams/{id}/felt-level (A09, A10)
    felt_level: int = Field(ge=1, le=5)


class WrongAnswersAsset(Schema):  # v2.7: POST /attempts/{id}/mistakes
    format: Literal["quiz", "flashcard"] = "quiz"
    book_id: int | None = None  # None → the Book most of the mistakes come from


class Exam(Schema):
    id: int
    user_id: int
    course_id: int | None = None  # v1.1: exam cards show the course
    title: str
    status: ExamStatus = ExamStatus.draft  # v1.1
    source_file_ids: list[int]
    settings: ExamSettings
    created_at: datetime
    question_count: int = 0  # v1.5: questions that can be asked (rejected ones left out)
    verified_count: int = 0  # v1.5: of those, how many the real exam may use (EXM-18)
    source_book_ids: list[int] = []  # v2.0: exam from Books
    source_asset_ids: list[int] = []  # v2.0: exam from selected assets
    level: int | None = Field(None, ge=1, le=5)  # v2.0: A09 exam level
    star_value: float | None = Field(None, ge=0)  # v2.0: A09
    felt_level: int | None = Field(None, ge=1, le=5)  # v2.0: rated after finishing

    @field_validator("source_book_ids", "source_asset_ids", mode="before")
    @classmethod
    def sources_default(cls, value: Any) -> Any:
        return value or []


class ExamUpdate(Schema):
    title: str = Field(min_length=1, max_length=200)


class Certainty(str, Enum):  # v2.0: A21 Sure / Not sure / Don't know
    sure = "sure"
    not_sure = "not_sure"
    dont_know = "dont_know"


class Answer(Schema):
    question_id: int
    answer: str = ""
    flagged: bool = False  # v1.1: EXM-06 flag button
    correct: bool | None = None
    credit: float = 0  # 0, 0.5 or 1; v1.6: essays also 0.25 and 0.75
    grade_confidence: float | None = Field(None, ge=0, le=1)  # LLM-graded short answers
    grade_reason: str | None = None  # v1.1: EXM-09 one-line reason
    sure: bool | None = None  # v1.5: EXM-19 True = sure, False = guessing, None = not marked
    reported: bool = False  # v1.5: EXM-17 the question was reported; left out of the score
    graded_by: GradedBy | None = None  # v1.6: EXM-09 rules, the AI, or the no-AI fallback
    rubric_scores: list["RubricScore"] = []  # v1.6: EXM-24 essay: one score per criterion
    hidden_options: list[str] = []  # v1.6: PRG-07 50/50 hint; v2.19 never set (shop removed)
    certainty: Certainty | None = None  # v2.6: A21 Sure / Not sure / Don't know (`sure` follows)
    time_ms: int | None = Field(None, ge=0)  # v2.6: A21 how long the student took

    @field_validator("credit")
    @classmethod
    def credit_steps(cls, value: float) -> float:
        if value not in CREDIT_STEPS:
            raise ValueError("credit must be 0, 0.25, 0.5, 0.75 or 1")
        return value


class AnswerSubmit(Schema):  # v1.1: EXM-06, EXM-07 autosave
    question_id: int
    answer: str = Field("", max_length=8000)  # v1.6: was 2000; essays are longer (EXM-24)
    flagged: bool = False
    sure: bool | None = None  # v1.5: EXM-19
    certainty: Certainty | None = None  # v2.6: A21; wins over `sure` when both are sent
    time_ms: int | None = Field(None, ge=0)  # v2.6: A21


class AttemptPublic(Schema):  # v1.5: what the API returns; never holds the answers (EXM-16)
    id: int
    exam_id: int
    user_id: int
    mode: AttemptMode = AttemptMode.practice  # v1.5
    started_at: datetime
    submitted_at: datetime | None = None
    answers: list[Answer] = []
    score: float | None = Field(None, ge=0, le=100)  # percent of the questions that count


class Attempt(AttemptPublic):
    # v1.5: copy of the questions as they were asked in this attempt (order, wording, answers).
    # Later edits never change an old result, and the real exam asks reworded text (EXM-18).
    questions: list[Question] = []

    @field_validator("questions", mode="before")
    @classmethod
    def questions_default(cls, value: Any) -> Any:
        return value or []  # attempts made before v1.5 have no copy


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
    guided: bool = False  # v1.9: CHT-14 guided tutor mode: one step at a time, recent history
    choice: "ChoiceAnswer | None" = None  # v1.17: a pressed chip with its value (CHT-17, CHT-18)


class ChatSend(Schema):  # v1.1: browser body for POST /chat; server builds Request
    conversation_id: int | None = None  # None = start a new conversation
    text: str = Field(min_length=1, max_length=4000)
    attached_file_ids: list[int] = []
    page_context: str | None = Field(None, max_length=60)
    guided: bool = False  # v1.9: CHT-14 guided tutor mode: one step at a time, recent history
    choice: "ChoiceAnswer | None" = None  # v1.17: a pressed chip with its value (CHT-17, CHT-18)
    side_of: int | None = None  # v1.22: start the new conversation as a side chat of this one


class RouteDecision(Schema):  # v1.1: output of the router step (R5)
    route: Route
    confidence: float = Field(ge=0, le=1)
    decided_by: str  # "rules" or "llm"
    entities: dict[str, Any] = {}  # e.g. {"course": "OOP", "date": "2026-10-31"}
    reason: str = ""


class WebSource(Schema):  # v1.10: one web search result cited by a web answer (IDEA-001 Phase 5)
    title: str
    url: str
    snippet: str = ""


class Response(Schema):  # what the orchestrator sends back
    route: Route
    text: str
    sources: list[Source] = []
    action: ActionCard | None = None  # confirm card: plan preview, exam settings, task
    quick_replies: list[str] = []  # v1.1: CHT-04 clarify chips
    checks_passed: list[str] = []  # e.g. ["grounded", "constraints_ok"]
    conversation_id: int | None = None  # v1.1
    message_id: int | None = None  # v1.1: needed for feedback (CHT-09)
    web_sources: list[WebSource] = []  # v1.10: links behind a web answer (IDEA-001 Phase 5)
    parts: list["MessagePart"] = []  # v1.17: typed blocks around `text` (CHT-17)


class ChatStreamKind(str, Enum):  # v1.14: one event of POST /chat/stream (CHT-01, ADR 0014)
    status = "status"  # what the assistant is doing now (`step`)
    delta = "delta"  # the next piece of the answer text
    replace = "replace"  # the answer was rewritten after the checks: `text` is the whole answer
    done = "done"  # the final answer, the same Response POST /chat returns
    error = "error"  # the request failed: `code` + `text` (the human message)


class ChatStreamStep(str, Enum):  # v1.14: shown as "Searching your files…" and so on
    understanding = "understanding"
    searching_files = "searching_files"
    searching_web = "searching_web"
    writing = "writing"
    planning_lesson = "planning_lesson"  # v1.17: CHT-17 building a lesson/solve/cram plan
    running_tool = "running_tool"  # v1.17: a read tool runs; ChatStreamEvent.tool names it
    checking_answer = "checking_answer"  # v1.17: judging a quiz answer or a solution step
    rewriting = "rewriting"  # v1.17: a failed check triggered the one rewrite


class ChatStreamEvent(Schema):  # v1.14: one Server-Sent Event of POST /chat/stream
    kind: ChatStreamKind
    step: ChatStreamStep | None = None  # status
    text: str = ""  # delta: new text; replace: the whole answer; error: the message
    code: str | None = None  # error: the same codes as POST /chat (RATE_LIMITED …)
    response: Response | None = None  # done
    tool: str | None = Field(None, max_length=40)  # v1.17: status running_tool


class Message(Schema):
    id: int
    conversation_id: int
    role: MessageRole
    text: str
    route: Route | None = None
    sources: list[Source] = []
    action: ActionCard | None = None  # v1.1: re-render cards when reopening a chat
    web_sources: list[WebSource] = []  # v1.10: re-render web links when reopening a chat
    parts: list["MessagePart"] = []  # v1.17: re-render parts when reopening a chat (CHT-17)
    created_at: datetime

    @field_validator("web_sources", "parts", mode="before")
    @classmethod
    def _null_is_empty(cls, value: list | None) -> list:
        """Messages saved before v1.10 (web_sources) or v1.17 (parts) have NULL there."""
        return value or []


class Conversation(Schema):
    id: int
    user_id: int
    title: str = Field(min_length=1, max_length=120)
    pinned: bool = False
    created_at: datetime
    parent_id: int | None = None  # v1.22: a side chat's main conversation (CHT-19)


class ConversationUpdate(Schema):  # v1.1: CHT-08
    title: str | None = Field(None, min_length=1, max_length=120)
    pinned: bool | None = None

    _no_null = field_validator("title", "pinned")(_not_null)  # v1.17: BUG-03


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
    opened_at: datetime | None = None  # v2.0: A23 learns which hours get opened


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
    provider: str | None = None  # v1.12: the service that answered ("groq", "gemini", "user")
    tokens_in: int = 0  # v1.12: prompt tokens the providers reported for this request
    tokens_out: int = 0  # v1.12: answer tokens


class AiProviderUsage(Schema):  # v1.12: one service's share of the student's AI requests
    provider: str
    requests: int
    tokens_in: int
    tokens_out: int
    tokens_per_minute: int | None = None  # known free-tier limit, None when not published


class AiFeature(str, Enum):  # v1.13: which part of the app made an AI call (SET-05)
    chat = "chat"
    exam = "exam"  # generate, grade, recheck, explain, read handwriting
    library = "library"  # file summaries, image reading, embeddings
    planner = "planner"  # parsing tasks from free text


class AiUsageLog(Schema):  # v1.13: AI use outside chat; chat stays in RequestLog (SET-05)
    id: int
    user_id: int
    feature: AiFeature
    provider: str | None = None  # same labels as RequestLog.provider ("groq", "own:groq")
    llm_calls: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    created_at: datetime


class AiFeatureUsage(Schema):  # v1.13: one feature's share of the student's AI use
    feature: AiFeature
    requests: int
    tokens_in: int
    tokens_out: int


class AiUsage(Schema):  # v1.12: GET /settings/ai-usage, the Settings "AI usage" section
    today: list[AiProviderUsage] = []  # local day in APP_TIMEZONE, most tokens first
    last_7_days: list[AiProviderUsage] = []
    today_by_feature: list[AiFeatureUsage] = []  # v1.13: chat, exam, library, planner
    last_7_days_by_feature: list[AiFeatureUsage] = []  # v1.13


class SafetyEvent(Schema):  # red-team log (CHT-05, LIB-03)
    id: int
    user_id: int | None
    kind: SafetyKind
    detail: str = Field(max_length=500)  # short description, never a full file
    ref: str | None = None  # e.g. "file:12", "message:40"
    created_at: datetime


class InjectionVerdict(Schema):  # v1.20: LLM output of the AI file scan (LIB-03), never stored
    verdict: Literal["attack", "benign"]  # attack = the passage tries to instruct an AI reader
    reason: str = Field("", max_length=300)  # one short sentence; not shown as an answer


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
    rest_day: bool = False  # v2.9: R6, the page shows "Rest day" and the "Study today" button
    lesson_hours: list[LessonHour] = []  # v2.10: R28, exams on today's classes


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


class FormulaItem(Schema):
    name: str
    latex: str
    description: str = ""
    page: int


class TermItem(Schema):
    term: str
    definition: str
    page: int


class FileCheatSheet(Schema):
    file_id: int
    formulas: list[FormulaItem] = []
    terms: list[TermItem] = []


class FileCheatSheetUpdate(Schema):
    formulas: list[FormulaItem] | None = None
    terms: list[TermItem] | None = None


class FileAnalysis(Schema):
    """Combined AI output on upload: auto-tags + cheat sheet (formulas & terms)."""

    tags: list[str] = []
    formulas: list[FormulaItem] = []
    terms: list[TermItem] = []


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
    rubric: list["RubricCriterion"] = []


class QuestionUpdate(Schema):  # EXM-04
    text: str | None = Field(None, min_length=1)
    options: list[str] | None = None
    correct_answer: str | None = None
    explanation: str | None = None
    topic: str | None = None
    rubric: list["RubricCriterion"] | None = None  # v1.6: EXM-24


class TopicScore(Schema):  # EXM-08, PRG-02
    topic: str
    correct: float  # sum of credit
    total: int


class CertaintyMatrix(Schema):  # v1.5: EXM-19 how the "sure / guessing" marks turned out
    sure_right: int = 0
    sure_wrong: int = 0  # misconceptions: sure of an answer that is wrong
    guess_right: int = 0  # lucky: worth another look
    guess_wrong: int = 0
    unmarked: int = 0


class AttemptResult(Schema):  # GET /attempts/{id}/result (EXM-08, EXM-10)
    attempt: AttemptPublic  # v1.5 (was Attempt, which now also holds the question copy)
    questions: list[Question]  # full questions incl. answers, only after submit
    topic_scores: list[TopicScore]
    time_taken_s: int
    previous_scores: list[float] = []  # earlier attempts of the same exam and mode, oldest first
    certainty: CertaintyMatrix = CertaintyMatrix()  # v1.5: EXM-19
    lives_left: int | None = None  # v1.5: EXM-23, three-lives attempts only


# ---------------------------------------------------------------------------
# v1.2 (2026-10-26): exam generation/grading I/O and progress views
# ---------------------------------------------------------------------------


class GeneratedQuestionBatch(Schema):  # v1.2: one LLM call returns several questions (EXM-03)
    questions: list[GeneratedQuestion]


class QuestionCreate(Schema):  # v1.2: EXM-05 write own question (same checks, no source rule)
    type: QuestionType
    text: str = Field(min_length=1, max_length=2000)
    options: list[str] = []
    correct_answer: str = Field(min_length=1, max_length=4000)  # v1.6: was 500; essay model
    explanation: str = Field("", max_length=2000)
    topic: str = Field("", max_length=120)
    rubric: list["RubricCriterion"] = []  # v1.6: EXM-24 essay questions only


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


class ChatTaskIntent(Schema):  # v1.8: rule/LLM output for chat actions on tasks/sessions (CHT-02)
    op: ChatActionOp | None = None  # None: not an action on existing tasks or sessions
    target: str = Field("", max_length=120)  # words naming the task or session, e.g. "lab 3"
    deadline: datetime | None = None  # task_deadline: the new deadline
    on_date: date | None = None  # session_move: the day to move to
    priority: Priority | None = None  # task_priority: the new priority
    # v1.22 (ADR 0019): the AI picks the item from the student's own list by id; code checks it
    task_id: int | None = None
    session_id: int | None = None
    start: time | None = None  # session_move: the new start time (None: code finds free time)
    question: str | None = Field(None, max_length=300)  # what to ask when the message is unclear

    @field_validator("deadline")
    @classmethod
    def deadline_has_timezone(cls, value: datetime | None) -> datetime | None:
        """v1.17, BUG-04: a naive date from the AI crashed the chat (compared with aware UTC).
        Rejected here, so generate_json retries and then falls back to the rules."""
        if value is not None and value.tzinfo is None:
            raise ValueError("deadline must include a timezone")
        return value


class ScheduleDraft(Schema):  # v1.22: one unsaved schedule change from chat (CHT-02, ADR 0019)
    op: ChatActionOp  # task_done | task_deadline | task_priority | session_move | session_skip
    task_id: int  # the task changed, or the moved/skipped session's task
    session_id: int | None = None  # set for session ops
    title: str = Field(max_length=120)  # the task's title, for the chat line and the draft bar
    task_patch: TaskUpdate | None = None  # Save → PATCH /tasks/{task_id}
    session_patch: SessionUpdate | None = None  # Save → PATCH /sessions/{id}; skip → DELETE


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


# ---------------------------------------------------------------------------
# v1.5 (2026-11-14): practice mode, verified questions, real exam, readiness (IDEA-002)
# ---------------------------------------------------------------------------


class AttemptCreate(Schema):  # v1.5: body of POST /exams/{id}/attempts (EXM-16, EXM-18, EXM-23)
    mode: AttemptMode = AttemptMode.practice


class QuestionReview(Schema):  # v1.5: the owner's review list (EXM-04, EXM-16)
    id: int
    exam_id: int
    position: int
    type: QuestionType
    text: str
    options: list[str] = []
    topic: str = ""
    source_chunk_id: int | None
    edited: bool = False
    status: QuestionStatus
    report_reason: ReportReason | None = None
    correct_answer: str | None  # None while the question is unverified: not seen in practice yet
    explanation: str | None  # hidden together with the answer
    original_answer: str | None = None
    rubric: list["RubricCriterion"] = []  # v1.6: EXM-24 the criteria are not secret


class AnswerFeedback(Schema):  # v1.5: POST /attempts/{id}/check (EXM-16, EXM-23)
    attempt: AttemptPublic  # with this answer graded and locked
    question: Question  # the full question, shown now that the answer is locked
    lives_left: int | None = None  # three-lives attempts only


class QuestionReport(Schema):  # v1.5: body of POST /questions/{id}/report (EXM-17)
    reason: ReportReason = ReportReason.wrong_answer
    attempt_id: int | None = None  # the attempt whose score stops counting this question


class AnswerCheck(Schema):  # v1.5: LLM output when re-checking a reported question (EXM-17)
    answerable: bool = True  # False when the passage does not hold the answer
    correct_answer: str = Field(max_length=500)
    explanation: str = Field(max_length=1000)
    confidence: float = Field(ge=0, le=1)


class AnswerProposal(AnswerCheck):  # v1.5: POST /questions/{id}/recheck; saves nothing (EXM-17)
    agrees: bool  # the AI's answer is the stored one
    supported: bool  # checked by code: the answer's words are in the source passage


class QuestionResolve(Schema):  # v1.5: body of POST /questions/{id}/resolve (EXM-17)
    action: ResolveAction
    correct_answer: str | None = Field(None, min_length=1, max_length=4000)  # "fix"; v1.6: was 500
    explanation: str | None = Field(None, max_length=2000)
    force: bool = False  # save an answer that code could not find in the source passage

    @model_validator(mode="after")
    def fix_needs_answer(self) -> "QuestionResolve":
        if self.action == ResolveAction.fix and not (self.correct_answer or "").strip():
            raise ValueError("a fix needs the new correct_answer")
        return self


class Reworded(Schema):  # v1.5: one reworded question text from the LLM (EXM-18)
    id: int
    text: str


class RewordedBatch(Schema):  # v1.5: one LLM call rewords several questions (EXM-18)
    questions: list[Reworded]


class WeakExamCreate(Schema):  # v1.5: body of POST /exams/weak-topics (EXM-20)
    title: str = Field("Weak topics", min_length=1, max_length=120)
    course_id: int | None = None  # None = every course
    num_questions: int = Field(10, ge=5, le=50)


class CourseReadiness(Schema):  # v1.5: GET /progress/readiness (PRG-05)
    course_id: int | None  # None = exams that have no course
    code: str
    name: str
    color: str
    percent: int | None  # None while the course has no graded answer
    topics: int  # topics found in the course's questions
    answered_topics: int  # of those, how many have at least one answer
    weakest: list[TopicMastery] = []  # up to 3 answered topics, lowest first


class WhyRequest(Schema):  # v1.5: body of POST /questions/{id}/why (EXM-22)
    answer: str = Field("", max_length=2000)  # the student's answer; empty = explain the key only


class WhyText(Schema):  # v1.5: LLM output when explaining an answer (EXM-22)
    text: str = Field(max_length=1500)


class WhyExplanation(Schema):  # v1.5: POST /questions/{id}/why (EXM-22)
    text: str  # why the correct answer is right and, when given, why the student's is not
    sentence: str  # the sentence of the source passage the explanation rests on; "" when gone
    from_ai: bool  # False: the stored explanation, shown when the AI is not available


# ---------------------------------------------------------------------------
# v1.6 (2026-11-15): essays, rule-first grading, coins, shop and the penguin mascot (IDEA-003)
# ---------------------------------------------------------------------------


class RubricCriterion(Schema):  # v1.6: one line of an essay's marking scheme (EXM-24)
    name: str = Field(min_length=1, max_length=80)  # e.g. "Correct result", "Clear steps"
    weight: int = Field(ge=1, le=100)  # share of the question's credit, in percent


class RubricScore(Schema):  # v1.6: how one criterion went for one essay answer (EXM-24)
    name: str = Field(max_length=80)
    score: float = Field(ge=0, le=1)
    comment: str = Field("", max_length=300)
    # v1.17: the student's own words that earned the score; code checks they are in the answer
    evidence: str = Field("", max_length=300)


class EssayGrade(Schema):  # v1.6: LLM output when grading an essay by its rubric (EXM-24)
    scores: list[RubricScore]
    reason: str = Field(max_length=400)  # overall feedback, in the student's language
    confidence: float = Field(ge=0, le=1)


# v1.6: the models above name later classes ("RubricCriterion", "AttemptReward")
for _model in (
    Question,
    GeneratedQuestion,
    Answer,
    AttemptPublic,
    Attempt,
    QuestionUpdate,
    QuestionCreate,
    QuestionReview,
    AttemptResult,
    AnswerFeedback,
):
    _model.model_rebuild()


# ---------------------------------------------------------------------------
# v1.17 (2026-11-28): teaching protocols (ACC-12, CHT-17, CHT-18, LIB-14, LIB-15)
# Design: docs/agents/agent1/ (Agent 1's protocol drafts, approved by the lead 2026-11-27).
# The JSON outputs below are what the protocol cards return through generate_json; nothing
# here is used by code yet (the orchestrator PR comes after Agent 3's fixes).
# ---------------------------------------------------------------------------


class LevelGuess(Schema):  # v1.17: LLM output of protocols/infer_level.md (ACC-12)
    level: LearnerLevel
    confidence: float = Field(ge=0, le=1)
    evidence: str = Field("", max_length=200)  # logs and evaluation only, never shown


class LessonMove(str, Enum):  # v1.21: what a free-form message in a lesson asks (CHT-17)
    answer = "answer"  # an answer to the pending check question
    deeper = "deeper"  # explain more / in detail
    simpler = "simpler"  # explain more simply
    example = "example"  # give an (another) example
    next = "next"  # go on: the next step, or the next part when it says "part"
    back = "back"  # the previous step
    goto = "goto"  # a named step ("go to bàn tay vô hình")
    quiz = "quiz"  # quiz me on this part now
    side = "side"  # a question about something else (answered, then back to the lesson)


class LessonMoveGuess(Schema):  # v1.21: LLM output of protocols/lesson_move.md (rules missed)
    move: LessonMove
    confidence: float = Field(0.5, ge=0, le=1)


class UrgencyLevel(str, Enum):  # v1.17: computed by code from the planner, never by the AI
    none = "none"  # no deadline linked, or not important
    far = "far"  # important, deadline within the planner horizon but not near
    near = "near"  # tomorrow, an impossible deadline within 3 days, or the next hours


class UrgencyWindow(str, Enum):  # v1.17: only for UrgencyLevel.near
    day = "day"
    hours = "hours"


class UrgencySource(str, Enum):  # v1.17
    none = "none"
    task = "task"  # one of the student's tasks
    stated = "stated"  # a deadline the student wrote in the message ("mai thi")


class Urgency(Schema):  # v1.17: one data line in every teaching prompt
    level: UrgencyLevel = UrgencyLevel.none
    window: UrgencyWindow | None = None
    source: UrgencySource = UrgencySource.none
    task_id: int | None = None
    deadline: datetime | None = None
    hours_to_deadline: float | None = None
    hours_left: float | None = Field(None, ge=0)  # work left
    free_hours: float | None = Field(None, ge=0)  # free study time before the deadline
    risk: RiskLevel | None = None
    minutes_available: int | None = Field(None, ge=0)
    effort_from_ai: bool = False  # hours_left came from an AI estimate (EffortEstimate/plan)


class EffortEstimate(Schema):  # v1.17: LLM output, an input to urgency; code decides
    minutes: int = Field(ge=5, le=6000)
    confidence: float = Field(ge=0, le=1)


class ProtocolCard(str, Enum):  # v1.17: the teaching protocols chosen by code
    general_question = "general_question"
    file_lesson = "file_lesson"
    cram_review = "cram_review"
    guided_solve = "guided_solve"
    support_stressed = "support_stressed"
    schedule_interview = "schedule_interview"
    offer_revisit = "offer_revisit"
    infer_level = "infer_level"
    exam_grade_essay = "exam_grade_essay"
    exam_supervise = "exam_supervise"


class ProtocolChoice(Schema):  # v1.17: what code selected, for logs and CHT-11
    card: ProtocolCard
    level: LearnerLevel
    urgency: Urgency = Field(default_factory=Urgency)
    reason: str = Field("", max_length=200)


# --- Lesson plan (CHT-17): units -> sub-units, shown to the student as a tree -------------------


class UnitTerm(Schema):  # v1.17: a term of a sub-unit, checked against its source passage
    term: str = Field(min_length=1, max_length=120)
    definition: str = Field(min_length=1, max_length=400)
    example: str = Field("", max_length=500)
    page: int = Field(ge=1)
    chunk_id: int


class CheckQuestion(Schema):  # v1.17: server-only (the answer never goes to the browser)
    question: str = Field(min_length=1, max_length=400)
    expected_answer: str = Field(min_length=1, max_length=600)


class SubUnit(Schema):  # v1.17: one teaching step
    title: str = Field(min_length=1, max_length=80)
    goal: str = Field("", max_length=300)
    terms: list[UnitTerm] = Field(default_factory=list, max_length=4)
    reminder: str = Field("", max_length=300)  # earlier knowledge this step builds on
    example_seed: str = Field("", max_length=300)  # server-only
    variations: list[str] = Field(default_factory=list, max_length=2)
    check_questions: list[CheckQuestion] = Field(min_length=1, max_length=2)  # server-only
    misconceptions: list[str] = Field(default_factory=list, max_length=2)  # server-only
    chunk_ids: list[int] = Field(default_factory=list, max_length=4)
    est_minutes: int = Field(10, ge=5, le=60)  # AI estimate; code sums it


class Unit(Schema):  # v1.17: a section of the material with one goal
    title: str = Field(min_length=1, max_length=80)
    goal: str = Field("", max_length=300)
    sub_units: list[SubUnit] = Field(min_length=1, max_length=6)


class UnitPlan(Schema):  # v1.17: LLM output of protocols/lesson_plan.md (hard tier)
    topic: str = Field(min_length=1, max_length=120)
    prior_knowledge: list[str] = Field(default_factory=list, max_length=3)
    units: list[Unit] = Field(min_length=1, max_length=8)


class QuizItem(Schema):  # v1.17: one quick question of a unit quiz (no essays)
    type: QuestionType
    text: str = Field(min_length=1, max_length=600)
    options: list[str] = Field(default_factory=list, max_length=4)
    answer: str = Field(min_length=1, max_length=300)  # server-only until submitted
    explanation: str = Field("", max_length=400)
    chunk_id: int
    term: str = Field("", max_length=120)

    @field_validator("type")
    @classmethod
    def no_essay(cls, value: QuestionType) -> QuestionType:
        if value == QuestionType.essay:
            raise ValueError("a unit quiz has no essay questions")
        return value


class UnitQuiz(Schema):  # v1.17: LLM output of protocols/unit_quiz.md
    items: list[QuizItem] = Field(min_length=1, max_length=5)


class CramPoint(Schema):  # v1.17
    title: str = Field(min_length=1, max_length=80)
    why: str = Field("", max_length=200)
    key_ideas: list[str] = Field(default_factory=list, max_length=3)
    quick_check: str = Field(min_length=1, max_length=400)
    expected: str = Field(min_length=1, max_length=600)  # server-only
    chunk_ids: list[int] = Field(default_factory=list, max_length=3)


class CramPlan(Schema):  # v1.17: LLM output of protocols/cram_plan.md (near deadline)
    points: list[CramPoint] = Field(min_length=1, max_length=7)
    skip: list[str] = Field(default_factory=list, max_length=20)  # topics left out, shown


# --- Guided solving (CHT-18: answer now or learn?) ------------------------------------------------


class Integrity(str, Enum):  # v1.17: from code signals and, when unclear, the student's answer
    graded = "graded"  # never solved in full
    practice = "practice"
    unknown = "unknown"  # ask the student (CHT-18)


class LearnIntent(str, Enum):  # v1.17: CHT-18 the student's answer to "answer now or learn?"
    answer_now = "answer_now"
    learn = "learn"


class SubGoal(Schema):  # v1.17
    title: str = Field(min_length=1, max_length=80)
    concepts: list[str] = Field(default_factory=list, max_length=8)
    refs: list[int] = Field(default_factory=list, max_length=6)  # chunk ids
    hints: list[str] = Field(min_length=3, max_length=3)  # server-only, gentle -> specific
    check: str = Field(min_length=1, max_length=300)
    common_mistakes: list[str] = Field(default_factory=list, max_length=2)
    est_minutes: int = Field(15, ge=5, le=60)


class SolvePlan(Schema):  # v1.17: LLM output of protocols/solve_plan.md (hard tier)
    goal: str = Field(min_length=1, max_length=300)
    subgoals: list[SubGoal] = Field(min_length=2, max_length=8)
    reference_solution: str = Field(min_length=1, max_length=8000)  # server-only
    integrity: Integrity = Integrity.unknown


class SolveVerdict(str, Enum):  # v1.17
    correct = "correct"
    partly = "partly"
    wrong = "wrong"
    unclear = "unclear"


class SolveCheck(Schema):  # v1.17: LLM output of protocols/solve_check.md (hard tier)
    verdict: SolveVerdict
    what_is_right: str = Field("", max_length=500)
    gap: str = Field("", max_length=400)
    next_hint_level: int = Field(0, ge=0, le=3)
    confidence: float = Field(ge=0, le=1)


# --- Exam supervision ------------------------------------------------------------------------


class AuditVerdict(str, Enum):  # v1.17
    ok = "ok"
    fix = "fix"  # only the key is wrong and the passage gives the right one
    drop = "drop"


class AuditProblem(str, Enum):  # v1.17: closed list, read by code
    not_in_source = "not_in_source"
    key_wrong = "key_wrong"
    two_answers = "two_answers"
    no_answer = "no_answer"
    ambiguous = "ambiguous"
    leak = "leak"
    trivial = "trivial"
    negation_trap = "negation_trap"
    level_mismatch = "level_mismatch"
    language = "language"


class QuestionAudit(Schema):  # v1.17
    id: int
    verdict: AuditVerdict
    problems: list[AuditProblem] = []
    suggested_answer: str = Field("", max_length=500)
    note: str = Field("", max_length=300)
    confidence: float = Field(ge=0, le=1)


class AuditBatch(Schema):  # v1.17: LLM output of protocols/exam_supervise.md
    items: list[QuestionAudit] = Field(min_length=1, max_length=10)


# --- Scheduling questions and revisit offers ------------------------------------------------------


class ScheduleQuestion(Schema):  # v1.17: LLM output of protocols/schedule_interview.md
    question: str = Field(min_length=1, max_length=300)
    quick_replies: list[str] = Field(default_factory=list, max_length=4)


class RevisitOffer(Schema):  # v1.17: LLM output of protocols/offer_revisit.md
    text: str = Field(min_length=1, max_length=300)


# --- Lesson state (CHT-17), stored per conversation -------------------------------------------


class LessonKind(str, Enum):  # v1.17
    lesson = "lesson"
    cram = "cram"
    solve = "solve"


class LessonStatus(str, Enum):  # v1.17
    active = "active"
    done = "done"
    left = "left"  # the student stopped before the end


class LessonFocus(str, Enum):  # v1.17: the diagnostic chip at the start of a lesson
    novice = "novice"
    review = "review"
    overview = "overview"


class UnitStatus(str, Enum):  # v1.17
    pending = "pending"
    teaching = "teaching"
    done = "done"
    weak = "weak"
    retaught = "retaught"


class UnitProgress(Schema):  # v1.17: sub_unit_index 0 = the unit itself (its quiz)
    unit_index: int = Field(ge=1)
    sub_unit_index: int = Field(0, ge=0)
    status: UnitStatus = UnitStatus.pending
    quiz_score: float | None = Field(None, ge=0, le=1)


class LessonState(Schema):  # v1.17: the plan and progress of one lesson, cram or solve session
    id: int
    user_id: int
    conversation_id: int
    kind: LessonKind
    status: LessonStatus = LessonStatus.active
    topic: str = Field("", max_length=120)
    file_ids: list[int] = []
    level: LearnerLevel | None = None
    focus: LessonFocus | None = None
    unit_plan: UnitPlan | None = None  # kind lesson
    cram_plan: CramPlan | None = None  # kind cram
    solve_plan: SolvePlan | None = None  # kind solve
    current_unit: int = Field(1, ge=1)
    current_sub_unit: int = Field(1, ge=1)
    progress: list[UnitProgress] = []
    attempts: dict[str, int] = {}  # tries per sub-goal ("2" -> 1)
    integrity: Integrity = Integrity.unknown
    learn_intent: LearnIntent | None = None
    revisit_declined_at: datetime | None = None
    # v1.19: CHT-17 the unit quiz waiting for answers; server-only (answers never sent)
    pending_quiz: UnitQuiz | None = None
    pending_quiz_id: str | None = Field(None, max_length=60)
    started_at: datetime
    updated_at: datetime

    @model_validator(mode="after")
    def plan_matches_kind(self) -> "LessonState":
        allowed = {
            LessonKind.lesson: "unit_plan",
            LessonKind.cram: "cram_plan",
            LessonKind.solve: "solve_plan",
        }[self.kind]
        for name in ("unit_plan", "cram_plan", "solve_plan"):
            if name != allowed and getattr(self, name) is not None:
                raise ValueError(f"a {self.kind.value} keeps its plan in {allowed}")
        return self


class TermStatus(str, Enum):  # v1.17
    new = "new"  # bold in the text
    recall = "recall"  # italic in the text


class TermView(Schema):  # v1.17: a term as the student sees it (no server-only fields)
    term_id: str = Field(min_length=1, max_length=40)
    term: str = Field(min_length=1, max_length=120)
    definition: str = Field(min_length=1, max_length=400)
    example: str = Field("", max_length=500)
    page: int | None = Field(None, ge=1)
    file_name: str = ""
    chunk_id: int | None = None
    status: TermStatus = TermStatus.new
    unit_index: int | None = Field(None, ge=1)
    sub_unit_index: int | None = Field(None, ge=1)


class TextPart(Schema):  # v1.17: stands for Response.text (streamed Markdown)
    kind: Literal["text"] = "text"
    id: str = "text"


class TermBlockPart(Schema):  # v1.17: the terms of a step, shown before its explanation
    kind: Literal["term_block"] = "term_block"
    id: str = Field(min_length=1, max_length=40)
    unit_index: int = Field(ge=1)
    sub_unit_index: int = Field(ge=1)
    terms: list[TermView] = Field(min_length=1, max_length=8)


class UnitProgressPart(Schema):  # v1.17
    kind: Literal["unit_progress"] = "unit_progress"
    id: str = Field(min_length=1, max_length=40)
    lesson_id: int
    mode: LessonKind
    unit_index: int = Field(ge=1)
    unit_count: int = Field(ge=1)
    sub_unit_index: int = Field(0, ge=0)
    sub_unit_count: int = Field(0, ge=0)
    title: str = Field(min_length=1, max_length=80)
    status: UnitStatus
    minutes_left: int | None = Field(None, ge=0)


class QuizItemPublic(Schema):  # v1.17: a quiz item without its answer
    item_id: str = Field(min_length=1, max_length=40)
    type: QuestionType
    text: str = Field(min_length=1, max_length=600)
    options: list[str] = Field(default_factory=list, max_length=4)
    term_id: str = Field("", max_length=40)
    from_earlier_unit: bool = False


class UnitQuizPart(Schema):  # v1.17
    kind: Literal["unit_quiz"] = "unit_quiz"
    id: str = Field(min_length=1, max_length=40)
    quiz_id: str = Field(min_length=1, max_length=60)
    lesson_id: int
    unit_index: int = Field(ge=1)
    items: list[QuizItemPublic] = Field(min_length=1, max_length=5)


class ActionPart(Schema):  # v1.17: an ActionCard placed among the parts
    kind: Literal["action"] = "action"
    id: str = Field(min_length=1, max_length=40)
    card: ActionCard


class SlotView(Schema):  # v1.17: wall-clock time in APP_TIMEZONE
    on_date: date
    start: time
    end: time

    @model_validator(mode="after")
    def end_after_start(self) -> "SlotView":
        if self.end <= self.start:
            raise ValueError("end must be after start")
        return self


class RevisitOfferPart(Schema):  # v1.17: one-line offer + the card that saves it
    kind: Literal["revisit_offer"] = "revisit_offer"
    id: str = Field(min_length=1, max_length=40)
    text: str = Field(min_length=1, max_length=300)
    topic: str = Field(min_length=1, max_length=120)
    slot: SlotView | None = None
    card: ActionCard


class ChoicePurpose(str, Enum):  # v1.17
    diagnostic = "diagnostic"
    self_rating = "self_rating"
    pick_part = "pick_part"
    pick_file = "pick_file"
    level = "level"  # ACC-12: correct the guessed learner level
    learn_intent = "learn_intent"  # CHT-18: answer now or learn?
    tree = "tree"  # CHT-17: jump to a sub-unit from the lesson tab
    decline = "decline"


class ChoiceOption(Schema):  # v1.17
    label: str = Field(min_length=1, max_length=80)
    value: str = Field(min_length=1, max_length=60)


class ChoicesPart(Schema):  # v1.17: chips that send a value, not only text
    kind: Literal["choices"] = "choices"
    id: str = Field(min_length=1, max_length=40)
    purpose: ChoicePurpose
    options: list[ChoiceOption] = Field(min_length=1, max_length=6)


class HelpContact(Schema):  # v1.17: fixed by code, never by a model
    label: str = Field(min_length=1, max_length=80)
    number: str = Field(pattern=r"^[0-9+ ]{2,20}$")


class SafetyBannerPart(Schema):  # v1.17: only with the fixed crisis text (IDEA-004)
    kind: Literal["safety_banner"] = "safety_banner"
    id: str = Field(min_length=1, max_length=40)
    level: Literal["crisis"] = "crisis"
    contacts: list[HelpContact] = Field(min_length=1, max_length=4)


MessagePart = Annotated[
    TextPart
    | TermBlockPart
    | UnitProgressPart
    | UnitQuizPart
    | ActionPart
    | RevisitOfferPart
    | ChoicesPart
    | SafetyBannerPart,
    Field(discriminator="kind"),
]


class ChoiceAnswer(Schema):  # v1.17: ChatSend.choice, the value of a pressed chip
    part_id: str = Field(min_length=1, max_length=40)
    value: str = Field(min_length=1, max_length=60)


# --- The side chat "lesson" tab (CHT-17) and unit quizzes ---------------------------------------


class LessonFileRef(Schema):  # v1.17
    id: int
    name: str


class SubUnitView(Schema):  # v1.17
    index: int = Field(ge=1)
    title: str
    goal: str = ""
    minutes: int = Field(ge=0)
    status: UnitStatus = UnitStatus.pending


class UnitView(Schema):  # v1.17
    index: int = Field(ge=1)
    title: str
    goal: str = ""
    minutes: int = Field(ge=0)
    status: UnitStatus = UnitStatus.pending
    sub_units: list[SubUnitView] = []


class SubGoalView(Schema):  # v1.17
    index: int = Field(ge=1)
    title: str
    minutes: int = Field(ge=0)
    status: UnitStatus = UnitStatus.pending


class LessonView(Schema):  # v1.17: GET /chat/conversations/{id}/lesson; the plan as a tree
    lesson_id: int
    mode: LessonKind
    status: LessonStatus
    title: str
    files: list[LessonFileRef] = []
    level: LearnerLevel | None = None
    units: list[UnitView] = []
    current_unit: int = Field(1, ge=1)
    current_sub_unit: int = Field(1, ge=1)
    minutes_total: int = Field(0, ge=0)
    minutes_left: int = Field(0, ge=0)
    terms: list[TermView] = []
    weak: list[str] = []
    subgoals: list[SubGoalView] = []


class QuizAnswerIn(Schema):  # v1.17
    item_id: str = Field(min_length=1, max_length=40)
    answer: str = Field("", max_length=2000)


class QuizSubmit(Schema):  # v1.17: body of POST /chat/lessons/{id}/quiz
    quiz_id: str = Field(min_length=1, max_length=60)
    answers: list[QuizAnswerIn] = Field(min_length=1, max_length=5)


class QuizItemResult(Schema):  # v1.17
    item_id: str
    correct: bool
    credit: float = Field(ge=0, le=1)
    answer: str  # the correct answer, shown after submit
    explanation: str = ""
    source: Source | None = None


class QuizResult(Schema):  # v1.17: graded by code
    quiz_id: str
    results: list[QuizItemResult]
    score: float = Field(ge=0, le=1)
    passed: bool


# v1.17: these name classes defined above ("ChoiceAnswer", "MessagePart")
for _model in (Request, ChatSend, Response, ChatStreamEvent, Message):
    _model.model_rebuild()


# ===========================================================================
# v2.0 — StudyMate v2 (ADR 0020): Books, assets, stars, answers, referee, butler, lecture, quiz
# Field lists follow docs/v2 (vault): 02 Core objects/Book.md, Asset.md, 01 Four questions/
# Q3 Progress.md (database list) and Decisions 2026-12-11 D17 (added tables, topic = asset).
# ===========================================================================


class BookStatus(str, Enum):  # v2.0: Book card status; "late" = deadline passed, not done
    active = "active"
    done = "done"
    late = "late"


class BookSource(str, Enum):  # v2.0: how the Book was made
    manual = "manual"
    file = "file"
    image = "image"
    web_course = "web_course"


class BookRole(str, Enum):  # v2.0: sharing roles (WP17)
    owner = "owner"
    editor = "editor"
    viewer = "viewer"


class AssetFormat(str, Enum):  # v2.0: the asset formats of docs/v2/02 Core objects/Asset.md
    text = "text"
    quiz = "quiz"
    comparison = "comparison"
    flashcard = "flashcard"
    image = "image"
    video = "video"
    links = "links"
    file = "file"


class AssetOrigin(str, Enum):  # v2.0: who or what created the asset (`created_by`)
    user = "user"
    file = "file"
    exam = "exam"
    quiz_game = "quiz_game"
    lecture = "lecture"
    ai_chat = "ai_chat"
    schedule = "schedule"
    web_link = "web_link"
    import_ = "import"


class ChangedBy(str, Enum):  # v2.0: who made an asset version / link
    user = "user"
    algorithm = "algorithm"
    ai = "ai"
    butler = "butler"


class LinkKind(str, Enum):  # v2.0: an arrow between two assets; prerequisite feeds A08 / A12
    related = "related"
    prerequisite = "prerequisite"


class StarAction(str, Enum):  # v2.0: A15 earning actions
    asset_created = "asset_created"
    asset_grown = "asset_grown"
    answer_correct = "answer_correct"
    exam_finished = "exam_finished"
    lesson_done = "lesson_done"
    unit_done = "unit_done"
    mission_done = "mission_done"
    weak_cleared = "weak_cleared"


class AnswerSource(str, Enum):  # v2.0: where a graded answer came from (AnswerLog)
    exam = "exam"
    quiz_game = "quiz_game"
    unit_quiz = "unit_quiz"
    cram_drill = "cram_drill"
    comparison = "comparison"
    chat_quiz = "chat_quiz"


class AnswerFlag(str, Enum):  # v2.0: A21 part 2 flags on one answer
    rapid_guess = "rapid_guess"
    maybe_luck = "maybe_luck"
    dont_know = "dont_know"


class RefereeOutcome(str, Enum):  # v2.0: A17 what happened to one algorithm result
    skipped = "skipped"  # confidence high enough, or AI unavailable / No-AI on
    confirmed = "confirmed"  # AI gave the same result
    kept_algorithm = "kept_algorithm"
    used_ai = "used_ai"
    shadow = "shadow"  # AI's result stored, scored later against real data
    timeout = "timeout"


class ButlerActionStatus(str, Enum):  # v2.0: A20 one action of a butler plan
    planned = "planned"
    confirmed = "confirmed"  # v2.15: the student said yes; runs step by step
    applied = "applied"
    undone = "undone"
    failed = "failed"
    stopped = "stopped"


class StudyTimeSource(str, Enum):  # v2.0: A22 where study minutes came from
    focus_timer = "focus_timer"
    mission = "mission"
    exam = "exam"
    quiz_game = "quiz_game"
    lecture = "lecture"


class SessionKind(str, Enum):  # v2.0: what a planned study session (mission) is for
    task = "task"
    book = "book"
    asset = "asset"
    lesson = "lesson"
    review = "review"  # spaced-repetition review mission (A14)
    weak_review = "weak_review"  # weak-topic review (A08, R39)
    cram = "cram"  # cram drill before an exam (Lecture module)


class TaskLinkStatus(str, Enum):  # v2.0: A06 task ↔ Book link
    auto = "auto"  # found by the algorithm (or AI through the referee)
    user = "user"  # set by the student; the algorithm never changes it
    unlinked = "unlinked"  # nothing found yet; retried later


class LectureScope(str, Enum):  # v2.0: a lecture from a shared Book is personal or shared
    personal = "personal"
    shared = "shared"


class LectureLessonStatus(str, Enum):  # v2.0: done when the student marks it
    todo = "todo"
    done = "done"


class QuizMode(str, Enum):  # v2.0: Quiz game "Luyện liên tục"
    one_book = "one_book"
    all_books = "all_books"
    survival = "survival"  # "3 wrong answers and it stops"


class QuizSessionStatus(str, Enum):  # v2.0
    preparing = "preparing"
    ready = "ready"
    active = "active"
    finished = "finished"


class CardState(str, Enum):  # v2.0: FSRS card state (A14)
    new = "new"
    learning = "learning"
    review = "review"
    relearning = "relearning"


# --- Plan output added to the v1 planner shapes ---


class PlanReason(str, Enum):  # v2.9: why the plan changed on its own (`PlanChange.reason`)
    new_plan = "new_plan"  # the student asked for a new plan
    new_day = "new_day"  # the first visit of the day
    task_changed = "task_changed"  # a task was added, edited, finished or deleted
    free_time_changed = "free_time_changed"
    settings_changed = "settings_changed"  # study preferences, rest days
    session_marked = "session_marked"  # missed, partial, or another time than planned
    day_done = "day_done"  # R37: today was finished early
    study_today = "study_today"  # R7
    book_changed = "book_changed"  # R56: a scheduled Book or asset changed
    course_changed = "course_changed"  # a Course was archived or opened again
    rules_checked = "rules_checked"  # v2.10: R47, a check found a plan that breaks less


class PlanRule(str, Enum):  # v2.10: A05 rules that give way to a deadline, the mildest first (R51)
    spare_room = "spare_room"  # R34
    exam_buffer = "exam_buffer"  # R27
    same_subject = "same_subject"  # R25
    class_buffer = "class_buffer"  # R3
    rest_time = "rest_time"  # R2
    short_break = "short_break"  # R12, R13: shorter breaks, longer study in a row
    long_day = "long_day"  # R11
    rest_day = "rest_day"  # R6


class BrokenRule(Schema):  # v2.10: R53 "do it and tell": one rule broken for one piece of work
    rule: PlanRule
    task_id: int | None = None
    book_id: int | None = None
    title: str = ""
    dates: list[date] = []


class DeadlineState(str, Enum):  # v2.10: R48
    safe = "safe"
    tight = "tight"  # fits, but uses the spare room
    rules_broken = "rules_broken"  # fits only because rules were broken
    impossible = "impossible"  # does not fit: warn at once (R54)


class DeadlineTarget(Schema):  # v2.10: R33 in-between target of big work with a far deadline
    percent: int  # 25, 50, 75
    on_date: date
    done: bool = False


class DeadlineRisk(Schema):  # v2.10: R35
    task_id: int | None = None
    book_id: int | None = None
    title: str = ""
    deadline: datetime
    coefficient: float = Field(ge=0)  # work due until then / study time until then, rules kept
    minutes_left: int = Field(ge=0)  # of this work alone
    missing_minutes: int = Field(0, ge=0)  # what does not fit
    state: DeadlineState
    targets: list[DeadlineTarget] = []


class RuleProposal(Schema):  # v2.10: AI's version of "which rules to break" (A17, R47)
    keep: list[PlanRule] = []  # rules that need not be broken
    reason: str = Field("", max_length=500)


class PlanChange(Schema):  # v2.0: R44 "tell the user what moved" after an automatic replan
    session_id: int | None = None
    title: str
    change: Literal["added", "moved", "removed", "resized"]
    from_date: date | None = None
    to_date: date | None = None
    reason: str = ""  # a PlanReason


# --- Assets: per-format content (every format has `format` so the JSON says what it is) ---


class TextContent(Schema):
    format: Literal["text"] = "text"
    markdown: str = Field("", max_length=200_000)  # Markdown + KaTeX math + code blocks


class QuizAssetItem(Schema):  # v2.0 (v1.17 QuizItem is the chat unit-quiz item)
    question: str = Field(min_length=1, max_length=5000)
    answer: str = Field("", max_length=5000)
    answer_hidden: bool = True


class QuizContent(Schema):
    format: Literal["quiz"] = "quiz"
    items: list[QuizAssetItem] = Field(default_factory=list, max_length=500)


class ComparisonPanel(Schema):
    title: str = Field("", max_length=200)
    image_file_id: int | None = None
    details: list[str] = Field(default_factory=list, max_length=100)


class ComparisonContent(Schema):
    format: Literal["comparison"] = "comparison"
    panels: list[ComparisonPanel] = Field(min_length=2, max_length=4)
    reference_panel: int | None = Field(None, ge=0, le=3)  # A16 grades the others against it

    @model_validator(mode="after")
    def reference_exists(self) -> "ComparisonContent":
        if self.reference_panel is not None and self.reference_panel >= len(self.panels):
            raise ValueError("reference_panel must point to one of the panels")
        return self


class FlashCard(Schema):
    front: str = Field(min_length=1, max_length=1000)  # word / name / event (top third)
    back: str = Field("", max_length=5000)  # explanation (the answer)


class FlashcardContent(Schema):  # a data asset: questions are made from it, never self-marked
    format: Literal["flashcard"] = "flashcard"
    cards: list[FlashCard] = Field(default_factory=list, max_length=2000)


class ImageContent(Schema):
    format: Literal["image"] = "image"
    file_id: int | None = None
    ocr_text: str = Field("", max_length=100_000)
    diagram_lines: list[str] = Field(default_factory=list, max_length=500)
    image_type: str | None = Field(None, max_length=40)  # printed, handwriting, table, diagram …
    read_by: Literal["ocr", "ai"] | None = None
    read_confidence: float | None = Field(None, ge=0, le=1)  # v2.18: A03 confidence
    unreadable: bool = False  # v2.18: OCR gave up and no AI could read it ("could not read")


class VideoContent(Schema):
    format: Literal["video"] = "video"
    file_id: int | None = None
    url: str | None = Field(None, max_length=2000)
    duration_s: int | None = Field(None, ge=0)

    @model_validator(mode="after")
    def file_or_url(self) -> "VideoContent":
        if self.file_id is None and not self.url:
            raise ValueError("a video needs an uploaded file or a link")
        return self


class LinkItem(Schema):
    url: str = Field(min_length=1, max_length=2000)
    title: str = Field("", max_length=300)


class LinksContent(Schema):
    format: Literal["links"] = "links"
    links: list[LinkItem] = Field(default_factory=list, max_length=200)


class FileContent(Schema):  # v2.24: attached downloadable study document card
    format: Literal["file"] = "file"
    file_id: int | None = None
    filename: str = Field("", max_length=255)
    file_type: str = Field("", max_length=20)
    size_bytes: int | None = Field(None, ge=0)
    description: str = Field("", max_length=5000)


AssetContent = Annotated[
    TextContent
    | QuizContent
    | ComparisonContent
    | FlashcardContent
    | ImageContent
    | VideoContent
    | LinksContent
    | FileContent,
    Field(discriminator="format"),
]


class AssetMeasure(Schema):  # v2.0: A01 (+ A10 blend): length → difficulty → complexity → time
    length_words: int = Field(0, ge=0)
    difficulty: float = Field(0, ge=0, le=1)
    complexity: float = Field(0, ge=0, le=1)
    completion_minutes: float = Field(0, ge=0)
    difficulty_level: int = Field(3, ge=1, le=5)
    length_level: int = Field(3, ge=1, le=5)
    blended_difficulty_level: float | None = Field(None, ge=1, le=5)  # A10
    blended_length_level: float | None = Field(None, ge=1, le=5)  # A10
    effort_factor: float = Field(1, ge=0, le=1)  # A21 part 1: is the asset real work
    effort_notes: list[str] = []  # v2.5: why: copy, paste, machine, gibberish, off_topic …
    confidence: float = Field(0, ge=0, le=1)
    measured_at: datetime | None = None


class MeasureProposal(Schema):  # v2.5: AI's version of an A01 measurement (A17, shadow mode)
    difficulty: float = Field(ge=0, le=1)
    complexity: float = Field(ge=0, le=1)
    completion_minutes: float = Field(ge=0, le=1440)
    reason: str = Field("", max_length=500)


class UserRating(Schema):  # v2.0: the student's own 5-level rating (Measurements note)
    hard: int | None = Field(None, ge=1, le=5)
    long: int | None = Field(None, ge=1, le=5)


class AssetSourceRef(Schema):  # v2.0: where an asset's content came from, for citations
    file_id: int | None = None
    pages: list[int] = []
    url: str | None = Field(None, max_length=2000)
    exam_id: int | None = None
    attempt_id: int | None = None
    question_id: int | None = None
    session_id: int | None = None  # "Session note" from a mission
    order: int | None = Field(None, ge=0)  # v2.4: place in the file, for A02 and A12
    headings: list[str] = []  # v2.4: the headings above this piece, outermost first (A13)
    confidence: float | None = Field(None, ge=0, le=1)  # v2.4: A13, how sure the cut is


class AiNote(Schema):  # v2.0: one note in the asset's right-edge AI column
    id: str = Field(min_length=1, max_length=40)
    text: str = Field(min_length=1, max_length=20_000)
    highlight: str | None = Field(None, max_length=2000)  # the spot it explains (Lecture)
    created_at: datetime
    accepted: bool = False  # "accept" moves it into the content as a new version


class BoardPosition(Schema):
    x: float = 0
    y: float = 0
    w: float | None = None
    h: float | None = None


class BoardCluster(Schema):
    id: str = Field(min_length=1, max_length=40)
    label: str = Field("", max_length=120)
    asset_ids: list[int] = []


class ShelfPosition(Schema):  # v2.20: 3D bookshelf slot (wing/deck 0..11, bay 0..4, slot 0..4)
    deck: int = Field(0, ge=0, le=11)
    bay: int = Field(0, ge=0, le=4)
    slot: int = Field(0, ge=0, le=4)


class BookShelfPlacement(Schema):  # v2.20: one Book's position on a multi-wing 5-bay bookshelf
    book_id: int
    deck: int = Field(0, ge=0, le=11)
    bay: int = Field(0, ge=0, le=4)
    slot: int = Field(0, ge=0, le=4)


class ShelfLayoutUpdate(Schema):  # v2.20: PATCH /books/shelf
    placements: list[BookShelfPlacement] = Field(min_length=1, max_length=300)


class ShelfLayout(Schema):  # v2.20: GET /books/shelf and PATCH /books/shelf response
    wing_count: int = Field(1, ge=1, le=12)
    slots_per_wing: int = 25
    placements: list[BookShelfPlacement] = []


class BoardState(Schema):  # v2.0: whiteboard layout of a Book (A02)
    positions: dict[int, BoardPosition] = {}
    clusters: list[BoardCluster] = []
    shelf: ShelfPosition | None = Field(None, exclude=True)
    undo: dict[str, Any] | None = Field(None, exclude=True)  # v2.12: the board before Organize


# --- Books ---


class BookCreate(Schema):  # v2.0: BOOK
    name: str = Field(min_length=1, max_length=120)
    description: str = Field("", max_length=2000)
    course_id: int | None = None  # None → the "Unsorted" Course
    deadline: datetime | None = None
    schedule: bool = False  # "Add to schedule?" asked at creation (R21b)
    protected_default: bool = False  # Book setting: new assets start as "AI may not edit"
    auto_lecture_schedule: bool = True  # Book setting: lectures scheduled automatically (R21c)

    @field_validator("deadline")
    @classmethod
    def deadline_has_timezone(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.tzinfo is None:
            raise ValueError("deadline must include a timezone")
        return value


class BookUpdate(Schema):  # v2.0
    name: str | None = Field(None, min_length=1, max_length=120)
    description: str | None = Field(None, max_length=2000)
    course_id: int | None = None
    deadline: datetime | None = None
    schedule: bool | None = None
    protected_default: bool | None = None
    auto_lecture_schedule: bool | None = None
    board: BoardState | None = None

    _no_null = field_validator("name", "schedule", "protected_default", "auto_lecture_schedule")(
        _not_null
    )


class Book(Schema):  # v2.0: a study place for one subject, made of assets on a whiteboard
    id: int
    user_id: int  # the owner
    course_id: int
    name: str
    description: str = ""
    created_at: datetime  # shown on the card
    deadline: datetime | None = None
    status: BookStatus = BookStatus.active
    finished_at: datetime | None = None  # when the flag closed it (done button or deadline)
    stars_total: float = 0  # filled by the flag (A15)
    source: BookSource = BookSource.manual
    schedule: bool = False
    protected_default: bool = False
    auto_lecture_schedule: bool = True
    board: BoardState = BoardState()
    deleted_at: datetime | None = None  # in the trash for 30 days

    @field_validator("board", mode="before")
    @classmethod
    def board_default(cls, value: Any) -> Any:
        return value or {}


class BookMemberCreate(Schema):  # v2.0: invite a classmate (WP17)
    email: EmailStr
    role: Literal["editor", "viewer"] = "viewer"


class BookMemberUpdate(Schema):  # v2.16: the owner changes a member's role (WP17)
    role: Literal["editor", "viewer"]


class MemberSchedule(Schema):  # v2.16: a member chooses whether to schedule a shared Book (WP17)
    schedule: bool


class BookMember(Schema):  # v2.0: a classmate in a shared Book (the owner is Book.user_id)
    id: int
    book_id: int
    user_id: int
    role: BookRole
    schedule: bool = False  # each member chooses whether to schedule it
    joined_at: datetime


class BookCard(Schema):  # v2.2: the closed Book as a "description paper" (Dashboard, Books tab)
    book: Book
    course_code: str
    course_name: str
    course_color: str
    assets_count: int = Field(0, ge=0)
    assets_done: int = Field(0, ge=0)
    percent_studied: float = Field(0, ge=0, le=100)  # assets marked done / assets
    minutes_left: float = Field(0, ge=0)  # A01 completion minutes of the unfinished assets
    stars: float = Field(0, ge=0)  # stars this student earned in the Book (private)
    linked_tasks: int = Field(0, ge=0)  # A06
    scheduled: bool = False  # this student's schedule choice
    members_count: int = Field(0, ge=0)  # 0 = not shared


# --- Assets ---


class AssetCreate(Schema):  # v2.0: AST
    title: str = Field(min_length=1, max_length=200)
    content: AssetContent
    protected: bool | None = None  # None → the Book's protected_default
    schedule: bool = False  # schedule this one asset on its own (R21b)
    user_rating: UserRating | None = None
    editing_seconds: float | None = Field(None, ge=0)  # v2.5: time in the editor (A21 paste check)


class AssetUpdate(Schema):  # v2.0
    title: str | None = Field(None, min_length=1, max_length=200)
    content: AssetContent | None = None
    protected: bool | None = None
    schedule: bool | None = None
    user_rating: UserRating | None = None
    done: bool | None = None  # "% of assets studied" on the Book card
    editing_seconds: float | None = Field(None, ge=0)  # v2.5: since the last save (A21)

    _no_null = field_validator("title", "protected", "schedule", "done")(_not_null)


class Asset(Schema):  # v2.0: one piece of the student's knowledge in one format
    id: int
    book_id: int
    user_id: int  # the creator (stars for creating it go only to them)
    format: AssetFormat
    title: str
    content: AssetContent
    created_by: AssetOrigin = AssetOrigin.user
    protected: bool = False  # "don't touch": AI refines a copy instead
    source: AssetSourceRef | None = None
    ai_notes: list[AiNote] = []
    measure: AssetMeasure | None = None
    user_rating: UserRating | None = None
    schedule: bool = False
    done: bool = False
    needs_review: bool = False  # A18 feedback loop (D16)
    last_studied_at: datetime | None = None
    version: int = Field(1, ge=1)
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None = None

    @field_validator("ai_notes", mode="before")
    @classmethod
    def notes_default(cls, value: Any) -> Any:
        return value or []

    @model_validator(mode="after")
    def format_matches_content(self) -> "Asset":
        if self.content.format != self.format.value:
            raise ValueError("content.format must match the asset format")
        return self


class AssetCopy(Schema):  # v2.3: copy an asset into another Book (an asset has one Book)
    book_id: int


class LinkAssetCreate(Schema):  # v2.3: pasting a web link makes a Links asset
    url: str = Field(min_length=1, max_length=2000, pattern=r"^https?://")
    title: str = Field("", max_length=300)


class CsvImport(Schema):  # v2.3: Anki / Quizlet export (term, definition per line) → flash cards
    title: str = Field("Imported cards", min_length=1, max_length=200)
    text: str = Field(min_length=1, max_length=1_000_000)


class SessionNoteCreate(Schema):  # v2.3: "Session note" button after a mission → Text box asset
    text: str = Field("", max_length=20_000)


class UploadMode(str, Enum):  # v2.4: the "has a file" dialog (Q1)
    new_book = "new_book"
    into_book = "into_book"
    merge_asset = "merge_asset"


class FileBlock(Schema):  # v2.4: A13, one unit of a file in reading order (never stored)
    kind: Literal[
        "heading", "paragraph", "table", "code", "image",
        "quiz", "flashcard", "comparison", "links",
    ]  # fmt: skip
    text: str = ""  # everything the block says, whatever its kind: nothing may be lost
    level: int = Field(0, ge=0)  # headings: 1 = outermost
    page: int = Field(1, ge=1)
    rows: list[list[str]] = []  # tables
    lang: str = ""  # code
    image: int | None = None  # index into the file's pictures
    title: str = ""  # quiz, flashcard, comparison, links: the heading they stood under
    content: AssetContent | None = None  # the same four kinds, already in their asset format
    fit: float = Field(1, ge=0, le=1)  # share of lines that match the format's pattern


class FileStructure(Schema):  # v2.4: A13, a file read into blocks
    blocks: list[FileBlock] = []
    tree_confidence: float = Field(1, ge=0, le=1)  # 1 = the file's own headings
    page_count: int = Field(1, ge=1)


class AssetPiece(Schema):  # v2.4: A13, one future asset
    title: str = Field(min_length=1, max_length=200)
    content: AssetContent
    pages: list[int] = []
    headings: list[str] = []
    image: int | None = None  # index into the file's pictures (image pieces)
    confidence: float = Field(1, ge=0, le=1)


class SplitPiece(Schema):  # v2.4: A13 + A17, AI's version of one cut
    first_block: int = Field(ge=0)
    title: str = Field("", max_length=200)


class SplitProposal(Schema):  # v2.4: A13 + A17, AI sees the outline, not the file
    pieces: list[SplitPiece] = Field(min_length=1, max_length=500)
    as_text: list[int] = []  # blocks the algorithm took for a quiz, cards … that are plain text


class BookChapterPlan(Schema):  # v2.22: AI chapter grouping for uploaded documents (internal)
    title: str = Field(min_length=1, max_length=200)
    start_block: int = Field(ge=0)
    end_block: int = Field(ge=0)
    is_thin_slide: bool = False
    summary: str = Field("", max_length=400)


class BookOutlinePlan(Schema):  # v2.22: AI 2-step document-to-whiteboard chapter plan (internal)
    chapters: list[BookChapterPlan] = Field(min_length=1, max_length=8)


class BookAiBuildRequest(Schema):  # v2.28: POST /books/{id}/ai-build optional mode & prompt
    mode: Literal["rebuild", "append"] = "rebuild"
    instruction: str = Field("", max_length=2000)


class BookSupplementCard(Schema):  # v2.28: internal AI supplement card draft
    title: str = Field(min_length=1, max_length=200)
    format: Literal["text", "flashcard", "quiz"] = "text"
    markdown: str = Field("", max_length=20_000)
    cards: list[FlashCard] = Field(default_factory=list, max_length=30)
    items: list[QuizAssetItem] = Field(default_factory=list, max_length=30)


class BookSupplementBatch(Schema):  # v2.28: internal AI supplement batch output
    cards: list[BookSupplementCard] = Field(min_length=1, max_length=6)


class BookUpload(Schema):  # v2.4: POST /books/upload and POST /books/from-course
    book: Book
    file: StoredFile | None = None  # the kept original (None for a web course)
    assets: list[Asset]  # created, or the one that grew first (merge_asset)
    confidence: float = Field(1, ge=0, le=1)  # A13 for the whole file


class CourseBookCreate(Schema):  # v2.4: the web course's Save button → a Book (Q1 "No file")
    title: str = Field(min_length=1, max_length=120)
    markdown: str = Field(min_length=1, max_length=400_000)
    course_id: int | None = None  # None → the "Unsorted" Course


class AssetVersion(Schema):  # v2.0: every change saves a version, kept 30 days
    id: int
    asset_id: int
    version: int = Field(ge=1)
    title: str
    content: AssetContent
    changed_by: ChangedBy = ChangedBy.user
    changed_by_user_id: int | None = None  # in a shared Book: who made the change
    created_at: datetime


class AssetLinkCreate(Schema):  # v2.0: an arrow drawn by the student
    from_asset_id: int
    to_asset_id: int
    label: str | None = Field(None, max_length=60)  # "causes", "example of" …
    kind: LinkKind = LinkKind.related

    @model_validator(mode="after")
    def not_self(self) -> "AssetLinkCreate":
        if self.from_asset_id == self.to_asset_id:
            raise ValueError("an arrow needs two different assets")
        return self


class AssetLink(AssetLinkCreate):  # v2.0
    id: int
    book_id: int
    by: ChangedBy = ChangedBy.user
    confidence: float = Field(1, ge=0, le=1)  # 1 for the student's own arrows
    created_at: datetime


# --- Stars, answers, mastery ---


class StarEvent(Schema):  # v2.0: one reward (A15); never deleted (stars are effort)
    id: int
    user_id: int
    action: StarAction
    amount: float = Field(ge=0)
    book_id: int | None = None
    course_id: int | None = None
    asset_id: int | None = None
    attempt_id: int | None = None
    ref: str | None = Field(None, max_length=80)  # e.g. "lesson:12", "topic:34"
    created_at: datetime


class StarLabel(str, Enum):  # v2.8: A04, what a day's or week's stars mean
    low = "low"  # Chưa tập trung
    normal = "normal"  # Bình thường; from here on a day keeps the streak
    good = "good"  # Tốt
    excellent = "excellent"  # Xuất sắc


class StarLevels(Schema):  # v2.8: A04 thresholds of one student, in force from `since`
    since: date
    day: tuple[float, float, float]  # normal, good, excellent
    week: tuple[float, float, float]


class StarDay(Schema):  # v2.8
    on_date: date
    stars: float = Field(ge=0)
    label: StarLabel
    rest_day: bool = False  # never grows or breaks the streak


class StarProgress(Schema):  # v2.8: GET /progress/stars (A15, A04)
    start: date  # Monday
    days: list[StarDay]
    week_stars: float = Field(ge=0)
    week_label: StarLabel
    today: StarDay
    total: float = Field(ge=0)
    streak: int = Field(ge=0)  # days in a row that reached "normal"
    day_levels: tuple[float, float, float]
    week_levels: tuple[float, float, float]


class AnswerLogCreate(Schema):  # v2.0: what record_answer (seam S7) receives
    source: AnswerSource
    question_id: int | None = None
    asset_id: int | None = None  # the topic (D17)
    book_id: int | None = None
    course_id: int | None = None
    attempt_id: int | None = None
    quiz_session_id: int | None = None
    lesson_id: int | None = None
    answer: str = Field("", max_length=20_000)
    credit: float = Field(ge=0, le=1)  # A16
    grade_confidence: float = Field(1, ge=0, le=1)
    certainty: Certainty | None = None
    time_ms: int | None = Field(None, ge=0)


class AnswerLog(AnswerLogCreate):  # v2.0: one graded answer, from any source
    id: int
    user_id: int
    flags: list[AnswerFlag] = []  # A21 part 2
    credit_weight: float = Field(1, ge=0, le=1)  # how much it counts for mastery and stars
    created_at: datetime


class TopicState(Schema):  # v2.6: GET /progress/mastery (A08, seam S9)
    asset_id: int  # the topic
    title: str
    book_id: int | None = None
    course_id: int | None = None
    mastery: float = Field(ge=0, le=1)  # today, after forgetting
    confidence: float = Field(ge=0, le=1)
    answers: int = Field(ge=0)
    weak: bool
    strong: bool
    weak_since: datetime | None = None
    last_seen_at: datetime | None = None
    review_first: int | None = None  # weak topic: the weak asset it builds on, to review before it


class ComparisonGradeRequest(Schema):  # v2.6: POST /assets/{id}/grade (A16)
    certainty: Certainty | None = None
    time_ms: int | None = Field(None, ge=0)


class PanelGrade(Schema):  # v2.6: one panel graded against the reference panel (A16)
    panel: int = Field(ge=0, le=3)
    credit: float = Field(ge=0, le=1)
    confidence: float = Field(ge=0, le=1)
    missing: list[str] = []  # key words of the reference that are not there
    reason: str = ""  # why, when AI's grade replaced the rules' one
    graded_by: GradedBy = GradedBy.rules


class ComparisonGrade(Schema):  # v2.6
    panels: list[PanelGrade]
    credit: float = Field(ge=0, le=1)  # average over the panels
    confidence: float = Field(ge=0, le=1)  # of the least sure panel


class MasteryState(Schema):  # v2.0: "TopicMastery" table of the vault (name taken by v1.2)
    id: int
    user_id: int
    asset_id: int  # topic = the source asset (D17), grouped up to Book and Course
    book_id: int | None = None
    course_id: int | None = None
    p_mastered: float = Field(0.3, ge=0, le=1)  # BKT
    ability: float = 0  # Elo ability on this topic
    answers: int = Field(0, ge=0)
    correct: float = Field(0, ge=0)
    weak: bool = False
    weak_since: datetime | None = None
    last_seen_at: datetime | None = None
    updated_at: datetime


# --- AI referee, butler, study time ---


class RefereeDecision(Schema):  # v2.1: what referee.review (seam S6) returns to the algorithm
    result: Any  # the kept result: the algorithm's, unless AI's measured better
    outcome: RefereeOutcome
    confidence: float = Field(ge=0, le=1)  # the algorithm's confidence (unchanged)
    used_ai: bool = False
    log_id: int | None = None  # RefereeLog row, None when skipped (nothing was asked)


class RefereeWinRate(Schema):  # v2.1: A17 "when is AI better", per algorithm × confidence bucket
    algorithm: str
    bucket_low: float = Field(ge=0, le=1)
    bucket_high: float = Field(ge=0, le=1)
    checked: int = Field(ge=0)  # results AI was asked about
    ai_wins: int = Field(ge=0)  # of those, kept AI's result
    win_rate: float | None = Field(None, ge=0, le=1)  # None while checked == 0


class RefereeLog(Schema):  # v2.0: A17, hidden from the student; feeds the win-rate table
    id: int
    user_id: int | None = None
    algorithm: str = Field(min_length=1, max_length=10)  # "A01" …
    input_hash: str = Field(max_length=64)
    algo_result: Any = None
    algo_confidence: float = Field(ge=0, le=1)
    ai_result: Any = None
    algo_score: float | None = None
    ai_score: float | None = None
    metrics: dict[str, Any] = {}
    outcome: RefereeOutcome
    reason: str = Field("", max_length=500)
    provider: str | None = Field(None, max_length=60)
    duration_ms: int | None = Field(None, ge=0)
    created_at: datetime


class ButlerAction(Schema):  # v2.0: A20 one action of a confirmed plan; the undo log
    id: int
    user_id: int
    conversation_id: int | None = None
    plan_id: str = Field(min_length=1, max_length=40)  # groups the actions of one plan
    position: int = Field(0, ge=0)
    action: str = Field(min_length=1, max_length=60)  # a catalogue name, e.g. "session.move"
    args: dict[str, Any] = {}
    status: ButlerActionStatus = ButlerActionStatus.planned
    result: dict[str, Any] = {}
    undo: dict[str, Any] = {}  # what is needed to undo it
    created_ids: dict[str, list[int]] = {}  # what it created (Undo may delete only these)
    created_at: datetime
    applied_at: datetime | None = None
    undone_at: datetime | None = None


class StudyTimeEvent(Schema):  # v2.0: A22 minutes studied, never counted twice
    id: int
    user_id: int
    source: StudyTimeSource
    ref_id: int | None = None  # session / attempt / quiz session / lesson id
    book_id: int | None = None
    course_id: int | None = None
    on_date: date  # local day in APP_TIMEZONE
    started_at: datetime
    ended_at: datetime
    minutes: float = Field(ge=0, le=180)
    asset_id: int | None = None  # v2.11: real time per asset for A01


# --- Lecture module ---


class Lecture(Schema):  # v2.0: a teaching path over one or several Books of one Course
    id: int
    user_id: int
    course_id: int
    book_ids: list[int] = Field(min_length=1)
    title: str = Field(min_length=1, max_length=200)
    scope: LectureScope = LectureScope.personal
    schedule: bool = True  # the switch on the lecture page (R21c)
    ai_structured: bool = True  # v2.26: False when created manually without AI grouping
    confidence: float = Field(0, ge=0, le=1)  # A12
    outdated: bool = False  # v2.20: source Book changed since built_at (user triggers update)
    changes: list[str] = []  # what changed in source Books since built_at
    built_at: datetime | None = None
    created_at: datetime

    @field_validator("outdated", mode="before")
    @classmethod
    def _default_outdated(cls, v: object) -> bool:
        return bool(v) if v is not None else False

    @field_validator("ai_structured", mode="before")
    @classmethod
    def _default_ai_structured(cls, v: object) -> bool:
        return True if v is None else bool(v)


class LectureUnit(Schema):  # v2.0: a cluster of related assets; done when all lessons are done
    id: int
    lecture_id: int
    position: int = Field(ge=0)
    title: str
    summary: str = ""  # v2.20: AI-written unit goal/summary
    asset_ids: list[int] = []
    quiz_question_ids: list[int] = []  # the unit quiz (practice, never blocks the unit)

    @field_validator("summary", mode="before")
    @classmethod
    def _default_summary(cls, v: object) -> str:
        return str(v) if v is not None else ""


class LectureLesson(Schema):  # v2.0: one sitting: one or a few assets
    id: int
    lecture_id: int
    unit_id: int
    position: int = Field(ge=0)
    title: str
    objective: str = ""  # v2.20: AI-written lesson learning objective
    asset_ids: list[int] = []
    estimated_minutes: int = Field(15, ge=1, le=240)  # v2.20: estimated reading time
    missing_concepts: list[str] = []  # v2.20: concepts AI flagged as missing in source Books
    content_markdown: str | None = None  # v2.20: AI-written lesson content (lazy-generated)
    ai_supplement_markdown: str | None = None  # v2.25: AI supplement keeping Book content intact
    ai_notes: list[dict] = []  # v2.20: highlight-to-explain notes on the lesson content
    generated_at: datetime | None = None  # v2.20: when content_markdown was last written
    status: LectureLessonStatus = LectureLessonStatus.todo
    changed: bool = False  # its assets changed since built_at
    done_at: datetime | None = None

    @field_validator("objective", mode="before")
    @classmethod
    def _default_objective(cls, v: object) -> str:
        return str(v) if v is not None else ""

    @field_validator("estimated_minutes", mode="before")
    @classmethod
    def _default_minutes(cls, v: object) -> int:
        return int(v) if v is not None else 15

    @field_validator("missing_concepts", "ai_notes", mode="before")
    @classmethod
    def _default_list(cls, v: object) -> list:
        return list(v) if v is not None else []


# --- Quiz game "Luyện liên tục" ---


class QuizSession(Schema):  # v2.0: one session of up to 15 questions; finished = a quiz record
    id: int
    user_id: int
    mode: QuizMode = QuizMode.all_books
    book_id: int | None = None  # one_book mode
    lecture_id: int | None = None  # v2.21: scoped to a specific lecture's Books & lessons
    number: int = Field(1, ge=1)  # 1st, 2nd … session of this sitting
    status: QuizSessionStatus = QuizSessionStatus.preparing
    question_ids: list[int] = Field(default_factory=list, max_length=15)
    answered: int = Field(0, ge=0)
    correct: float = Field(0, ge=0)
    wrong_streak_limit: int | None = None  # 3 in survival mode
    timer: bool = False
    prepared_at: datetime | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    created_at: datetime


class ReviewCard(Schema):  # v2.0: FSRS state of one question for one student (A14)
    id: int
    user_id: int
    question_id: int
    asset_id: int | None = None
    state: CardState = CardState.new
    stability: float = Field(0, ge=0)
    difficulty: float = Field(0, ge=0, le=10)
    reps: int = Field(0, ge=0)
    lapses: int = Field(0, ge=0)
    due_at: datetime | None = None
    last_review_at: datetime | None = None


# --- v2.11: WP12 task link (A06), study time (A22), Daily / Weekly (A18), timetable import ---


class TaskLinkPick(Schema):  # v2.11: AI's pick for a task's Book (A06 check, A17)
    book_id: int | None = None  # None: none of the candidates
    asset_ids: list[int] = Field(default_factory=list, max_length=50)


def _aware(value: datetime) -> datetime:
    if value.tzinfo is None:
        raise ValueError("include a timezone")
    return value


class StudyTimeCreate(Schema):  # v2.11: POST /study-time, the focus timer stopped (A22)
    started_at: datetime
    ended_at: datetime
    session_id: int | None = None  # the mission it was run for
    book_id: int | None = None
    asset_id: int | None = None

    _tz = field_validator("started_at", "ended_at")(_aware)

    @model_validator(mode="after")
    def check_times(self) -> "StudyTimeCreate":
        if self.ended_at <= self.started_at:
            raise ValueError("ended_at must be after started_at")
        if (self.ended_at - self.started_at).total_seconds() > 12 * 3600:
            raise ValueError("a timer run is at most 12 hours")
        return self


class TimerStart(Schema):  # v2.11: POST /study-time/timer-start (R57 "chose X over Y")
    session_id: int


class StudyTimeDay(Schema):  # v2.11: GET /study-time, minutes of one local day (A22)
    on_date: date
    minutes: float = Field(ge=0)  # overlaps counted once
    measured_minutes: float = Field(ge=0)  # from the timer or answer times, not planned lengths
    confidence: float = Field(ge=0, le=1)  # measured / all (A22 confidence)
    by_course: dict[int, float] = {}  # course_id -> minutes (0 = no Course)


class DailyItem(Schema):  # v2.11: one line of the Daily panel's done / left lists
    kind: Literal["task", "mission"]
    id: int
    title: str
    done: bool


class DailyProgress(Schema):  # v2.11: GET /progress/daily (A18)
    on_date: date
    minutes: float = Field(ge=0)  # A22
    minutes_confidence: float = Field(ge=0, le=1)
    stars: float = Field(ge=0)
    label: "StarLabel"
    rest_day: bool = False
    streak: int = Field(ge=0)
    questions: int = Field(ge=0)  # answers recorded that day
    tests_done: int = Field(ge=0)
    assets_made: int = Field(ge=0)
    done: list[DailyItem] = []  # first one shown, the rest behind "detail"
    left: list[DailyItem] = []


class WeeklyProgress(Schema):  # v2.11: GET /progress/weekly (A18), the 7 dailies summed
    start: date  # Monday
    days: list[DailyProgress]
    minutes: float = Field(ge=0)
    stars: float = Field(ge=0)
    label: "StarLabel"
    questions: int = Field(ge=0)
    tests_done: int = Field(ge=0)
    assets_made: int = Field(ge=0)
    tasks_done: int = Field(ge=0)
    minutes_change: float | None = None  # against the week before; None without one
    stars_change: float | None = None
    weak_topics: list["TopicState"] = []  # the 3 weakest
    flagged_book_ids: list[int] = []  # Books with an asset that needs review
    keep_rate: float | None = Field(None, ge=0, le=1)  # missions done as planned


class HabitProfile(Schema):  # v2.11: GET /progress/habits (A18), last 28 days
    usual_start: time | None = None
    usual_end: time | None = None
    session_minutes: float | None = None  # average real length of a mission
    keep_rate: float | None = Field(None, ge=0, le=1)
    study_days: int = Field(0, ge=0)
    confidence: float = Field(0, ge=0, le=1)  # days with data / 28


class TimetableRow(Schema):  # v2.11: one class of the timetable (D18)
    weekday: int = Field(ge=0, le=6)  # 0 = Monday
    start: time
    end: time
    course: str = Field(min_length=1, max_length=140)  # "CSC10014 Computational Thinking"
    room: str | None = Field(None, max_length=120)

    @field_validator("room", mode="before")
    @classmethod
    def clean_room(cls, value: Any) -> Any:
        return _clean_optional_label(value)

    @model_validator(mode="after")
    def check_times(self) -> "TimetableRow":
        if self.end <= self.start:
            raise ValueError("end must be after start")
        return self


class TimetableImport(Schema):  # v2.11: POST /timetable, form rows or CSV text
    rows: list[TimetableRow] = Field(default_factory=list, max_length=200)
    csv: str | None = Field(None, max_length=100_000)  # weekday,start,end,course,room

    @model_validator(mode="after")
    def one_input(self) -> "TimetableImport":
        if bool(self.rows) == bool(self.csv and self.csv.strip()):
            raise ValueError("send either rows or csv")
        return self


class TimetableImportResult(Schema):  # v2.11
    slots: list[FreeSlot]  # the class slots created
    created_courses: list[Course]
    reused_courses: list[Course]
    skipped: int = Field(0, ge=0)  # rows already in the grid



# --- v2.12: WP13 organize (A02) ---


class OrganizeResult(Schema):  # v2.12: POST /books/{id}/organize (A02)
    board: BoardState
    added: list[AssetLink]  # the suggested arrows, added directly (`by` = algorithm)
    layout: Literal["layered", "force"]
    overlaps: int = Field(ge=0)
    crossings: int = Field(ge=0)
    confidence: float = Field(ge=0, le=1)  # 1 − (crossings + overlaps) / (arrows + assets)
    can_undo: bool = True


class OrganizeProposal(Schema):  # v2.12: AI's arrows in the A02 check (A17); never content
    arrows: list[AssetLinkCreate] = Field(default_factory=list, max_length=100)


class RelatedAsset(Schema):  # v2.12: GET /assets/{id}/related (A02)
    asset_id: int
    title: str
    score: float = Field(ge=0, le=1)


class GraphNode(Schema):  # v2.12: one asset in the Book's graph view (A02)
    asset_id: int
    title: str
    format: AssetFormat
    position: BoardPosition | None = None
    cluster_id: str | None = None
    key_terms: list[str] = []
    difficulty: float = Field(0.5, ge=0, le=1)


class BookGraph(Schema):  # v2.12: GET /books/{id}/graph (A02, Q4 Workplace)
    book_id: int
    nodes: list[GraphNode]
    links: list[AssetLink]
    clusters: list[BoardCluster] = []



# --- v2.13: WP14 Lecture module (A12) ---


class LectureCreate(Schema):  # v2.13: POST /lectures, from the Book button or the butler
    book_ids: list[int] = Field(min_length=1, max_length=10)  # Books of one Course
    title: str | None = Field(None, min_length=1, max_length=200)  # default: the first Book's name
    scope: LectureScope = LectureScope.personal
    use_ai: bool = True  # v2.26: False = list Book text cards without calling AI


class LectureUpdate(Schema):  # v2.13
    title: str | None = Field(None, min_length=1, max_length=200)
    schedule: bool | None = None  # the switch on the lecture page (R21c)

    _no_null = field_validator("title", "schedule")(_not_null)


class LectureUnitCreate(Schema):  # v2.26: POST /lectures/{id}/units
    title: str = Field(min_length=1, max_length=200)
    summary: str = Field("", max_length=500)


class LectureUnitUpdate(Schema):  # v2.26: PATCH /units/{id}
    title: str | None = Field(None, min_length=1, max_length=200)
    summary: str | None = Field(None, max_length=500)
    position: int | None = Field(None, ge=0)

    _no_null = field_validator("title", "summary", "position")(_not_null)


class LessonUpdate(Schema):  # v2.13 / v2.26: done/todo, rename, move between groups
    status: LectureLessonStatus | None = None
    unit_id: int | None = None
    position: int | None = Field(None, ge=0)
    title: str | None = Field(None, min_length=1, max_length=200)
    asset_ids: list[int] | None = None

    _no_null = field_validator("status", "unit_id", "position", "title")(_not_null)


class LessonAssetMove(Schema):  # v2.31: POST /lessons/{id}/move-asset
    asset_id: int
    target_lesson_id: int
    position: int | None = Field(None, ge=0)


class LectureUnitView(Schema):  # v2.13
    unit: LectureUnit
    lessons: list[LectureLesson]
    done: bool  # every lesson done; the unit quiz never blocks it
    needs_practice: bool = False  # no quiz or flash card asset: take the unit quiz


class LectureView(Schema):  # v2.13: GET /lectures/{id}
    lecture: Lecture
    units: list[LectureUnitView]
    gaps: list[str] = []  # concepts used but never explained (A12 step 4), not filled yet
    written_asset_ids: list[int] = []  # assets the lecture wrote for gaps (marked `lecture`)
    broken_arrows: int = Field(0, ge=0)  # prerequisite arrows broken to end a cycle


class ExplainRequest(Schema):  # v2.13: "I don't understand this spot" → AI column note
    asset_id: int
    selection: str = Field(min_length=1, max_length=2000)
    question: str = Field("", max_length=500)


class LessonExplainRequest(Schema):  # v2.20: highlight text in an AI-written lesson to ask/explain
    selection: str = Field(min_length=1, max_length=2000)
    question: str = Field("", max_length=500)


class LessonGenerateRequest(Schema):  # v2.20: POST /lessons/{id}/generate
    force: bool = False
    mode: Literal["rewrite", "supplement"] = "rewrite"


class LectureOutlineLesson(Schema):  # v2.20: AI outline output (internal, not returned by API)
    title: str = Field(min_length=1, max_length=200)
    objective: str = Field("", max_length=500)
    asset_ids: list[int] = []
    estimated_minutes: int = Field(15, ge=5, le=180)
    missing_concepts: list[str] = Field(default_factory=list, max_length=5)


class LectureOutlineUnit(Schema):  # v2.20: AI outline output (internal)
    title: str = Field(min_length=1, max_length=200)
    summary: str = Field("", max_length=500)
    lessons: list[LectureOutlineLesson] = Field(min_length=1)


class LectureOutline(Schema):  # v2.20: AI structured curriculum plan for a lecture (internal)
    title: str = Field("", max_length=200)
    units: list[LectureOutlineUnit] = Field(min_length=1)


class GuidedHintRequest(Schema):  # v2.13: guided solving on one question
    question_id: int
    step: int = Field(1, ge=1, le=3)  # 1 hint, 2 partial step, 3 full solution


class GuidedHint(Schema):  # v2.13
    question_id: int
    step: int = Field(ge=1, le=3)
    text: str
    final: bool  # step 3: the full solution
    by_ai: bool



# --- v2.14: WP15 Quiz game "Luyện liên tục" (A14) ---


class QuizStart(Schema):  # v2.14: POST /quiz
    mode: QuizMode = QuizMode.all_books
    book_id: int | None = None  # one_book mode
    lecture_id: int | None = None  # v2.21: restrict to one Lecture's Books and lesson content
    unit_id: int | None = None  # v2.22: restrict to one Unit's lessons and assets
    lesson_id: int | None = None  # v2.22: restrict to one Lesson's content and assets
    timer: bool = False  # per-question timer, off by default
    refresh: bool = False  # v2.21: ask AI for a fresh batch of questions
    reuse_cached: bool = False  # v2.22: redo existing cached questions without calling AI


class QuizGameDraft(Schema):  # v2.21: AI-authored Quiz Game question (internal, MC / TF only)
    type: Literal["multiple_choice", "true_false"]
    text: str = Field(min_length=8, max_length=600)
    options: list[str] = Field(min_length=2, max_length=4)
    correct_answer: str = Field(min_length=1, max_length=400)
    explanation: str = Field("", max_length=600)
    topic: str = Field("", max_length=120)
    asset_id: int | None = None


class QuizGameBatch(Schema):  # v2.21: AI batch of Quiz Game questions (internal)
    questions: list[QuizGameDraft] = Field(min_length=1, max_length=20)


class QuizQuestion(Schema):  # v2.14: a question while playing: NO answer, NO explanation
    id: int
    number: int = Field(ge=1)  # 1st … of this session
    total: int = Field(ge=1)
    type: QuestionType
    text: str
    options: list[str] = []
    asset_id: int | None = None
    book_id: int | None = None


class QuizSessionView(Schema):  # v2.14
    session: QuizSession
    question: QuizQuestion | None = None  # the next one; None when the session is not running
    ready_at: datetime | None = None  # a prepared session may start then (30 s after the last)
    next_session_id: int | None = None


class QuizAnswer(Schema):  # v2.14
    question_id: int
    answer: str = Field("", max_length=2000)
    certainty: Certainty | None = None
    time_ms: int | None = Field(None, ge=0)


class QuizFeedback(Schema):  # v2.14: right / wrong + the correct answer
    question_id: int
    credit: float = Field(ge=0, le=1)
    correct: bool
    correct_answer: str
    explanation: str = ""
    answered: int = Field(ge=0)
    total: int = Field(ge=0)
    finished: bool
    next_session_id: int | None = None


class QuizCourseResult(Schema):  # v2.14: one Course's part of a session
    course_id: int | None = None
    answered: int = Field(ge=0)
    correct: float = Field(ge=0)


class QuizSummary(Schema):  # v2.14: the card after a session
    session: QuizSession
    score: float = Field(ge=0, le=100)
    courses: list[QuizCourseResult] = []
    next_session_id: int | None = None


class QuizRecord(Schema):  # v2.14: GET /quiz/records, a quiz result under its Course
    session_id: int
    mode: QuizMode
    finished_at: datetime | None = None
    course_id: int | None = None
    answered: int = Field(ge=0)
    correct: float = Field(ge=0)
    score: float = Field(ge=0, le=100)


class QuizRecordItem(Schema):  # v2.14: one answered question in GET /quiz/records/{session_id}
    question_id: int
    type: str
    text: str
    options: list[str] = []
    student_answer: str = ""
    correct_answer: str = ""
    explanation: str = ""
    credit: float = Field(ge=0, le=1)
    right: bool
    course_id: int | None = None


class QuizRecordDetail(Schema):  # v2.14: GET /quiz/records/{session_id}
    session_id: int
    mode: QuizMode
    finished_at: datetime | None = None
    answered: int = Field(ge=0)
    correct: float = Field(ge=0)
    score: float = Field(ge=0, le=100)
    items: list[QuizRecordItem] = []



# --- v2.15: WP16 the butler (A20, seam S11) ---


class ButlerMessage(Schema):  # v2.15: POST /butler, one line typed in the global chat box
    text: str = Field(min_length=1, max_length=4000)
    conversation_id: int | None = None  # None = a new chat (the student chose "new")
    page: str | None = Field(None, max_length=60)  # where the box is open, e.g. "book:12"


class ButlerConfirm(Schema):  # v2.15: AI's reading of a reply to a plan (own words)
    decision: Literal["yes", "no", "change"]
    change: str = Field("", max_length=500)  # "ok but not on Sunday" → "not on Sunday"


class ButlerReply(Schema):  # v2.15
    kind: Literal["answer", "plan", "running", "done", "cancelled", "off", "clarify"]
    text: str
    conversation_id: int | None = None
    plan_id: str | None = None
    actions: list[ButlerAction] = []
    response: Response | None = None  # kind "answer": the chat's answer, with its sources


class ButlerTaskEdit(Schema):  # v2.15: catalogue "task.edit" arguments
    task_id: int
    patch: TaskUpdate


class ButlerSessionMove(Schema):  # v2.15: "session.move"
    session_id: int
    on_date: date
    start: time
    end: time


class ButlerSessionRef(Schema):  # v2.15: "session.skip"
    session_id: int


class ButlerPlanRefresh(Schema):  # v2.19: "plan.refresh" (replaces the chat's plan preview)
    reason: str = Field("asked in chat", max_length=200)


class ButlerTaskRef(Schema):  # v2.19: "task.delete"
    task_id: int


class ButlerRestDay(Schema):  # v2.15: "rest_day.add"
    on_date: date


class ButlerSuggestion(Schema):  # v2.15: GET /butler/suggestions, a small nudge at the right time
    kind: Literal["missions_left", "deadline_risk", "weak_before_exam", "book_untouched"]
    text: str
    task_id: int | None = None
    book_id: int | None = None
    asset_id: int | None = None


for _model in (StudyPlan, StudySession, Task, WorkItem, DailyProgress, WeeklyProgress):  # v2.0
    _model.model_rebuild()
