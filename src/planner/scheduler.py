"""Deterministic study planner (A05; SCH-04, SCH-05, SCH-07, SCH-09, DSH-02). Pure functions only.

The algorithm is specified step by step in docs/planner.md. All arithmetic is in whole minutes on
a local wall-clock timeline: minute 0 is midnight starting `today` in APP_TIMEZONE. What is planned
(tasks and chosen Books) comes from `work.work_items`.
"""

from collections.abc import Callable
from datetime import date, datetime, time, timedelta, tzinfo
from functools import lru_cache
from zoneinfo import ZoneInfo

from src.core.config import get_settings
from src.models.schemas import (
    DeadlineRisk,
    DeadlineState,
    FreeSlot,
    PlanRule,
    Priority,
    RiskLevel,
    SessionKind,
    SessionStatus,
    SlotKind,
    StudyPreferences,
    StudySession,
    Task,
    TaskType,
    WorkItem,
)
from src.planner.work import (
    DEFAULT_HOURS,
    GRID_MIN,
    MIN_SESSION_MIN,
    item_order,
    length,
    part_at,
    session_key,
    targets,
    work_items,
)

# Changing a constant needs a LOGBOOK entry (docs/planner.md).
MAX_SESSION_MIN = 120
MAX_CONTINUOUS_MIN = 120  # R13: study in a row before a longer break
LONG_BREAK_MIN = 20  # R13: a shorter break does not end "in a row"
# How far a broken rule may go for a deadline (R52)
MAX_DAY_CAP = 8 * 60
MIN_BREAK_CAP = 5
MAX_NONSTOP_CAP = 150
RISK_DAYS = 120  # how far ahead the deadline check counts free time
NO_TIME_RISK = 99.0  # the coefficient when no study time is left at all
HARD_SHORTEN = 0.3  # R14: sessions on material of complexity 1 are 30 % shorter
DAY_MIN = 24 * 60
HORIZON_DAYS = 14
# Daily rest intervals automatically skipped by the planner (11-13, 17-19).
AUTO_REST_INTERVALS: tuple[tuple[int, int], ...] = (
    (11 * 60, 13 * 60),
    (17 * 60, 19 * 60),
)
# Minimum buffer before and after class time for auto-scheduling (2 hours).
CLASS_BUFFER_MIN = 120
# Weekly free time a student has until they save a free-time grid: every day 06:00–23:59, the
# range of the grid, where unpainted time counts as free (SCH-03, ACC-06).
DEFAULT_FREE_START = time(6, 0)
DEFAULT_FREE_END = time(23, 59)
# Study window written into new accounts' preferences so plans don't start at 06:00; the student
# can change or clear it in Settings (SET-02).
DEFAULT_STUDY_START = time(8, 0)
DEFAULT_STUDY_END = time(22, 0)
PRIORITY_WEIGHT = {Priority.low: 1.0, Priority.normal: 1.5, Priority.high: 2.0}
# Course credits: a 3-credit course is the middle; each credit more or less moves the score 15 %,
# kept within 0.7-1.6 so a near deadline still comes first (Khoa, 2026-12-13).
CREDIT_MIDDLE = 3
CREDIT_STEP = 0.15
CREDIT_RANGE = (0.7, 1.6)
TYPE_WEIGHT = {
    TaskType.exam: 1.3,
    TaskType.quiz: 1.1,
    TaskType.lab: 1.0,
    TaskType.assignment: 1.0,
    TaskType.self_study: 0.8,
}
OPTIONAL_FACTOR = 0.1
SAME_TASK_AFFINITY = 1.25

Interval = tuple[int, int]  # (start minute, end minute) on the planner timeline


def default_hours(task_type: TaskType) -> float:
    """Estimated hours used when a task is created without est_hours (SCH-02)."""
    return DEFAULT_HOURS[task_type]


def with_default_free(slots: list[FreeSlot], user_id: int) -> list[FreeSlot]:
    """Add the default week (every day 06:00–23:59 free) until a weekly free slot is saved
    (SCH-03, ACC-06). Classes and busy times alone keep it: they are cut out of it, so adding one
    class does not empty the whole week (v2-UI28)."""
    if any(s.weekday is not None and s.kind == SlotKind.free for s in slots):
        return slots
    default = [
        FreeSlot(
            id=-(day + 1),  # not stored: negative ids never clash with real rows
            user_id=user_id,
            kind=SlotKind.free,
            weekday=day,
            on_date=None,
            start=DEFAULT_FREE_START,
            end=DEFAULT_FREE_END,
        )
        for day in range(7)
    ]
    return default + slots


def is_rest_day(prefs: StudyPreferences | None, day: date) -> bool:
    """A weekly or dated rest day the student did not open with "Study today" (R6, R7)."""
    if prefs is None or day in prefs.study_dates:
        return False
    return day.weekday() in prefs.rest_weekdays or day in prefs.rest_dates


def _tz(tz: tzinfo | None) -> tzinfo:
    return tz or ZoneInfo(get_settings().APP_TIMEZONE)


def _ceil_grid(minutes: int) -> int:
    return -(-minutes // GRID_MIN) * GRID_MIN


def _floor_grid(minutes: int) -> int:
    return minutes // GRID_MIN * GRID_MIN


def _tod(t: time) -> int:
    return t.hour * 60 + t.minute


def _abs(today: date, day: date, t: time) -> int:
    return (day - today).days * DAY_MIN + _tod(t)


def _abs_dt(today: date, dt: datetime, tz: tzinfo) -> int:
    local = dt.astimezone(tz)
    return (local.date() - today).days * DAY_MIN + local.hour * 60 + local.minute


def _to_date_time(today: date, minute: int) -> tuple[date, time]:
    day, rest = divmod(minute, DAY_MIN)
    return today + timedelta(days=day), time(rest // 60, rest % 60)


def _union(intervals: list[Interval]) -> list[Interval]:
    merged: list[Interval] = []
    for start, end in sorted(intervals):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def _subtract(free: list[Interval], blocks: list[Interval]) -> list[Interval]:
    result: list[Interval] = []
    blocks = _union(blocks)
    for start, end in _union(free):
        cursor = start
        for b_start, b_end in blocks:
            if b_end <= cursor or b_start >= end:
                continue
            if b_start > cursor:
                result.append((cursor, b_start))
            cursor = max(cursor, b_end)
        if cursor < end:
            result.append((cursor, end))
    return result


def _usable(intervals: list[Interval]) -> list[Interval]:
    """Round inward to the grid and drop fragments shorter than MIN_SESSION_MIN (Step 1.4)."""
    out = []
    for start, end in intervals:
        start, end = _ceil_grid(start), _floor_grid(end)
        if end - start >= MIN_SESSION_MIN:
            out.append((start, end))
    return sorted(out)


def _slot_on(slot: FreeSlot, day: date) -> bool:
    return slot.on_date == day if slot.on_date else slot.weekday == day.weekday()


def _session_interval(today: date, s: StudySession) -> Interval:
    return _abs(today, s.on_date, s.start), _abs(today, s.on_date, s.end)


def build_timeline(
    now_min: int,
    today: date,
    last_day: date,
    slots: list[FreeSlot],
    fixed: list[StudySession],
    prefs: StudyPreferences | None = None,
) -> list[Interval]:
    """Free study intervals, minus class/busy time, rest hours, buffers and rest days (SCH-04)."""
    fixed_blocks = [_session_interval(today, s) for s in fixed]
    timeline: list[Interval] = []
    day = today
    p_start = _tod(prefs.preferred_start) if prefs and prefs.preferred_start else None
    p_end = _tod(prefs.preferred_end) if prefs and prefs.preferred_end else None
    valid_window = p_start is None or p_end is None or p_start < p_end
    rest_intervals = (
        [(_tod(r.start), _tod(r.end)) for r in prefs.daily_rest_intervals]
        if prefs and prefs.daily_rest_intervals is not None
        else list(AUTO_REST_INTERVALS)
    )
    class_buffer_min = (
        round(prefs.class_buffer_hours * 60)
        if prefs and prefs.class_buffer_hours is not None
        else CLASS_BUFFER_MIN
    )
    while day <= last_day:
        if is_rest_day(prefs, day):
            day += timedelta(days=1)
            continue
        free, blocks = [], list(fixed_blocks)
        day_offset = (day - today).days * DAY_MIN
        for r_start, r_end in rest_intervals:
            blocks.append((day_offset + r_start, day_offset + r_end))
        if valid_window:
            if p_start is not None and p_start > 0:
                blocks.append((day_offset, day_offset + p_start))
            if p_end is not None and p_end < DAY_MIN:
                blocks.append((day_offset + p_end, day_offset + DAY_MIN))
        for slot in slots:
            if not _slot_on(slot, day):
                continue
            if slot.kind == SlotKind.class_time:
                s_start, s_end = _tod(slot.start), _tod(slot.end)
                b_start = max(0, s_start - class_buffer_min)
                b_end = min(DAY_MIN, s_end + class_buffer_min)
                blocks.append((day_offset + b_start, day_offset + b_end))
            elif slot.kind == SlotKind.free:
                free.append((_abs(today, day, slot.start), _abs(today, day, slot.end)))
            else:
                blocks.append((_abs(today, day, slot.start), _abs(today, day, slot.end)))
        blocks.append((-DAY_MIN, _ceil_grid(now_min)))  # nothing before now (Step 1.3)
        timeline += _subtract(free, blocks)
        day += timedelta(days=1)
    return _usable(timeline)


def credit_weight(credits: int | None) -> float:
    """How much a Course's credits raise or lower its work (SCH-04); unknown = the middle."""
    if credits is None:
        return 1.0
    low, high = CREDIT_RANGE
    return min(high, max(low, 1 + CREDIT_STEP * (credits - CREDIT_MIDDLE)))


def score(item: Task | WorkItem, remaining_min: int, deadline_min: int, start_min: int) -> float:
    """Urgency x priority x credits x hours left; higher = more urgent (SCH-04, SCH-11)."""
    hours_to_deadline = max((deadline_min - start_min) / 60, 1)
    value = (
        PRIORITY_WEIGHT[item.priority]
        * credit_weight(getattr(item, "credits", None))
        * TYPE_WEIGHT[item.type]
        * (remaining_min / 60)
        / hours_to_deadline
        * 100
    )
    if item.optional:
        value *= OPTIONAL_FACTOR
    return round(value, 3)


@lru_cache(maxsize=4096)
def _study_in_span(span: int, session_min: int, break_min: int, nonstop: int) -> int:
    """Study minutes that fit in a free span with a break after each session and a longer one
    after `nonstop` minutes in a row (R12, R13)."""
    at = in_a_row = total = last_end = 0
    while span - at >= MIN_SESSION_MIN:
        length = _floor_grid(min(session_min, span - at))
        if in_a_row and in_a_row + length > nonstop:
            at, in_a_row = _ceil_grid(last_end + LONG_BREAK_MIN), 0
            continue
        last_end = at + length
        total, in_a_row = total + length, in_a_row + length
        at = _ceil_grid(last_end + break_min)
        if at - last_end >= LONG_BREAK_MIN:
            in_a_row = 0
    return total


def _session_length(wanted: int, left: int, room: int) -> int:
    """Grid minutes of the next session: at most `wanted`, unless that leaves a rest too short to
    be planned (75 min left with 60-min sessions: 45 + 30)."""
    length = _floor_grid(min(wanted, left, room))
    rest = left - length
    if 0 < rest < MIN_SESSION_MIN:
        if length - (MIN_SESSION_MIN - rest) >= MIN_SESSION_MIN:
            return length - (MIN_SESSION_MIN - rest)
        if length + rest <= min(room, MAX_SESSION_MIN):
            return length + rest
    return length


def _opened(prefs: StudyPreferences, rules: set[PlanRule]) -> StudyPreferences:
    """The preferences with these rules broken, within the caps (R50, R52)."""
    changes: dict = {}
    if PlanRule.class_buffer in rules:
        changes["class_buffer_hours"] = 0
    if PlanRule.rest_time in rules:
        changes["daily_rest_intervals"] = []
    if PlanRule.short_break in rules:
        changes["break_minutes"] = min(prefs.break_minutes, MIN_BREAK_CAP)
    if PlanRule.long_day in rules:
        changes["max_hours_per_day"] = max(prefs.max_hours_per_day, MAX_DAY_CAP / 60)
    if PlanRule.rest_day in rules:
        changes |= {"rest_weekdays": [], "rest_dates": []}
    return prefs.model_copy(update=changes)


def _nonstop(rules: set[PlanRule]) -> int:
    return MAX_NONSTOP_CAP if PlanRule.short_break in rules else MAX_CONTINUOUS_MIN


Prefer = Callable[[WorkItem, int], float]  # the learned order (R57): (item, hour) → multiplier


class _Attempt:
    """One try at filling the free time (docs/planner.md Step 4). `reserve_for` = the items in
    danger: they may also use the spare room (R34). `load` = how much of the daily maximum is
    planned until day `load_until` (D16)."""

    def __init__(
        self,
        items: list[WorkItem],
        left: dict[str, int],
        deadline: dict[str, int],
        timeline: list[Interval],
        fixed: list[StudySession],
        prefs: StudyPreferences,
        today: date,
        horizon: int,
        reserve_for: set[str],
        prefer: Prefer | None = None,
        load: float = 1,
        load_until: int = 0,
    ) -> None:
        self.items, self.deadline, self.prefs, self.today = items, deadline, prefs, today
        self.left = dict(left)
        self.horizon, self.reserve_for = horizon, reserve_for
        self.subject = {item.key: item.subject for item in items}
        self.refused = set(prefs.refused_rules)
        self.prefer, self.load, self.load_until = prefer, load, load_until
        self.placed: dict[int, list[tuple[int, int, str]]] = {}  # day → (start, end, item key)
        self.used: dict[int, int] = {}
        for s in fixed:
            if s.status != SessionStatus.missed:
                self._put(*_session_interval(today, s), session_key(s))
        self.new: list[StudySession] = []
        self.open(timeline, prefs, set())

    def open(self, timeline: list[Interval], prefs: StudyPreferences, rules: set[PlanRule]) -> None:
        """Use this free time and these limits from here on (with some rules broken)."""
        self.prefs, self.nonstop = prefs, _nonstop(rules)
        self.cap = round(prefs.max_hours_per_day * 60)
        free = dict(self.used)
        for start, end in timeline:
            free[start // DAY_MIN] = free.get(start // DAY_MIN, 0) + end - start
        self.normal = {}
        for day, minutes in free.items():
            most = self.cap * (self.load if day <= self.load_until else 1)
            if self.load > 1:
                most = min(most, max(self.cap, MAX_DAY_CAP))
            self.normal[day] = _floor_grid(round(min(most, minutes) * (1 - prefs.spare_share)))

    def _put(self, start: int, end: int, key: str) -> None:
        day = start // DAY_MIN
        self.placed.setdefault(day, []).append((start, end, key))
        self.used[day] = self.used.get(day, 0) + end - start

    def room_today(self, item: WorkItem, day: int) -> int:
        """Minutes the item may still get on a day: the daily maximum, less the spare room."""
        in_danger = item.key in self.reserve_for and PlanRule.spare_room not in self.refused
        limit = self.cap if in_danger else self.normal.get(day, 0)
        return limit - self.used.get(day, 0)

    def usable_until(
        self, item: WorkItem, cursor: int, target: int, timeline: list[Interval]
    ) -> int:
        """Study minutes the item could get between `cursor` and `target`."""
        by_day: dict[int, int] = {}
        wanted = min(self.prefs.session_minutes, MAX_SESSION_MIN)
        for start, end in timeline:
            if end <= cursor:
                continue
            if start >= target:
                break
            first = _ceil_grid(max(start, cursor))
            span = _floor_grid(min(end, target)) - first
            if span >= MIN_SESSION_MIN:
                minutes = _study_in_span(span, wanted, self.prefs.break_minutes, self.nonstop)
                by_day[first // DAY_MIN] = by_day.get(first // DAY_MIN, 0) + minutes
        return sum(min(m, max(0, self.room_today(item, day))) for day, m in by_day.items())

    def _urgent_deadline(self, cursor: int, timeline: list[Interval]) -> int | None:
        """The earliest deadline whose mandatory work risks not fitting any more (EDF guard,
        R16): everything due until then goes first."""
        margin = min(self.prefs.session_minutes, MAX_SESSION_MIN)
        due = [
            i
            for i in self.items
            if i.deadline and not i.optional and self.left[i.key] and self.deadline[i.key] > cursor
        ]
        need = 0
        for item in sorted(due, key=lambda i: (self.deadline[i.key], item_order(i))):
            need += self.left[item.key]
            target = self.deadline[item.key]
            usable = self.usable_until(item, cursor, target, timeline)
            if target > self.horizon:  # the weeks after the horizon have free time too
                usable = usable * (target - cursor) // (self.horizon - cursor)
            if usable - need < margin:
                return target
        return None

    def _neighbours(self, cursor: int) -> tuple[str | None, str | None]:
        """The items studied just before and just after `cursor` that day."""
        day = sorted(self.placed.get(cursor // DAY_MIN, []))
        before = [key for _, end, key in day if end <= cursor]
        after = [key for start, _, key in day if start >= cursor]
        return (before[-1] if before else None), (after[0] if after else None)

    def _repeats(self, item: WorkItem, cursor: int) -> bool:
        """Would another item of the same subject come just before or after it (R25)?"""
        return any(
            key is not None and key != item.key and self.subject.get(key) == item.subject
            for key in self._neighbours(cursor)
        )

    def _pick(self, candidates: list[WorkItem], cursor: int, timeline: list[Interval]) -> WorkItem:
        """The work for this slot: a deadline in danger first; else the highest score of another
        subject than the sessions next to it. The same subject follows itself only when nothing
        else can be planned here, or when it is the same item (R25, R26)."""

        def rank(item: WorkItem) -> int:
            return -self.items.index(item)

        def points(item: WorkItem) -> float:
            return score(item, self.left[item.key], self.deadline[item.key], cursor)

        before = self._neighbours(cursor)[0]
        others = [i for i in candidates if not self._repeats(i, cursor)]
        if PlanRule.same_subject in self.refused:  # R36: not even for a deadline
            candidates = others or candidates
        urgent = self._urgent_deadline(cursor, timeline)
        due = [
            i
            for i in candidates
            if urgent is not None
            and i.deadline
            and not i.optional
            and self.deadline[i.key] <= urgent
        ]
        if due:
            return max(
                due,
                key=lambda i: (
                    -self.deadline[i.key],
                    points(i),
                    PRIORITY_WEIGHT[i.priority],
                    rank(i),
                ),
            )

        def liked(item: WorkItem) -> float:
            """The order the student likes, as long as no deadline is in danger (R57)."""
            if self.prefer is None or self.reserve_for:
                return 1
            return self.prefer(item, cursor % DAY_MIN // 60)

        return max(
            others or candidates,
            key=lambda i: (
                i.deadline is not None,  # R23: a Book without a deadline comes after the rest
                points(i) * liked(i) * (SAME_TASK_AFFINITY if i.key == before else 1),
                -self.deadline[i.key],
                PRIORITY_WEIGHT[i.priority],
                rank(i),
            ),
        )

    def _wanted(self, item: WorkItem) -> int:
        """The session length for the item's next asset: shorter when it is complex (R14)."""
        part = part_at(item, item.minutes - self.left[item.key])
        shorter = 1 - HARD_SHORTEN * (part.complexity if part else 0)
        wanted = _floor_grid(round(min(self.prefs.session_minutes, MAX_SESSION_MIN) * shorter))
        return max(wanted, MIN_SESSION_MIN)

    def _in_a_row(self, cursor: int) -> tuple[int, int]:
        """(minutes studied without a long break up to `cursor`, when the last of them ended)."""
        minutes, edge, last_end = 0, cursor, 0
        for start, end, _ in sorted(self.placed.get(cursor // DAY_MIN, []), reverse=True):
            if end > edge:
                continue
            if edge - end >= LONG_BREAK_MIN:
                break
            minutes, edge, last_end = minutes + end - start, start, last_end or end
        return minutes, last_end

    def _following(self, end_min: int) -> tuple[int, int]:
        """(minutes studied without a long break right after `end_min`, when they start)."""
        minutes, edge, first = 0, end_min, 0
        for start, end, _ in sorted(self.placed.get(end_min // DAY_MIN, [])):
            if start < edge:
                continue
            if start - edge >= LONG_BREAK_MIN:
                break
            minutes, edge, first = minutes + end - start, end, first or start
        return minutes, first

    def fill(
        self,
        timeline: list[Interval],
        items: list[WorkItem],
        cutoff: dict[str, int],
        whole: bool,
        mix: bool = False,
    ) -> None:
        """Earliest slot first. `whole` = only sessions of the full wanted length; `mix` = rather
        nothing than the same subject in a row."""
        for place, (start, end) in enumerate(timeline):
            day, cursor = start // DAY_MIN, start
            skipped: set[str] = set()
            while end - cursor >= MIN_SESSION_MIN:
                candidates = [
                    i
                    for i in items
                    if self.left[i.key] > 0
                    and i.key not in skipped
                    and cutoff[i.key] >= cursor + MIN_SESSION_MIN
                    and self.room_today(i, day) >= MIN_SESSION_MIN
                ]
                if not candidates:
                    break
                best = self._pick(candidates, cursor, timeline[place:])
                if mix and self._repeats(best, cursor):
                    skipped.add(best.key)
                    continue
                left, wanted = self.left[best.key], self._wanted(best)
                shortest = MIN_SESSION_MIN
                if whole:
                    shortest = max(shortest, _session_length(wanted, left, MAX_SESSION_MIN))
                room = min(end - cursor, self.room_today(best, day), cutoff[best.key] - cursor)
                length = _session_length(wanted, left, room)
                before, last_end = self._in_a_row(cursor)
                if before and length >= shortest and before + length > self.nonstop:
                    cursor = _ceil_grid(last_end + LONG_BREAK_MIN)  # R13: a longer break first
                    continue
                after, next_start = self._following(cursor + length)
                if after and before + length + after > self.nonstop:
                    room = min(room, next_start - LONG_BREAK_MIN - cursor)
                    length = _session_length(wanted, left, room)
                if length < shortest:
                    skipped.add(best.key)
                    continue
                self._add(best, cursor, length)
                cursor = _ceil_grid(cursor + length + self.prefs.break_minutes)

    def _add(self, item: WorkItem, cursor: int, length: int) -> None:
        left = self.left[item.key]
        on_date, start = _to_date_time(self.today, cursor)
        _, end = _to_date_time(self.today, cursor + length)
        when = "no deadline, after the other work"
        if item.deadline is not None:
            days = max((self.deadline[item.key] - cursor) // DAY_MIN, 0)
            when = f"deadline in {days} days, {item.priority.value} priority"
        if getattr(item, "credits", None):
            when += f", {item.credits} credits"
        self.new.append(
            StudySession(
                id=0,
                plan_id=0,
                task_id=item.task_id,
                kind=item.kind,
                book_id=item.book_id,
                asset_id=item.parts[0].asset_id if item.kind == SessionKind.weak_review else None,
                on_date=on_date,
                start=start,
                end=end,
                reason=f"{when}, {left / 60:.1f} h left",
                score=score(item, left, self.deadline[item.key], cursor),
            )
        )
        self.left[item.key] -= length
        self._put(cursor, cursor + length, item.key)


def _subtract_sessions(
    timeline: list[Interval],
    sessions: list[StudySession],
    today: date,
    break_minutes: int,
) -> list[Interval]:
    """Remove sessions plus their break buffers from the timeline."""
    if not sessions:
        return timeline
    used = [
        (a - break_minutes, _ceil_grid(b + break_minutes))
        for s in sessions
        for a, b in [_session_interval(today, s)]
    ]
    return _usable(_subtract(timeline, used))


def _mix_day_sessions(
    new: list[StudySession],
    fixed: list[StudySession],
    subject: dict[str, str],
    latest_end: list[int],
    today: date,
) -> list[StudySession]:
    """Swap new sessions of the same length within a day while that leaves fewer sessions of one
    subject back to back (R25), then more sessions of one task together. `latest_end[i]` is when
    session i has to be over."""
    result = list(new)
    by_day: dict[date, list[int]] = {}
    for n, s in enumerate(new):
        by_day.setdefault(s.on_date, []).append(n)

    def mixed(day: date, places: list[int]) -> tuple[int, int]:
        day_all = [s for s in fixed if s.on_date == day and s.status != SessionStatus.missed]
        day_all = sorted([*day_all, *(result[n] for n in places)], key=lambda s: (s.start, s.end))
        repeated = same_item = 0
        for one, two in zip(day_all, day_all[1:], strict=False):
            a, b = session_key(one), session_key(two)
            same_item += a == b
            repeated += a != b and a in subject and subject[a] == subject.get(b)
        return -repeated, same_item

    for day, places in sorted(by_day.items()):
        places.sort(key=lambda n: result[n].start)
        swaps = [
            (i, j)
            for n, i in enumerate(places)
            for j in places[n + 1 :]
            if minutes_between(result[i].start, result[i].end)
            == minutes_between(result[j].start, result[j].end)
        ]
        improved = True
        while improved:
            improved = False
            current = mixed(day, places)
            for i, j in reversed(swaps):  # later ones first: the day still starts as picked
                one, two = result[i], result[j]
                if session_key(one) == session_key(two):
                    continue
                if (
                    _session_interval(today, two)[1] > latest_end[i]
                    or _session_interval(today, one)[1] > latest_end[j]
                ):
                    continue
                result[i] = one.model_copy(update={"start": two.start, "end": two.end})
                result[j] = two.model_copy(update={"start": one.start, "end": one.end})
                if mixed(day, places) > current:
                    improved = True
                    break
                result[i], result[j] = one, two
    return result


def _name_assets(
    new: list[StudySession], items: list[WorkItem], left: dict[str, int]
) -> list[StudySession]:
    """Say which asset each session of a Book starts with, in time order. `left` = the minutes of
    each item before its new sessions."""
    by_key = {item.key: item for item in items}
    done = {item.key: item.minutes - left[item.key] for item in items}
    named = []
    for s in sorted(new, key=lambda s: (s.on_date, s.start)):
        key = session_key(s)
        part = part_at(by_key[key], done[key])
        done[key] += minutes_between(s.start, s.end)
        named.append(s.model_copy(update={"asset_id": part.asset_id if part else None}))
    return named


def plan_work(
    now: datetime,
    items: list[WorkItem],
    slots: list[FreeSlot],
    prefs: StudyPreferences,
    fixed: list[StudySession],
    horizon_days: int = HORIZON_DAYS,
    tz: tzinfo | None = None,
    first_day: date | None = None,
    break_rules: bool = True,
    prefer: Prefer | None = None,
    load: float = 1,
) -> tuple[list[StudySession], dict[str, float]]:
    """Plan study sessions; return (fixed + new sessions sorted, shortfall hours by item key)
    (A05, SCH-04/05/07).

    `first_day` = the first day that may get new sessions (None: from now on). `break_rules` =
    break rules for a deadline that does not fit (R49). `prefer` = the learned order (R57), `load`
    = this week's load (D16). New sessions have id=0 and plan_id=0; the service assigns real ids
    when saving.
    """
    options = (horizon_days, tz, first_day, break_rules, prefer, load)
    found = _plan(now, items, slots, prefs, fixed, *options)
    reviews = [i for i in items if i.kind == SessionKind.weak_review]
    if reviews and (_mandatory_short(items, found[1]) or harm(found[0])):
        # R39 is soft: a review never costs a deadline, and no rule is broken to make room for it
        rest = [i for i in items if i not in reviews]
        without = _plan(now, rest, slots, prefs, fixed, *options)
        if cost(items, without) < cost(items, found):
            return without
    return found


def _plan(
    now: datetime,
    items: list[WorkItem],
    slots: list[FreeSlot],
    prefs: StudyPreferences,
    fixed: list[StudySession],
    horizon_days: int,
    tz: tzinfo | None,
    first_day: date | None,
    break_rules: bool,
    prefer: Prefer | None,
    load: float,
) -> tuple[list[StudySession], dict[str, float]]:
    """`plan_work` for exactly these items."""
    tz = _tz(tz)
    local_now = now.astimezone(tz)
    today = local_now.date()
    now_min = local_now.hour * 60 + local_now.minute
    start_min = max(now_min, (first_day - today).days * DAY_MIN) if first_day else now_min
    items = sorted(items, key=item_order)

    def in_order(s: StudySession) -> tuple:
        return s.on_date, s.start, s.end, session_key(s), s.id

    fixed = sorted(fixed, key=in_order)
    current = [s for s in fixed if s.on_date >= today]
    if not items:
        return fixed, {}

    horizon_end = today + timedelta(days=horizon_days)
    after_horizon = (horizon_days + 1) * DAY_MIN
    deadline = {
        i.key: _abs_dt(today, i.deadline, tz) if i.deadline else after_horizon for i in items
    }
    left = {}
    for item in items:
        ahead = sum(
            minutes_between(s.start, s.end)
            for s in current
            if session_key(s) == item.key
            and s.status == SessionStatus.planned
            and _session_interval(today, s)[1] > now_min
        )
        left[item.key] = max(_ceil_grid(item.minutes - ahead), 0)

    last_day = horizon_end
    if all(i.deadline for i in items):
        last_day = min(horizon_end, max(i.deadline.astimezone(tz).date() for i in items))
    timeline = build_timeline(start_min, today, last_day, slots, current, prefs=prefs)
    studied = [s for s in current if s.status != SessionStatus.missed]
    if prefs.break_minutes > 0:
        timeline = _subtract_sessions(timeline, studied, today, prefs.break_minutes)

    refused = set(prefs.refused_rules)
    sunday = 6 - today.weekday()

    def attempt(reserve_for: set[str]) -> _Attempt:
        most = (prefs, today, after_horizon, reserve_for, prefer, load, sunday)
        return _Attempt(items, left, deadline, timeline, current, *most)

    buffer = prefs.buffer_days_before_exam
    cutoff = dict(deadline)
    for item in items:
        if item.type == TaskType.exam and item.deadline and buffer > 0:
            buffer_day = item.deadline.astimezone(tz).date() - timedelta(days=buffer)
            before_buffer = (buffer_day - today).days * DAY_MIN
            # Buffer day only "when possible": if the exam work does not fit before the buffer
            # day, the exam may use the days up to its deadline (E2E-01).
            whole_day = attempt({item.key})
            if (
                PlanRule.exam_buffer in refused
                or whole_day.usable_until(item, start_min, before_buffer, timeline)
                >= left[item.key]
            ):
                cutoff[item.key] = before_buffer

    # R34: the spare room stays free unless a deadline needs it; then only that item may use it.
    reserve_for: set[str] = set()
    while True:
        tried = attempt(reserve_for)
        tried.fill(timeline, items, cutoff, whole=True)
        if any(minutes >= MIN_SESSION_MIN for minutes in tried.left.values()):
            rest = _subtract_sessions(timeline, tried.new, today, prefs.break_minutes)
            tried.fill(rest, items, cutoff, whole=False)
        late = {
            i.key
            for i in items
            if _must(i)
            and tried.left[i.key] >= MIN_SESSION_MIN
            and start_min < deadline[i.key] < after_horizon
        }
        if late <= reserve_for or PlanRule.spare_room in refused:
            break
        reserve_for = reserve_for | late

    exams = [i for i in items if cutoff[i.key] < deadline[i.key] and tried.left[i.key]]
    if exams and PlanRule.exam_buffer not in refused:  # the buffer day after all
        rest = _subtract_sessions(timeline, tried.new, today, prefs.break_minutes)
        tried.fill(rest, exams, deadline, whole=False)

    latest_end = []
    for s in tried.new:
        key = session_key(s)
        in_time = _session_interval(today, s)[1] <= cutoff[key]
        latest_end.append(cutoff[key] if in_time else deadline[key])
    usual = len(tried.new)
    if break_rules:
        for item in sorted(items, key=lambda i: (deadline[i.key], item_order(i))):
            if item.key in late and tried.left[item.key] >= MIN_SESSION_MIN:
                until = cutoff if PlanRule.exam_buffer in refused else deadline
                _break_rules(tried, item, until, start_min, slots, prefs, current)
    extra = tried.new[usual:]
    new = _mix_day_sessions(tried.new[:usual], [*current, *extra], tried.subject, latest_end, today)
    new = _tell_rules(new, extra, current, items, slots, prefs, late | reserve_for, tz)
    new = _name_assets(new, items, left)
    shortfalls = {
        i.key: round(tried.left[i.key] / 60, 2)
        for i in items
        if i.deadline
        and i.kind != SessionKind.weak_review
        and tried.left[i.key] > 0
        and deadline[i.key] < after_horizon
    }
    return sorted(fixed + new, key=in_order), shortfalls


# --- Breaking rules for a deadline (R48–R55) ----------------------------------------------------

# Rules that open more time, the mildest first (R51). The spare room, the exam buffer day and "no
# subject twice in a row" give way earlier, in the normal fill.
OPENS_TIME = (
    PlanRule.class_buffer,
    PlanRule.rest_time,
    PlanRule.short_break,
    PlanRule.long_day,
    PlanRule.rest_day,
)


def _break_rules(
    tried: _Attempt,
    item: WorkItem,
    until: dict[str, int],
    start_min: int,
    slots: list[FreeSlot],
    prefs: StudyPreferences,
    current: list[StudySession],
) -> None:
    """Add what is left of one item in danger by breaking rules, the mildest first, only for this
    item and only before its deadline (`until`). Each rule is first broken alone, then with the
    milder ones."""
    today = tried.today
    last_day = today + timedelta(days=until[item.key] // DAY_MIN)
    mix = PlanRule.same_subject in tried.refused
    allowed = [rule for rule in OPENS_TIME if rule not in tried.refused]
    for place, rule in enumerate(allowed):
        for rules in ({rule}, set(allowed[: place + 1])):
            opened = _opened(prefs, rules)
            timeline = build_timeline(start_min, today, last_day, slots, current, prefs=opened)
            studied = [s for s in current if s.status != SessionStatus.missed]
            timeline = _subtract_sessions(
                timeline, [*studied, *tried.new], today, opened.break_minutes
            )
            tried.open(timeline, opened, rules)
            tried.fill(timeline, [item], until, whole=False, mix=mix)
            if tried.left[item.key] < MIN_SESSION_MIN:
                return


def _tell_rules(
    new: list[StudySession],
    extra: list[StudySession],
    current: list[StudySession],
    items: list[WorkItem],
    slots: list[FreeSlot],
    prefs: StudyPreferences,
    danger: set[str],
    tz: tzinfo,
) -> list[StudySession]:
    """Write on every new session which rules it breaks (R53). `extra` = the sessions that were
    only possible by breaking one; `danger` = the items whose deadline needed more than usual."""
    by_key = {item.key: item for item in items}
    days: dict[date, list[StudySession]] = {}
    for s in [*current, *new, *extra]:
        if s.status != SessionStatus.missed:
            days.setdefault(s.on_date, []).append(s)
    for missions in days.values():
        missions.sort(key=lambda s: (s.start, s.end))
    rest_times = [(_tod(r.start), _tod(r.end)) for r in prefs.daily_rest_intervals]
    buffer_min = round(prefs.class_buffer_hours * 60)

    def broken(s: StudySession, opened: bool) -> list[PlanRule]:
        item, missions = by_key[session_key(s)], days[s.on_date]
        start, end = _tod(s.start), _tod(s.end)
        place = next(n for n, one in enumerate(missions) if one is s)
        near = [missions[n] for n in (place - 1, place + 1) if 0 <= n < len(missions)]
        rules = set()
        if item.type == TaskType.exam and item.task_id is not None and item.deadline:
            days_before = (item.deadline.astimezone(tz).date() - s.on_date).days
            if days_before <= prefs.buffer_days_before_exam and prefs.buffer_days_before_exam:
                rules.add(PlanRule.exam_buffer)
        told = item.key in danger and PlanRule.same_subject not in prefs.refused_rules
        if told and any(
            session_key(one) != item.key
            and session_key(one) in by_key
            and by_key[session_key(one)].subject == item.subject
            for one in near
        ):
            rules.add(PlanRule.same_subject)
        if not opened:
            return sorted(rules, key=list(PlanRule).index)
        if is_rest_day(prefs, s.on_date):
            rules.add(PlanRule.rest_day)
        if any(a < end and start < b for a, b in rest_times):
            rules.add(PlanRule.rest_time)
        if any(
            slot.kind == SlotKind.class_time
            and _slot_on(slot, s.on_date)
            and _tod(slot.start) - buffer_min < end
            and start < _tod(slot.end) + buffer_min
            for slot in slots
        ):
            rules.add(PlanRule.class_buffer)
        if sum(map(length, missions)) > round(prefs.max_hours_per_day * 60):
            rules.add(PlanRule.long_day)
        gaps = [max(_tod(one.start) - end, start - _tod(one.end)) for one in near]
        if any(gap < prefs.break_minutes for gap in gaps) or _run(missions, place) > (
            MAX_CONTINUOUS_MIN
        ):
            rules.add(PlanRule.short_break)
        return sorted(rules, key=list(PlanRule).index)

    told = [(s, broken(s, False)) for s in new] + [(s, broken(s, True)) for s in extra]
    return [s.model_copy(update={"rules_broken": rules}) for s, rules in told]


def _run(missions: list[StudySession], place: int) -> int:
    """Minutes studied in a row around one mission of a day: no break of LONG_BREAK_MIN."""
    first = last = place
    while first and _tod(missions[first].start) - _tod(missions[first - 1].end) < LONG_BREAK_MIN:
        first -= 1
    while (
        last + 1 < len(missions)
        and _tod(missions[last + 1].start) - _tod(missions[last].end) < LONG_BREAK_MIN
    ):
        last += 1
    return sum(map(length, missions[first : last + 1]))


def harm(sessions: list[StudySession]) -> int:
    """How much a plan asks beyond the rules: minutes × the place of the worst rule broken."""
    order = list(PlanRule)
    return sum(
        length(s) * max(order.index(rule) for rule in s.rules_broken)
        for s in sessions
        if s.rules_broken and s.status == SessionStatus.planned
    )


def deadline_risks(
    now: datetime,
    items: list[WorkItem],
    slots: list[FreeSlot],
    prefs: StudyPreferences,
    sessions: list[StudySession],
    shortfalls: dict[str, float],
    tz: tzinfo | None = None,
) -> list[DeadlineRisk]:
    """Every deadline ahead with its coefficient: the work due until then ÷ the study time until
    then with all rules kept (R35, R48). What the plan could not place makes it impossible, also
    when the deadline is weeks past the 14 planned days (R54)."""
    tz = _tz(tz)
    local_now = now.astimezone(tz)
    today, now_min = local_now.date(), local_now.hour * 60 + local_now.minute
    due = sorted(
        (i for i in items if _must(i) and i.deadline > now and i.minutes),
        key=lambda i: (i.deadline, item_order(i)),
    )
    if not due:
        return []
    deadline = {i.key: min(_abs_dt(today, i.deadline, tz), RISK_DAYS * DAY_MIN) for i in due}
    last_day = today + timedelta(days=max(deadline.values()) // DAY_MIN)
    studied = [s for s in sessions if s.on_date == today and s.status != SessionStatus.planned]
    keys = {i.key for i in due}

    def capacity(rules: set[PlanRule]) -> Callable[[WorkItem], int]:
        opened = _opened(prefs, rules)
        timeline = build_timeline(now_min, today, last_day, slots, studied, prefs=opened)
        whole = _Attempt(due, {}, deadline, timeline, studied, opened, today, 0, keys)
        whole.refused = set()
        whole.open(timeline, opened, rules)
        return lambda item: whole.usable_until(item, now_min, deadline[item.key], timeline)

    usual = capacity(set())
    most = capacity(set(OPENS_TIME) - set(prefs.refused_rules))
    broken = {
        session_key(s)
        for s in sessions
        if s.rules_broken and s.status == SessionStatus.planned and s.on_date >= today
    }
    risks, need = [], 0
    for item in due:
        need += item.minutes
        usable = usual(item)
        coefficient = round(min(need / usable, NO_TIME_RISK), 2) if usable else NO_TIME_RISK
        missing = round(shortfalls.get(item.key, 0) * 60)
        if item.key not in shortfalls and deadline[item.key] >= (HORIZON_DAYS + 1) * DAY_MIN:
            missing = min(max(need - most(item), 0), item.minutes)
        state = DeadlineState.safe
        if missing >= MIN_SESSION_MIN:
            state = DeadlineState.impossible
        elif item.key in broken:
            state = DeadlineState.rules_broken
        elif coefficient > 1 - prefs.spare_share:
            state = DeadlineState.tight
        risks.append(
            DeadlineRisk(
                task_id=item.task_id,
                book_id=item.book_id if item.task_id is None else None,
                title=item.title,
                deadline=item.deadline,
                coefficient=coefficient,
                minutes_left=item.minutes,
                missing_minutes=missing,
                state=state,
                targets=targets(item, tz),
            )
        )
    return risks


def build_plan(
    now: datetime,
    tasks: list[Task],
    slots: list[FreeSlot],
    prefs: StudyPreferences,
    fixed: list[StudySession],
    horizon_days: int = HORIZON_DAYS,
    tz: tzinfo | None = None,
) -> tuple[list[StudySession], dict[int, float]]:
    """`plan_work` for tasks only: (sessions, shortfall hours by task id) (SCH-04/05/07)."""
    items = work_items(tasks, [], fixed)
    sessions, shortfalls = plan_work(now, items, slots, prefs, fixed, horizon_days, tz)
    by_key = {i.key: i.task_id for i in items}
    return sessions, {by_key[key]: hours for key, hours in shortfalls.items()}


def _must(item: WorkItem) -> bool:
    """Work a deadline is kept for: not optional tasks, weak-topic reviews, Books without one."""
    return item.deadline is not None and not item.optional and item.kind != SessionKind.weak_review


def _mandatory_short(items: list[WorkItem], shortfalls: dict[str, float]) -> float:
    return sum(shortfalls.get(i.key, 0) for i in items if not i.optional)


def cost(
    items: list[WorkItem], plan: tuple[list[StudySession], dict[str, float]]
) -> tuple[float, int]:
    """Compare plans: first the hours that miss a deadline, then the harm of broken rules."""
    return round(_mandatory_short(items, plan[1]), 2), harm(plan[0])


def replan_work(
    now: datetime,
    items: list[WorkItem],
    slots: list[FreeSlot],
    prefs: StudyPreferences,
    kept: list[StudySession],
    todays: list[StudySession],
    open_today: bool = False,
    tz: tzinfo | None = None,
    prefer: Prefer | None = None,
    load: float = 1,
) -> tuple[list[StudySession], dict[str, float]]:
    """An automatic replan (R44): `kept` sessions never move, `todays` (the rest of today's
    missions) stay too, and new sessions start tomorrow (today when `open_today`: R7, R37, R38).

    Only when a deadline does not fit that way: first add work to the free time of today, then
    break rules, and at last also move today's missions (R49, R56)."""
    tz = _tz(tz)
    tomorrow = now.astimezone(tz).date() + timedelta(days=1)
    stay = [*kept, *todays]
    tries = [(stay, tomorrow, False), (stay, None, False), (stay, None, True), (kept, None, True)]
    best: tuple[list[StudySession], dict[str, float]] | None = None
    for fixed, first_day, broken in tries[1:] if open_today else tries:
        found = plan_work(
            *(now, items, slots, prefs, fixed),
            tz=tz,
            first_day=first_day,
            break_rules=broken,
            prefer=prefer,
            load=load,
        )
        if best is None or _mandatory_short(items, found[1]) < _mandatory_short(items, best[1]):
            best = found
        if not _mandatory_short(items, best[1]):
            break
    return best


def plan_confidence(items: list[WorkItem], shortfalls: dict[str, float]) -> float | None:
    """How sure the plan is (A05, R47): the share of the work with a deadline that fits, times how
    sure the estimates are. None when there is nothing to plan."""
    need = {i.key: i.minutes for i in items if i.minutes}
    if not need:
        return None
    due = sum(need[i.key] for i in items if i.key in need and i.deadline and not i.optional)
    short = _mandatory_short(items, shortfalls) * 60
    fits = 1 - min(short / due, 1) if due else 1
    sure = sum(i.confidence * need[i.key] for i in items if i.key in need) / sum(need.values())
    return round(fits * sure, 3)


def free_hours_before(
    now: datetime,
    deadline: datetime,
    slots: list[FreeSlot],
    tz: tzinfo | None = None,
    prefs: StudyPreferences | None = None,
) -> float:
    """Free study hours between now and a deadline, with no sessions placed (DSH-02)."""
    tz = _tz(tz)
    local_now = now.astimezone(tz)
    today = local_now.date()
    end_min = _abs_dt(today, deadline, tz)
    if end_min <= 0:
        return 0.0
    last_day = deadline.astimezone(tz).date()
    timeline = build_timeline(
        local_now.hour * 60 + local_now.minute, today, last_day, slots, fixed=[], prefs=prefs
    )
    minutes = sum(max(0, min(b, end_min) - a) for a, b in timeline)
    return round(minutes / 60, 2)


def risk_level(hours_left: float, free_hours: float) -> RiskLevel:
    """Deadline color: red if it cannot fit, amber within 25 %, else green (DSH-02)."""
    if hours_left > free_hours:
        return RiskLevel.red
    if hours_left > 0.75 * free_hours:
        return RiskLevel.amber
    return RiskLevel.green


def check_move(
    moved: StudySession,
    task: Task | WorkItem,
    slots: list[FreeSlot],
    others: list[StudySession],
    tz: tzinfo | None = None,
) -> str | None:
    """Return why a dragged session is not allowed, or None if it fits (SCH-09)."""
    tz = _tz(tz)
    day = moved.on_date
    start, end = _tod(moved.start), _tod(moved.end)
    length = end - start
    if start % GRID_MIN or end % GRID_MIN:
        return "Sessions start and end on a 15-minute grid"
    if not MIN_SESSION_MIN <= length <= MAX_SESSION_MIN:
        return "A session lasts 30 to 120 minutes"
    free, blocks = [], []
    for slot in slots:
        if _slot_on(slot, day):
            span = (_tod(slot.start), _tod(slot.end))
            (free if slot.kind == SlotKind.free else blocks).append(span)
    if not any(a <= start and end <= b for a, b in _subtract(free, blocks)):
        return "Outside your free time"
    for s in others:
        if s.id != moved.id and s.on_date == day and _tod(s.start) < end and start < _tod(s.end):
            return "Overlaps another session"
    if task.deadline is not None:  # a Book may have none
        local_deadline = task.deadline.astimezone(tz)
        if datetime.combine(day, moved.end) > local_deadline.replace(tzinfo=None):
            return "After the task's deadline"
    return None


def check_manual_move(
    moved: StudySession,
    task: Task | WorkItem,
    others: list[StudySession],
    tz: tzinfo | None = None,
) -> str | None:
    """Allow manual drag/create at any hour; free-time/rest/buffer limits apply to the planner."""
    tz = _tz(tz)
    day = moved.on_date
    start, end = _tod(moved.start), _tod(moved.end)
    length = end - start
    if start % GRID_MIN or end % GRID_MIN:
        return "Sessions start and end on a 15-minute grid"
    if not MIN_SESSION_MIN <= length <= MAX_SESSION_MIN:
        return "A session lasts 30 to 120 minutes"
    for s in others:
        if s.id != moved.id and s.on_date == day and _tod(s.start) < end and start < _tod(s.end):
            return "Overlaps another session"
    if task.deadline is not None:  # a Book may have none
        local_deadline = task.deadline.astimezone(tz)
        if datetime.combine(day, moved.end) > local_deadline.replace(tzinfo=None):
            return "After the task's deadline"
    return None


def minutes_between(start: time, end: time) -> int:
    """Length of a session in minutes (SCH-06 progress)."""
    return _tod(end) - _tod(start)


def day_free_timeline(
    day: date,
    now: datetime,
    slots: list[FreeSlot],
    prefs: StudyPreferences | None = None,
) -> list[Interval]:
    """Local minute intervals [start, end) on `day` allowed by free slots, rest, buffers, prefs.
    A rest day counts as open: only sessions the student put there by hand are moved on it (R36)."""
    if prefs is not None:
        prefs = prefs.model_copy(update={"rest_weekdays": [], "rest_dates": []})
    today = now.date()
    now_min = now.hour * 60 + now.minute
    raw_timeline = build_timeline(
        now_min=now_min,
        today=today,
        last_day=day,
        slots=slots,
        fixed=[],
        prefs=prefs,
    )
    day_offset = (day - today).days * DAY_MIN
    intervals: list[Interval] = []
    for a, b in raw_timeline:
        local_a = max(0, a - day_offset)
        local_b = min(DAY_MIN, b - day_offset)
        if local_b > local_a:
            intervals.append((local_a, local_b))
    return intervals


def shift_overlapping_sessions(
    modified: StudySession,
    overlapping: list[StudySession],
    all_sessions: list[StudySession],
    slots: list[FreeSlot],
    tasks: dict[int | str, Task | WorkItem],
    prefs: StudyPreferences | None = None,
    now: datetime | None = None,
    tz: tzinfo | None = None,
    after_study_session: bool = True,
    respect_algorithm_limits: bool = True,
) -> tuple[list[tuple[StudySession, time, time]] | None, str | None]:
    """Cascading shift for planned sessions displaced by resizing, moving, or new busy slots.

    When `respect_algorithm_limits` is True, finds slots respecting break_minutes, rest intervals,
    preferred windows, class buffers, free time, grid rules, and deadlines. When False (manual
    calendar drag), allows shifting into any 15-minute slot up to 23:45 that does not overlap
    other fixed sessions or exceed deadlines.
    """
    tz = _tz(tz)
    day = modified.on_date
    now_dt = now or datetime.now(tz)
    now_naive = now_dt.replace(tzinfo=None)
    break_min = (prefs.break_minutes if prefs else 10) if respect_algorithm_limits else 0

    def _is_fixed_session(s: StudySession) -> bool:
        is_past = datetime.combine(s.on_date, s.end) <= now_naive
        return is_past or s.locked or s.status != SessionStatus.planned

    # Directly overlapping sessions must be movable
    for s in overlapping:
        if _is_fixed_session(s):
            return None, "Cannot push a locked, completed, or past session"

    if respect_algorithm_limits:
        day_free_intervals = day_free_timeline(day, now_dt, slots, prefs)
    else:
        start_floor = (
            _ceil_grid(now_dt.hour * 60 + now_dt.minute) if day == now_dt.date() else 0
        )
        day_free_intervals = (
            [(start_floor, DAY_MIN - GRID_MIN)] if start_floor < DAY_MIN - GRID_MIN else []
        )

    # Movable planned sessions on `day` overlapping `modified` or at/after `modified.start`
    overlap_ids = {s.id for s in overlapping}
    mod_start = _tod(modified.start)
    mod_end = _tod(modified.end)

    movable_after: list[StudySession] = []
    fixed_on_day: list[Interval] = []
    if mod_end > mod_start:
        fixed_on_day.append((mod_start, mod_end))

    for s in all_sessions:
        if s.id == modified.id or s.on_date != day:
            continue
        if not _is_fixed_session(s) and (s.id in overlap_ids or _tod(s.start) >= mod_start):
            movable_after.append(s)
        else:
            fixed_on_day.append((_tod(s.start), _tod(s.end)))

    movable_after.sort(key=lambda s: _tod(s.start))
    available_timeline = _subtract(day_free_intervals, fixed_on_day)

    updates: list[tuple[StudySession, time, time]] = []
    cursor_min = _ceil_grid(mod_end + break_min) if after_study_session else mod_end

    for s in movable_after:
        s_start = _tod(s.start)
        s_end = _tod(s.end)
        dur = s_end - s_start

        # If this session wasn't directly overlapping, is >= cursor_min, and still fits in place
        # within available_timeline, keep it where it is without creating unnecessary gaps.
        fits_in_place = (
            s.id not in overlap_ids
            and s_start >= cursor_min
            and any(a <= s_start and s_end <= b for a, b in available_timeline)
        )
        if fits_in_place:
            available_timeline = _subtract(available_timeline, [(s_start, s_end)])
            cursor_min = _ceil_grid(s_end + break_min)
            continue

        task = tasks.get(s.task_id if s.task_id is not None else session_key(s))
        if not task:
            return None, "Task not found"

        deadline_end_min = DAY_MIN if task.deadline is None else _abs_dt(day, task.deadline, tz)

        # If triggered by a blocking slot (e.g. busy/class), push downward from at least s_start
        search_from = cursor_min if after_study_session else max(cursor_min, s_start)

        placed = False
        for iv_start, iv_end in available_timeline:
            cand_start = max(iv_start, search_from)
            if cand_start % GRID_MIN != 0:
                cand_start = _ceil_grid(cand_start)

            cand_end = cand_start + dur
            if cand_end <= iv_end:
                if cand_end > deadline_end_min:
                    return None, f"Pushed session would exceed deadline for '{task.title}'"
                if cand_end > DAY_MIN:
                    return None, f"Pushed session for '{task.title}' exceeds day bounds"

                new_start_time = time(cand_start // 60, cand_start % 60)
                new_end_time = time(cand_end // 60, cand_end % 60)
                if new_start_time != s.start or new_end_time != s.end:
                    updates.append((s, new_start_time, new_end_time))

                available_timeline = _subtract(available_timeline, [(cand_start, cand_end)])
                cursor_min = _ceil_grid(cand_end + break_min)
                placed = True
                break

        if not placed:
            return (
                None,
                f"No available valid free time to push session for '{task.title}'",
            )

    return updates, None
