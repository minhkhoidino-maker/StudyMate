"""Chat actions on existing tasks and study sessions (CHT-02, ADR 0008).

Rules read the message first (`detect_intent`); the LLM is asked only when a message looks like
an action but no rule is sure. Code then finds the task or session and builds a confirm card.
Nothing is saved here: the card's button calls the normal planner API (AGENTS.md 6.9).
"""

import re
from datetime import date, datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.ai.llm import LLMClient, LLMError, load_prompt
from src.core.config import get_settings
from src.db import utcnow
from src.models.schemas import (
    ActionCard,
    ActionType,
    ChatActionOp,
    ChatTaskIntent,
    Priority,
    ScheduleDraft,
    SessionStatus,
    SessionUpdate,
    StudySession,
    Task,
    TaskStatus,
    TaskUpdate,
)
from src.models.tables import StudySessionRow, TaskRow, UserRow
from src.planner import quick_add, scheduler
from src.planner import service as planner
from src.retrieval.search import _fold

MAX_OPTIONS = 5  # options on a picker card


def _rx(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.IGNORECASE)


SESSION = r"(buổi(\s+học)?|session|study\s+session|lịch\s+học)"
# Order matters: the first op whose pattern matches wins.
OP_RULES: list[tuple[ChatActionOp, re.Pattern[str]]] = [
    (
        ChatActionOp.progress,
        _rx(
            r"(học|ôn)\s+(được\s+)?(bao\s+nhiêu|mấy\s+(giờ|tiếng))|tiến\s+độ|"
            r"how\s+(much|many\s+hours)\s+(did\s+i|have\s+i)\s+(study|studied)|"
            r"\bmy\s+progress\b|\bstreak\b|chuỗi\s+ngày"
        ),
    ),
    (
        ChatActionOp.session_skip,
        _rx(rf"\b(bỏ|hủy|huỷ|skip|cancel)\b.{{0,20}}\b{SESSION}"),
    ),
    (
        ChatActionOp.session_move,
        _rx(
            rf"\b(dời|lùi|chuyển|đổi|move|reschedule|push)\b.{{0,20}}\b{SESSION}|"
            rf"\b{SESSION}\b.{{0,30}}\b(sang|qua|to)\b"
        ),
    ),
    (
        ChatActionOp.task_delete,
        _rx(
            r"\b(xóa|xoá|delete|remove)\b.{0,15}\b(task|việc|deadline|bài\s+tập|lab|assignment|"
            r"báo\s+cáo|đồ\s+án|homework|project|report)\b"
        ),
    ),
    (
        ChatActionOp.task_deadline,
        _rx(
            r"\b(dời|lùi|gia\s+hạn|đổi|chuyển|move|change|extend|push)\b.{0,20}"
            r"\b(hạn(\s+nộp)?|deadline|due(\s+date)?)\b"
        ),
    ),
    (
        ChatActionOp.task_priority,
        _rx(
            r"\b(đặt|set|make|mark|đánh\s+dấu|đổi|change|chuyển)\b.{0,40}"
            r"\b(ưu\s+tiên|priority|gấp|quan\s+trọng|urgent|important)\b"
        ),
    ),
    (
        ChatActionOp.task_done,
        _rx(
            r"\b(xong\s+rồi|đã\s+xong|làm\s+xong|hoàn\s+thành|nộp\s+rồi|đã\s+nộp|"
            r"done\s+with|finished|completed|submitted|is\s+done|are\s+done)\b|"
            r"\b(mark|đánh\s+dấu)\b.{0,40}\b(done|xong)\b"
        ),
    ),
]
# Words that suggest an action when no rule is sure: then the LLM reads the message.
ACTION_HINT = _rx(
    r"\b(xong|done|dời|lùi|move|xóa|xoá|delete|bỏ|skip|hủy|huỷ|cancel|gia\s+hạn|extend|"
    r"ưu\s+tiên|priority|tiến\s+độ|progress|handed\s+in|turned\s+in)\b"
)
SPLIT_TARGET = _rx(r"\s(sang|qua|tới|đến|to|until|till)\s")
HIGH = _rx(r"\b(gấp|quan\s+trọng|cao|high|urgent|important)\b")
LOW = _rx(r"\b(thấp|không\s+gấp|low|optional)\b")
NORMAL = _rx(r"\b(bình\s+thường|normal|vừa)\b")
PART_OF_DAY = [  # (pattern, first minute, last minute) of a session start
    (_rx(r"\b(sáng|morning)\b"), 0, 12 * 60),
    (_rx(r"\b(chiều|afternoon)\b"), 12 * 60, 17 * 60),
    (_rx(r"\b(tối|đêm|evening|tonight|night)\b"), 17 * 60, 24 * 60),
]
# Words that never name a task; folded (no accents), compared after _fold.
STOP = {
    *"toi minh em ban cai bai viec task cua la da roi xong lam nop hoan thanh di nhe".split(),
    *"nha voi cho sang qua den hom nay mai ngay kia mot dat danh dau doi lui gia xoa bo".split(),
    *"huy uu tien gap quan trong cao thap binh thuong han deadline buoi hoc session".split(),
    *"the a an my i is are with done finished completed submitted mark set make move".split(),
    *"change extend push delete remove skip cancel to until till today tomorrow tonight".split(),
    *"priority urgent important high low normal due date please now this that it".split(),
}


def detect_op(text: str) -> ChatActionOp | None:
    """The action a message asks for, from rules only (CHT-02)."""
    return next((op for op, rx in OP_RULES if rx.search(text)), None)


def looks_like_action(text: str) -> bool:
    """True when a message has action words but no rule was sure (ask the LLM)."""
    return detect_op(text) is None and bool(ACTION_HINT.search(text))


def _split(text: str) -> tuple[str, str]:
    """'move lab 3 to Saturday' -> ('move lab 3', 'Saturday')."""
    parts = SPLIT_TARGET.split(f" {text} ", maxsplit=1)
    if len(parts) == 3:
        return parts[0].strip(), parts[2].strip()
    return text, ""


def detect_intent(text: str, now: datetime) -> ChatTaskIntent | None:
    """Read what a message asks to change, with rules only; None when no rule matches."""
    op = detect_op(text)
    if op is None:
        return None
    target, rest = _split(text)
    intent = ChatTaskIntent(op=op, target=target[:120])
    low_rest = rest.lower()
    if op == ChatActionOp.task_deadline:
        day = quick_add._find_date(low_rest or text.lower(), now.date())
        if day:
            clock = quick_add._find_time(low_rest or text.lower())
            intent.deadline = datetime.combine(day, clock, tzinfo=now.tzinfo)
    elif op == ChatActionOp.session_move and rest:
        intent.on_date = quick_add._find_date(low_rest, now.date())
    elif op == ChatActionOp.task_priority:
        if LOW.search(text):
            intent.priority = Priority.low
        elif NORMAL.search(text):
            intent.priority = Priority.normal
        elif HIGH.search(text):
            intent.priority = Priority.high
    return intent


def intent_with_llm(llm: LLMClient, text: str, now: datetime, lang: str) -> ChatTaskIntent | None:
    """Ask the LLM what an unclear message wants to change; None when it fails (R4)."""
    request = (
        f"now: {now.isoformat(timespec='minutes')} ({get_settings().APP_TIMEZONE})\n"
        f"reply language: {lang}\n<message>{text}</message>"
    )
    try:
        intent = llm.generate_json(load_prompt("chat_intent"), request, ChatTaskIntent)
    except LLMError:
        return None
    return intent if intent.op else None


# --- The AI reads the request first (CHT-02, ADR 0019) ---

# A clear request for a whole new plan keeps the plan preview; everything else is read by the AI.
PLAN_REQUEST = _rx(
    r"lập\s+kế\s+hoạch|xếp\s+lại\s+(lịch|kế\s+hoạch)|(lên|xếp)\s+(lịch|kế\s+hoạch)|"
    r"sắp\s+xếp\s+lại|làm\s+lại\s+(lịch|kế\s+hoạch)|"
    r"\bplan\s+(my|the|this)\s+(week|days?|studies|study)\b|\bschedule\s+my\s+(week|study)\b|"
    r"\bmake\s+(me\s+)?a\s+(study\s+)?plan\b|"
    r"\bre-?plan\b|\brearrange\s+my\s+(schedule|plan)\b|\b(create|generate)\s+a\s+plan\b"
)
SCHEDULE_EDIT_OPS = {
    ChatActionOp.task_done,
    ChatActionOp.task_deadline,
    ChatActionOp.task_priority,
    ChatActionOp.session_move,
    ChatActionOp.session_skip,
}
SESSION_OPS = {ChatActionOp.session_move, ChatActionOp.session_skip}
LIST_PAST_DAYS = 2  # sessions listed for the AI: two days ago ...
LIST_AHEAD_DAYS = 21  # ... to three weeks ahead
_WEEKDAY_EN = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def is_plan_request(text: str) -> bool:
    """True when the student plainly asks for a whole new plan (keeps the plan preview)."""
    return bool(PLAN_REQUEST.search(text))


def _listed_sessions(db: Session, user: UserRow, now: datetime) -> list[StudySessionRow]:
    """The current plan's sessions the AI may name: those in the list window."""
    plan = planner.current_plan_row(db, user)
    if plan is None:
        return []
    first = now.date() - timedelta(days=LIST_PAST_DAYS)
    last = now.date() + timedelta(days=LIST_AHEAD_DAYS)
    rows = _task_sessions(db, plan.id)
    return [s for s in rows if first <= s.on_date <= last]


def _task_sessions(db: Session, plan_id: int) -> list[StudySessionRow]:
    """Sessions of tasks; those of Books are changed on the Schedule page until the butler
    (v2 WP16) can name them."""
    return [s for s in planner._session_rows(db, plan_id) if s.task_id is not None]


def schedule_list(
    db: Session, user: UserRow, now: datetime
) -> tuple[str, list[TaskRow], list[StudySessionRow]]:
    """The numbered task and session list sent to the AI, and the rows it may name."""
    codes = _course_codes(db, user)
    all_tasks = planner.list_tasks(db, user)
    tasks = [t for t in all_tasks if t.status != TaskStatus.done.value]
    sessions = _listed_sessions(db, user, now)
    titles = {t.id: t.title for t in all_tasks}
    lines = ["Open tasks:"]
    for t in tasks:
        due = t.deadline.astimezone(now.tzinfo)
        lines.append(
            f"- T{t.id}: {t.title} | {codes.get(t.course_id, '-')} | "
            f"due {due:%Y-%m-%d} {_WEEKDAY_EN[due.weekday()]} {due:%H:%M} | {t.priority}"
        )
    if not tasks:
        lines.append("- none")
    lines.append("Study sessions:")
    for s in sessions:
        lines.append(
            f"- S{s.id}: {titles.get(s.task_id, '')} (T{s.task_id}) | {s.on_date:%Y-%m-%d} "
            f"{_WEEKDAY_EN[s.on_date.weekday()]} | {s.start:%H:%M}-{s.end:%H:%M} | {s.status}"
        )
    if not sessions:
        lines.append("- none")
    return "\n".join(lines), tasks, sessions


def read_schedule_edit(
    db: Session,
    user: UserRow,
    llm: LLMClient,
    text: str,
    now: datetime,
    lang: str,
    context: str = "",
) -> ChatTaskIntent | None:
    """Ask the AI which task or session a message changes; None when the AI is unavailable.

    Ids that are not in the student's own list are dropped; the caller then asks which item
    (never plans). `op` None: the message is not an edit of an existing item. `context` is the
    recent conversation as tagged data, so a follow-up ("vậy 21h nhé") keeps the item and day.
    """
    listing, tasks, sessions = schedule_list(db, user, now)
    recent = f"{context}\n" if context else ""
    request = (
        f"today: {now:%Y-%m-%d} {_WEEKDAY_EN[now.weekday()]} ({get_settings().APP_TIMEZONE}), "
        f"time zone offset {now:%z}\nreply language: {lang}\n{listing}\n"
        f"{recent}<message>{text}</message>"
    )
    try:
        intent = llm.generate_json(load_prompt("schedule_edit"), request, ChatTaskIntent)
    except LLMError:
        return None
    if intent.op is None:
        intent.question = None
        return intent
    task_ids = {t.id for t in tasks}
    session_by_id = {s.id: s for s in sessions}
    if intent.session_id not in session_by_id:
        intent.session_id = None
    if intent.session_id is not None:  # the session decides the task
        intent.task_id = session_by_id[intent.session_id].task_id
    if intent.task_id not in task_ids:
        known = intent.op == ChatActionOp.task_delete and any(
            t.id == intent.task_id for t in planner.list_tasks(db, user)
        )
        if not known:
            intent.task_id = None
    if intent.task_id is None and intent.target:  # no usable id: the words name one task or none
        pool = planner.list_tasks(db, user) if intent.op == ChatActionOp.task_delete else tasks
        named = match_tasks(intent.target, pool, _course_codes(db, user))
        if len(named) == 1:
            intent.task_id = named[0].id
    return intent


def check_session_move(
    db: Session, user: UserRow, row: StudySessionRow, day: date, start: time, now: datetime
) -> tuple[time, time] | str:
    """The new (start, end) of a moved session, or why it cannot move; writes nothing.

    The same checks as PATCH /sessions/{id}: not past, inside free time, no clash, before the
    task's deadline (SCH-09). A clash is refused here instead of pushing other sessions.
    """
    length = scheduler.minutes_between(row.start, row.end)
    end_minute = scheduler._tod(start) + length
    if end_minute >= 24 * 60:
        return "Session exceeds day bounds"
    end = time(end_minute // 60, end_minute % 60)
    if datetime.combine(day, start) < now.replace(tzinfo=None):
        return "Cannot move a session into the past"
    task = db.get(TaskRow, row.task_id)
    plan_rows = planner._session_rows(db, row.plan_id)
    others = [StudySession.model_validate(s) for s in plan_rows if s.id != row.id]
    moved = StudySession.model_validate(row).model_copy(
        update={"on_date": day, "start": start, "end": end}
    )
    reason = scheduler.check_move(
        moved, Task.model_validate(task), planner.planner_slots(db, user), others
    )
    return reason if reason else (start, end)


def _no_slot_reason(task: TaskRow | None, day: date, now: datetime) -> str:
    """Why no free time was found on `day`: the task's deadline comes first, or no free time."""
    if task is not None and task.deadline is not None:
        due = task.deadline.astimezone(now.tzinfo) if now.tzinfo else task.deadline
        if day >= due.date():
            return "After the task's deadline"
    return "No free time"


def drafts_from_intent(
    db: Session, user: UserRow, intent: ChatTaskIntent, now: datetime
) -> tuple[list[tuple[str, ScheduleDraft]], str | None]:
    """Turn a checked AI intent into drafts (label, draft), or a reason code when it cannot.

    Reasons: "which" (item unknown), "when" (no day), "deadline" (no future deadline),
    "priority", or "clash:<why>". Never writes (ADR 0019).
    """
    op = intent.op
    if op is None or op not in SCHEDULE_EDIT_OPS:
        return [], "which"
    tasks = {t.id: t for t in planner.list_tasks(db, user)}
    if op in SESSION_OPS:
        sessions = {s.id: s for s in _listed_sessions(db, user, now)}
        if intent.session_id is not None:
            rows = [sessions[intent.session_id]]
        elif intent.task_id is not None:
            rows = [s for s in sessions.values() if s.task_id == intent.task_id]
        else:
            rows = []
        now_naive = now.replace(tzinfo=None)
        rows = [
            s
            for s in rows
            if s.status == SessionStatus.planned.value
            and datetime.combine(s.on_date, s.end) > now_naive
        ]
        if not rows:
            return [], "which"
        drafts: list[tuple[str, ScheduleDraft]] = []
        clash = ""
        for row in rows[:MAX_OPTIONS]:
            title = tasks[row.task_id].title if row.task_id in tasks else ""
            label = session_label(row, title)
            if op == ChatActionOp.session_skip:
                draft = ScheduleDraft(
                    op=op, task_id=row.task_id, session_id=row.id, title=title[:120]
                )
            else:
                if intent.on_date is None:
                    return [], "when"
                if intent.start is not None:
                    found = check_session_move(db, user, row, intent.on_date, intent.start, now)
                else:
                    found = propose_slot(db, user, row, intent.on_date, now) or _no_slot_reason(
                        tasks.get(row.task_id), intent.on_date, now
                    )
                if isinstance(found, str):
                    clash = found
                    continue
                patch = SessionUpdate(on_date=intent.on_date, start=found[0], end=found[1])
                draft = ScheduleDraft(
                    op=op,
                    task_id=row.task_id,
                    session_id=row.id,
                    title=title[:120],
                    session_patch=patch,
                )
            drafts.append((label, draft))
        return (drafts, None) if drafts else ([], f"clash:{clash}")
    task = tasks.get(intent.task_id) if intent.task_id is not None else None
    if task is None or task.status == TaskStatus.done.value:
        return [], "which"
    if op == ChatActionOp.task_done:
        task_patch = TaskUpdate(status=TaskStatus.done)
    elif op == ChatActionOp.task_deadline:
        if intent.deadline is None or intent.deadline <= utcnow():
            return [], "deadline"
        task_patch = TaskUpdate(deadline=intent.deadline)
    else:
        if intent.priority is None:
            return [], "priority"
        task_patch = TaskUpdate(priority=intent.priority)
    draft = ScheduleDraft(op=op, task_id=task.id, title=task.title[:120], task_patch=task_patch)
    return [(task.title, draft)], None


def draft_card(draft: ScheduleDraft) -> ActionCard:
    """The `schedule_draft` card; the page shows it as a draft, Save writes it."""
    payload = draft.model_dump(mode="json", exclude_none=True)
    return ActionCard(type=ActionType.schedule_draft, payload=payload)


# --- Finding the task or session ---


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"\w+", _fold(text)) if w not in STOP}


def match_tasks(target: str, tasks: list[TaskRow], codes: dict[int, str]) -> list[TaskRow]:
    """Tasks whose title (and course code) share the most words with the target; ties kept."""
    wanted = _words(target)
    if not wanted:
        return []
    scored = []
    for task in tasks:
        have = _words(f"{task.title} {codes.get(task.course_id, '')}")
        scored.append((len(wanted & have), task))
    best = max((n for n, _ in scored), default=0)
    return [t for n, t in scored if n == best and n > 0]


def _course_codes(db: Session, user: UserRow) -> dict[int, str]:
    from src.models.tables import CourseRow

    rows = db.scalars(select(CourseRow).where(CourseRow.user_id == user.id))
    return {c.id: c.code for c in rows}


def _part_of_day(text: str) -> tuple[int, int] | None:
    return next(((a, b) for rx, a, b in PART_OF_DAY if rx.search(text)), None)


def find_sessions(db: Session, user: UserRow, target: str, now: datetime) -> list[StudySessionRow]:
    """Upcoming planned sessions named by the target: its day, part of day, or task."""
    plan = planner.current_plan_row(db, user)
    if plan is None:
        return []
    now_naive = now.replace(tzinfo=None)
    rows = [
        s
        for s in _task_sessions(db, plan.id)
        if s.status == SessionStatus.planned.value
        and datetime.combine(s.on_date, s.end) > now_naive
    ]
    low = target.lower()
    day = quick_add._find_date(low, now.date())
    if day:
        rows = [s for s in rows if s.on_date == day]
    if span := _part_of_day(low):
        rows = [s for s in rows if span[0] <= scheduler._tod(s.start) < span[1]]
    tasks = {t.id: t for t in planner.list_tasks(db, user)}
    named = match_tasks(target, list(tasks.values()), _course_codes(db, user))
    if named:
        ids = {t.id for t in named}
        rows = [s for s in rows if s.task_id in ids] or rows
    if not day and not span and not named:
        rows = rows[:1]  # "move my session": the next one
    return rows


def propose_slot(
    db: Session, user: UserRow, row: StudySessionRow, day: date, now: datetime
) -> tuple[time, time] | None:
    """Same time on the new day if it fits, else the first free start of the same length."""
    task = db.get(TaskRow, row.task_id)
    plan_rows = planner._session_rows(db, row.plan_id)
    others = [StudySession.model_validate(s) for s in plan_rows if s.id != row.id]
    slots = planner.planner_slots(db, user)  # the same free time the planner uses (BUG-05)
    length = scheduler.minutes_between(row.start, row.end)
    first = scheduler._tod(row.start)
    starts = [first] + [m for m in range(0, 24 * 60 - length + 1, 15) if m != first]
    for minute in starts:
        start = time(minute // 60, minute % 60)
        end_minute = minute + length
        if end_minute >= 24 * 60:
            continue
        end = time(end_minute // 60, end_minute % 60)
        if datetime.combine(day, start) < now.replace(tzinfo=None):
            continue
        moved = StudySession.model_validate(row).model_copy(
            update={"on_date": day, "start": start, "end": end}
        )
        if scheduler.check_move(moved, Task.model_validate(task), slots, others) is None:
            return start, end
    return None


# --- Cards ---


def _task_json(task: TaskRow) -> dict:
    return Task.model_validate(task).model_dump(mode="json")


def task_label(task: TaskRow, codes: dict[int, str]) -> str:
    """'CSC10014 · Lab 3 · 2026-11-27' for picker buttons (language neutral)."""
    code = codes.get(task.course_id, "")
    when = task.deadline.astimezone(planner.local_now().tzinfo).date().isoformat()
    return " · ".join(p for p in (code, task.title, when) if p)


def session_label(row: StudySessionRow, title: str) -> str:
    """'2026-11-20 19:00–20:00 · Lab 3' for picker buttons."""
    return f"{row.on_date.isoformat()} {row.start:%H:%M}–{row.end:%H:%M} · {title}"


def task_card(intent: ChatTaskIntent, task: TaskRow, db: Session) -> ActionCard:
    """Confirm card for one task: update (done / deadline / priority) or delete."""
    if intent.op == ChatActionOp.task_delete:
        plan = planner.current_plan_row(db, db.get(UserRow, task.user_id))
        rows = planner._session_rows(db, plan.id) if plan else []  # current plan only (BUG-14)
        future = [
            s
            for s in rows
            if s.task_id == task.id
            and s.status == SessionStatus.planned.value
            and s.on_date >= planner.local_now().date()
        ]
        payload = {"task": _task_json(task), "sessions": len(future)}
        return ActionCard(type=ActionType.task_delete, payload=payload)
    if intent.op == ChatActionOp.task_done:
        changes: dict = {"status": TaskStatus.done.value}
    elif intent.op == ChatActionOp.task_deadline:
        changes = {"deadline": intent.deadline.isoformat() if intent.deadline else None}
    else:
        changes = {"priority": intent.priority.value if intent.priority else None}
    payload = {"op": intent.op.value, "task": _task_json(task), "changes": changes}
    return ActionCard(type=ActionType.task_update, payload=payload)


def session_card(
    intent: ChatTaskIntent, row: StudySessionRow, title: str, db: Session, user: UserRow
) -> ActionCard:
    """Confirm card to move or skip one session; a move carries a proposed free time."""
    now = planner.local_now()
    payload: dict = {
        "op": intent.op.value,
        "session": StudySession.model_validate(row).model_dump(mode="json"),
        "task_title": title,
        "move": None,
    }
    if intent.op == ChatActionOp.session_move:
        day = intent.on_date or (row.on_date + timedelta(days=1))
        slot = propose_slot(db, user, row, day, now)
        payload["move"] = {
            "on_date": day.isoformat(),
            "start": slot[0].strftime("%H:%M") if slot else None,
            "end": slot[1].strftime("%H:%M") if slot else None,
        }
    return ActionCard(type=ActionType.session_change, payload=payload)


def pick_card(op: ChatActionOp, options: list[tuple[str, ActionCard]]) -> ActionCard:
    """Several tasks or sessions match: one button each, the chosen card shows next."""
    payload = {
        "op": op.value,
        "options": [
            {"label": label, "card": card.model_dump(mode="json")}
            for label, card in options[:MAX_OPTIONS]
        ],
    }
    return ActionCard(type=ActionType.task_pick, payload=payload)
