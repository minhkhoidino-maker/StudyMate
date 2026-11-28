"""Rule-based parsing of a task sentence (DSH-05, CHT-02 fallback when the AI is unavailable)."""

import re
from datetime import date, datetime, time, timedelta

from src.models.schemas import Priority, TaskType

END_OF_DAY = time(23, 59)
WEEKDAYS = {  # pattern -> weekday (Monday = 0)
    r"monday|mon": 0,
    r"tuesday|tue|tues": 1,
    r"wednesday|wed": 2,
    r"thursday|thu|thurs": 3,
    r"friday|fri": 4,
    r"saturday|sat": 5,
    r"sunday|sun": 6,
    r"thứ\s*(2|hai)|t2": 0,
    r"thứ\s*(3|ba)|t3": 1,
    r"thứ\s*(4|tư)|t4": 2,
    r"thứ\s*(5|năm)|t5": 3,
    r"thứ\s*(6|sáu)|t6": 4,
    r"thứ\s*(7|bảy)|t7": 5,
    r"chủ\s*nhật|cn": 6,
}
RELATIVE = [  # (pattern, days from today); longer phrases first
    (r"day after tomorrow|ngày kia|ngày mốt", 2),
    (r"today|tonight|hôm nay|tối nay", 0),
    (r"tomorrow|ngày mai|mai", 1),
]
NEXT_WEEK = r"next week|tuần sau|tuần tới"
TYPE_WORDS = [  # first match wins
    (TaskType.exam, r"exam|midterm|final|thi|giữa\s*kỳ|cuối\s*kỳ"),
    (TaskType.quiz, r"quiz|kiểm\s*tra"),
    (TaskType.lab, r"lab|thực\s*hành"),
    (TaskType.assignment, r"assignment|homework|project|report|bài\s*tập|đồ\s*án|báo\s*cáo"),
    (TaskType.self_study, r"study|review|revise|ôn|học"),
]
HIGH_WORDS = r"urgent|important|asap|gấp|quan\s*trọng"
LOW_WORDS = r"optional|không\s*gấp|low\s*priority|tùy\s*chọn"


def _has(pattern: str, low: str) -> re.Match[str] | None:
    return re.search(rf"(?<!\w)(?:{pattern})(?!\w)", low)


def _safe_date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _find_date(low: str, today: date) -> date | None:
    if m := re.search(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b", low):
        return _safe_date(int(m[1]), int(m[2]), int(m[3]))
    if m := re.search(r"(?<![\d:])(\d{1,2})[/-](\d{1,2})(?:[/-](\d{4}))?(?![\d:])", low):
        day, month = int(m[1]), int(m[2])
        found = _safe_date(int(m[3]) if m[3] else today.year, month, day)
        if found and not m[3] and found < today:
            found = _safe_date(today.year + 1, month, day)
        return found
    if m := re.search(r"\bin (\d{1,3}) days?\b|\b(\d{1,3}) ngày (nữa|tới)\b", low):
        return today + timedelta(days=int(m[1] or m[2]))
    for pattern, days in RELATIVE:
        if _has(pattern, low):
            return today + timedelta(days=days)
    next_week = bool(_has(NEXT_WEEK, low))
    for pattern, weekday in WEEKDAYS.items():
        if _has(pattern, low):
            if next_week:  # that weekday in the next calendar week (Monday-start) (E2E-07)
                return today - timedelta(days=today.weekday()) + timedelta(days=7 + weekday)
            ahead = (weekday - today.weekday() - 1) % 7 + 1  # strictly after today
            return today + timedelta(days=ahead)
    if next_week:
        return today + timedelta(days=7)
    return None


def _find_time(low: str) -> time:
    if m := re.search(r"\b(\d{1,2})[:h](\d{2})\b", low):
        if int(m[1]) <= 23 and int(m[2]) <= 59:
            return time(int(m[1]), int(m[2]))
    if m := re.search(r"\b(\d{1,2})\s*(am|pm)\b", low):
        hour = int(m[1]) % 12 + (12 if m[2] == "pm" else 0)
        if hour <= 23:
            return time(hour, 0)
    return END_OF_DAY


def _find_hours(low: str) -> float | None:
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:h|hours?|hrs?|giờ|tiếng)(?![\w\d])", low)
    if not m:
        return None
    value = float(m[1].replace(",", "."))
    return value if 0.5 <= value <= 100 else None


# Where the "when / how long" part of a sentence starts: the title is the text before it.
_TITLE_END = re.compile(
    r"(?<!\w)(?:due|deadline|by|before|hạn(?:\s*nộp)?|trước|nộp vào|in \d{1,3} days?|"
    r"\d{1,3} ngày|next week|tuần sau|tuần tới|"
    + "|".join(p for p, _ in RELATIVE)
    + "|"
    + "|".join(WEEKDAYS)
    + r"|about|around|khoảng|tầm|~|need|needs|cần|takes?|mất)(?!\w)"
    r"|\d{4}-\d{1,2}-\d{1,2}|(?<![\d:])\d{1,2}[/-]\d{1,2}|\d{1,2}[:h]\d{2}"
    r"|\d+(?:[.,]\d+)?\s*(?:h|hours?|hrs?|giờ|tiếng)(?![\w\d])"
    r"|(?<!\w)(?:" + HIGH_WORDS + "|" + LOW_WORDS + r")(?!\w)",
    re.IGNORECASE,
)
_TRAILING = re.compile(
    r"(?:[\s,;:–(-]|(?<!\w)(?:on|at|this|next|coming|vào|lúc|ngày|is|là)(?!\w))+$", re.I
)
_LEADING_VERB = re.compile(r"^(?:submit|finish|do|nộp|làm|hoàn thành)\s+", re.IGNORECASE)
TITLE_MAX = 120


def short_title(text: str) -> str:
    """Task title for the rules fallback: the words before the deadline, time or hours, e.g.
    "OOP lab 3 due Friday 23:59, about 4 hours" → "OOP lab 3" (DSH-05). Falls back to the
    whole sentence when that leaves too little."""
    full = text.strip().rstrip(".")
    match = _TITLE_END.search(full)
    title = full[: match.start()] if match else full
    title = _TRAILING.sub("", title).strip()
    title = _LEADING_VERB.sub("", title).strip()
    if len(title) < 3:
        return full[:TITLE_MAX]
    return (title[0].upper() + title[1:])[:TITLE_MAX]


def parse_fields(text: str, now: datetime) -> dict:
    """Return deadline, est_hours, type, priority and title found in the text (DSH-05)."""
    low = text.lower()
    found = _find_date(low, now.date())
    deadline = datetime.combine(found, _find_time(low), tzinfo=now.tzinfo) if found else None
    task_type = next((t for t, words in TYPE_WORDS if _has(words, low)), TaskType.assignment)
    if _has(HIGH_WORDS, low):
        priority = Priority.high
    elif _has(LOW_WORDS, low):
        priority = Priority.low
    else:
        priority = Priority.normal
    return {
        "deadline": deadline,
        "est_hours": _find_hours(low),
        "type": task_type,
        "priority": priority,
        "title": short_title(text),
    }
