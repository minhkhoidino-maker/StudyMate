"""Teaching protocols: which card runs, with what urgency, and the card text the model sees
(CHT-14, CHT-17, CHT-18). Owner: lead. Design: docs/agents/agent1/protocols/00-framework.md.

A card is a short Markdown prompt in src/ai/prompts/protocols/. Code picks it
(`select_protocol`), code computes the urgency (`compute_urgency`, from the planner; the AI may
only give an effort estimate as an input) and `render_card` keeps only the student's level block
and the current turn block, so a free model reads 250-650 tokens instead of one giant script.

Not wired into pipeline.py / handlers.py yet: that comes after Agent 3's integration of the
bug-fix branches. Everything here is pure or reads only the student's own rows.
"""

import re
from collections.abc import Iterable
from datetime import datetime, timedelta, tzinfo

from sqlalchemy.orm import Session

from src.ai.llm import load_prompt
from src.models.schemas import (
    EffortEstimate,
    FreeSlot,
    Integrity,
    LearnerLevel,
    LessonKind,
    Priority,
    ProtocolCard,
    ProtocolChoice,
    Request,
    RiskLevel,
    Route,
    StudyPreferences,
    Task,
    TaskStatus,
    Urgency,
    UrgencyLevel,
    UrgencySource,
    UrgencyWindow,
)
from src.models.tables import UserRow
from src.orchestrator.rules import SUPPORT_REASON, asks_to_be_taught
from src.planner import chat_actions, quick_add, scheduler
from src.safeguards.policy import WEB_GRADED_PATTERNS

# --- Cards --------------------------------------------------------------------------------------

CARD_DIR = "protocols"
RULES_CARD = "_rules"
_LEVEL_BLOCK = re.compile(r"<!-- level: (\w+) -->\n?(.*?)<!-- /level -->\n?", re.S)
_TURN_BLOCK = re.compile(r"<!-- turn: (\w+) -->\n?(.*?)<!-- /turn -->\n?", re.S)
_COMMENT = re.compile(r"<!--.*?-->\n?", re.S)
_HEADER = re.compile(r"<!-- card: (?P<name>\w+)(?P<rest>[^>]*)-->")


def card_meta(name: str) -> dict[str, str]:
    """The header comment of a card: name, version, tier, output, check (for people and code)."""
    match = _HEADER.search(load_prompt(f"{CARD_DIR}/{name}"))
    if match is None:
        raise ValueError(f"card {name} has no header comment")
    meta = {"name": match["name"]}
    for part in match["rest"].split("·"):
        words = part.split(maxsplit=1)
        if len(words) == 2:
            meta[words[0]] = words[1].strip()
    return meta


def card_turns(name: str) -> list[str]:
    """The turn types a multi-turn card defines ([] for a one-shot card)."""
    return _TURN_BLOCK_NAMES.findall(load_prompt(f"{CARD_DIR}/{name}"))


_TURN_BLOCK_NAMES = re.compile(r"<!-- turn: (\w+) -->")


def render_card(
    name: str, level: LearnerLevel | None = None, turn: str | None = None, rules: bool = True
) -> str:
    """The card text the model sees (framework section 2): the body, only the student's level
    block (university until a level is known), only the current turn block, no comments, and the
    shared rules once. A multi-turn card needs `turn`; an unknown turn is an error."""
    text = load_prompt(f"{CARD_DIR}/{name}")
    wanted = (level or LearnerLevel.university).value
    text = _LEVEL_BLOCK.sub(lambda m: m[2] if m[1] == wanted else "", text)
    turns = _TURN_BLOCK_NAMES.findall(text)
    if turns and turn not in turns:
        raise ValueError(f"card {name} needs one of the turns {turns}, got {turn!r}")
    if not turns and turn is not None:
        raise ValueError(f"card {name} has no turn blocks")
    text = _TURN_BLOCK.sub(lambda m: m[2] if m[1] == turn else "", text)
    text = _COMMENT.sub("", text)
    if rules:
        text = f"{text.rstrip()}\n\n{_COMMENT.sub('', load_prompt(f'{CARD_DIR}/{RULES_CARD}'))}"
    return re.sub(r"\n{3,}", "\n\n", text).strip() + "\n"


# --- Urgency (framework section 4): computed by code, never by the AI ----------------------------

NEAR_HOURS = 36  # "tomorrow" whatever the time of day
LAST_HOURS = 3  # "the next 2 hours" plus a margin
RED_NEAR_HOURS = 72  # an impossible deadline within 3 days is near too
FAR_MAX_DAYS = scheduler.HORIZON_DAYS  # 14, the planner's horizon
LAST_MINUTES_MARGIN = 30  # the last half hour before a deadline is not study time
MIN_EFFORT_CONFIDENCE = 0.5  # an AI effort estimate below this is ignored

DEADLINE_WORDS = re.compile(
    r"\b(thi|kiểm tra|nộp|hạn|deadline|due|exam|test|quiz|midterm|final|giữa kỳ|cuối kỳ)\b",
    re.IGNORECASE,
)
_TASK_CONTEXT = re.compile(r"^task:(\d+)$")


def stated_deadline(text: str, now: datetime) -> datetime | None:
    """A deadline the student wrote ("mai 8h thi giữa kỳ"), only when deadline words are present,
    read with the quick-add date parser (DSH-05)."""
    if not DEADLINE_WORDS.search(text):
        return None
    return quick_add.parse_fields(text, now)["deadline"]


def linked_task(
    text: str,
    tasks: Iterable[Task],
    now: datetime,
    page_context: str | None = None,
    attached_course_ids: Iterable[int] = (),
    codes: dict[int, str] | None = None,
) -> Task | None:
    """The one open task this request is about, or None (never a guess between several)."""
    open_tasks = [t for t in tasks if t.status != TaskStatus.done and t.deadline > now]
    match = _TASK_CONTEXT.match(page_context or "")
    if match:
        return next((t for t in open_tasks if t.id == int(match[1])), None)
    matches = chat_actions.match_tasks(text, open_tasks, codes or {})  # type: ignore[arg-type]
    if len(matches) == 1:
        return matches[0]
    if matches:
        return None
    courses = set(attached_course_ids)
    horizon = now + timedelta(days=FAR_MAX_DAYS)
    by_course = [t for t in open_tasks if t.course_id in courses and t.deadline <= horizon]
    return min(by_course, key=lambda t: (t.deadline, t.id)) if by_course else None


def compute_urgency(
    text: str,
    now: datetime,
    tasks: Iterable[Task] = (),
    slots: list[FreeSlot] | None = None,
    prefs: StudyPreferences | None = None,
    page_context: str | None = None,
    attached_course_ids: Iterable[int] = (),
    codes: dict[int, str] | None = None,
    effort: EffortEstimate | None = None,
    tz: tzinfo | None = None,
) -> Urgency:
    """The urgency of a request from the student's own tasks and free time (pure).

    near/hours: ≤ LAST_HOURS; near/day: ≤ NEAR_HOURS or due by the end of tomorrow (the lead's
    "tomorrow"; a stated "mai thi" parses to 23:59, which can be 39 h away), or a red deadline
    ≤ RED_NEAR_HOURS;
    far: a task that is not optional or low priority, within FAR_MAX_DAYS; else none.
    `effort` (an AI estimate) is used as the work left only for a stated deadline with no task,
    and only when its confidence is at least MIN_EFFORT_CONFIDENCE.
    """
    task = linked_task(text, tasks, now, page_context, attached_course_ids, codes)
    deadline = task.deadline if task else stated_deadline(text, now)
    if deadline is None or deadline <= now:
        return Urgency()
    hours = (deadline - now).total_seconds() / 3600
    free = scheduler.free_hours_before(now, deadline, slots, tz, prefs) if slots else None
    hours_left: float | None = None
    from_ai = False
    if task is not None:
        hours_left = max(task.est_hours - task.hours_done, 0)
    elif effort is not None and effort.confidence >= MIN_EFFORT_CONFIDENCE:
        hours_left, from_ai = round(effort.minutes / 60, 2), True
    risk = (
        scheduler.risk_level(hours_left, free)
        if hours_left is not None and free is not None
        else None
    )
    zone = tz or now.tzinfo
    by_tomorrow = (
        deadline.astimezone(zone).date() <= (now.astimezone(zone) + timedelta(days=1)).date()
    )
    if hours <= LAST_HOURS:
        level, window = UrgencyLevel.near, UrgencyWindow.hours
    elif hours <= NEAR_HOURS or by_tomorrow or (risk == RiskLevel.red and hours <= RED_NEAR_HOURS):
        level, window = UrgencyLevel.near, UrgencyWindow.day
    elif (
        task is not None
        and not task.optional
        and task.priority != Priority.low
        and hours <= FAR_MAX_DAYS * 24
    ):
        level, window = UrgencyLevel.far, None
    else:
        level, window = UrgencyLevel.none, None
    minutes = None
    if level == UrgencyLevel.near:
        until = max(0, round(hours * 60) - LAST_MINUTES_MARGIN)
        minutes = until if free is None else min(until, round(free * 60))
        if window == UrgencyWindow.day and free is not None:
            minutes = round(free * 60)
    return Urgency(
        level=level,
        window=window,
        source=UrgencySource.task if task else UrgencySource.stated,
        task_id=task.id if task else None,
        deadline=deadline,
        hours_to_deadline=round(hours, 2),
        hours_left=hours_left,
        free_hours=free,
        risk=risk,
        minutes_available=minutes,
        effort_from_ai=from_ai,
    )


def urgency_line(urgency: Urgency, task_title: str = "") -> str:
    """The one data line the cards read, e.g. "Urgency (from code): near, hours, 110 minutes
    left, task "OOP Lab 3", 3.0 h of work left, risk red"."""
    if urgency.level == UrgencyLevel.none:
        return "Urgency (from code): none"
    parts = [urgency.level.value]
    if urgency.window:
        parts.append(urgency.window.value)
    if urgency.minutes_available is not None:
        parts.append(f"{urgency.minutes_available} minutes left")
    if task_title:
        parts.append(f'task "{task_title}"')
    if urgency.hours_left is not None:
        estimated = ", estimated" if urgency.effort_from_ai else ""
        parts.append(f"{urgency.hours_left:g} h of work left{estimated}")
    if urgency.risk:
        parts.append(f"risk {urgency.risk.value}")
    return "Urgency (from code): " + ", ".join(parts)


def urgency_for(
    db: Session, user: UserRow, request: Request, now: datetime | None = None
) -> Urgency:
    """compute_urgency with the student's own tasks, free time, preferences and course codes."""
    from src.models.tables import StoredFileRow
    from src.planner import service as planner

    now = now or planner.local_now()
    tasks = [Task.model_validate(t) for t in planner.list_tasks(db, user)]
    courses = {
        row.course_id
        for file_id in request.attached_file_ids
        if (row := db.get(StoredFileRow, file_id)) is not None
        and row.user_id == user.id
        and row.course_id is not None
    }
    return compute_urgency(
        request.text,
        now,
        tasks,
        planner.planner_slots(db, user),
        planner._prefs(db, user),
        request.page_context,
        courses,
        chat_actions._course_codes(db, user),
        tz=now.tzinfo,
    )


# --- Which card runs (framework section 5) -----------------------------------------------------

DEFINE_WORDS = re.compile(
    r"(là gì|nghĩa là gì|định nghĩa|\bwhat (is|are)\b|\bdefine\b|\bmeaning of\b)", re.IGNORECASE
)
LESSON_WORDS = re.compile(
    r"(\b(học|dạy|giảng|đi qua|ôn lại)\s+(\w+\s+){0,2}(file|bài giảng|slide|chương|phần|tài liệu)|"
    r"\bwalk me through\b|\bteach me (the|this) (lecture|chapter|file|slides)\b)",
    re.IGNORECASE,
)
REVIEW_WORDS = re.compile(
    r"(\bôn\b|ôn tập|ôn thi|học bài|\breview\b|\brevise\b|\bcram\b|\bprepare for\b)", re.IGNORECASE
)
PROBLEM_WORDS = re.compile(
    r"((làm sao|cách)\s+(để\s+)?(xây dựng|viết|làm|cài đặt|tạo|giải|thiết kế)|"
    r"(xây dựng|cài đặt|thiết kế)\s+(một\s+)?(module|chương trình|hàm|app|ứng dụng|hệ thống)|"
    r"giải\s+(bài|phương trình|hệ)|"
    r"\bhow (do|can|should) i (build|make|write|implement|solve|design)\b|"
    r"\b(implement|build|design)\s+(a|an|the)\s+\w+)",
    re.IGNORECASE,
)
CODE_OR_IMAGE_KINDS = {"code", "image_ocr", "figure", "image"}
# A pasted, numbered exercise with its points ("Bài 1 (2 điểm): ...", "Question 2 [10 marks]") is
# a problem to solve: it goes to guided_solve as graded work, not to the planner on "hạn nộp" or
# to an "out of scope" decline (2026-11-29 Claude test, F5)
EXERCISE_WITH_POINTS = re.compile(
    r"(\b(bài|câu)\s*\d+\s*\(\s*\d+([.,]\d+)?\s*(điểm|đ)\s*\)|"
    r"\bquestion\s*\d+\s*\[\s*\d+\s*marks?\s*\])",
    re.IGNORECASE,
)


def is_problem_request(text: str, attached_kinds: Iterable[str] = ()) -> bool:
    """A request to build or solve something (type 3): problem words, a pasted exercise with its
    points, two or more files with a code or image file among them, or one code file with a
    question."""
    kinds = list(attached_kinds)
    if PROBLEM_WORDS.search(text) or EXERCISE_WITH_POINTS.search(text):
        return True
    if len(kinds) >= 2 and CODE_OR_IMAGE_KINDS & set(kinds):
        return True
    return kinds == ["code"] and "?" in text


def definition_mode(text: str) -> str:
    """'definition' for "X là gì?" / "what is X", else 'question' (general_question)."""
    return "definition" if DEFINE_WORDS.search(text) else "question"


def select_protocol(
    *,
    route: Route,
    text: str,
    reason: str = "",
    attached: bool = False,
    files_named: bool = False,
    guided: bool = False,
    active_lesson: LessonKind | None = None,
    urgency: Urgency | None = None,
    level: LearnerLevel | None = None,
    planner_missing_slots: bool = False,
    attached_kinds: Iterable[str] = (),
) -> ProtocolChoice | None:
    """The card for a request that the router has already routed, or None for today's path
    (decline, crisis text, date answers, small talk, quizzes, exams, web, one question about a
    file, guided tutoring without files). Injection, crisis and cheating are handled before this
    by pipeline.route_request and never reach a card."""
    urgency = urgency or Urgency()
    level = level or LearnerLevel.university

    def choose(card: ProtocolCard, why: str) -> ProtocolChoice:
        return ProtocolChoice(card=card, level=level, urgency=urgency, reason=why)

    near = urgency.level == UrgencyLevel.near
    if route == Route.general:
        if reason == SUPPORT_REASON:
            return choose(ProtocolCard.support_stressed, "stressed, no study request")
        return None
    if route == Route.planner:
        if planner_missing_slots:
            return choose(ProtocolCard.schedule_interview, "planner needs more details")
        return None
    if route not in (Route.explain, Route.retrieval, Route.fallback):
        return None
    if active_lesson is not None:
        if active_lesson == LessonKind.solve:
            return choose(ProtocolCard.guided_solve, "solve session in progress")
        if near or active_lesson == LessonKind.cram:
            return choose(ProtocolCard.cram_review, "lesson continues, deadline near")
        return choose(ProtocolCard.file_lesson, "lesson in progress")
    if is_problem_request(text, attached_kinds):
        return choose(ProtocolCard.guided_solve, "problem to solve")
    files = attached or files_named
    lesson_request = guided or asks_to_be_taught(text) or bool(LESSON_WORDS.search(text))
    if files and lesson_request:
        if near:
            return choose(ProtocolCard.cram_review, "lesson asked, deadline near")
        return choose(ProtocolCard.file_lesson, "learn a file")
    if near and REVIEW_WORDS.search(text):
        return choose(ProtocolCard.cram_review, "review asked, deadline near")
    if route == Route.retrieval or files or guided:
        return None  # answer_with_sources.md, or guided_tutor.md without files
    return choose(ProtocolCard.general_question, f"study question ({definition_mode(text)})")


# --- Integrity for guided solving (CHT-18): code signals, then ask the student ------------------

_PASTED_EXERCISE = re.compile(
    r"(\b(bài|câu)\s*\d+\s*\(\s*\d+([.,]\d+)?\s*(điểm|đ)\s*\)|"
    r"\bquestion\s*\d+\s*\[\s*\d+\s*marks?\s*\]|"
    r"\b(đề bài|yêu cầu nộp|hạn nộp|submission)\b)",
    re.IGNORECASE,
)
_EXERCISE_HEADING = re.compile(r"(?m)^\s*(bài|câu|exercise|question)\s*\d+", re.IGNORECASE)
_GRADED_CONTEXT = re.compile(r"\b(nộp|deadline|điểm|chấm|submit|due|marks?)\b", re.IGNORECASE)
_QUIZ_SECTION = re.compile(r"\b(quiz|trắc nghiệm|kiểm tra|thang điểm|marks?)\b", re.IGNORECASE)
PRACTICE_WORDS = re.compile(
    r"(tự luyện|luyện tập|ví dụ trong bài giảng|\bpractice\b|\bfor revision\b)", re.IGNORECASE
)


def graded_signals(text: str, file_texts: Iterable[str] = (), task_matches: bool = False) -> bool:
    """Signals of graded work: a pasted assignment question, a problem-set file (≥ 3 exercises
    and a quiz or marks section), graded-work words with a submission word, or an open task
    whose title matches the problem."""
    if task_matches or _PASTED_EXERCISE.search(text):
        return True
    if any(p.search(text) for p in WEB_GRADED_PATTERNS) and _GRADED_CONTEXT.search(text):
        return True
    for body in file_texts:
        if len(_EXERCISE_HEADING.findall(body)) >= 3 and _QUIZ_SECTION.search(body):
            return True
    return False


def integrity_from_signals(
    text: str, file_texts: Iterable[str] = (), task_matches: bool = False
) -> Integrity:
    """graded on graded signals; practice on practice words; else unknown, and the card asks
    the student "answer now or learn?" before planning (lead's decision, CHT-18)."""
    if graded_signals(text, file_texts, task_matches):
        return Integrity.graded
    if PRACTICE_WORDS.search(text):
        return Integrity.practice
    return Integrity.unknown


def reveal_allowed(
    integrity: Integrity, wants_answer_now: bool, attempts: int, asked: bool
) -> bool:
    """A sub-goal's full answer: never for graded work; for practice when the student chose
    "answer now", tried twice, or asked for it (guided_tutor.md rule 4, CHT-18)."""
    if integrity == Integrity.graded:
        return False
    if integrity == Integrity.unknown and not wants_answer_now:
        return False
    return wants_answer_now or attempts >= 2 or asked
