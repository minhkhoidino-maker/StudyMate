"""Deterministic study planner (SCH-04, SCH-05, SCH-07, SCH-09, DSH-02). Pure functions only.

The algorithm is specified step by step in docs/planner.md. All arithmetic is in whole minutes on
a local wall-clock timeline: minute 0 is midnight starting `today` in APP_TIMEZONE.
"""

from datetime import date, datetime, time, timedelta, tzinfo
from zoneinfo import ZoneInfo

from src.core.config import get_settings
from src.models.schemas import (
    FreeSlot,
    Priority,
    RiskLevel,
    SessionStatus,
    SlotKind,
    StudyPreferences,
    StudySession,
    Task,
    TaskStatus,
    TaskType,
)

# Changing a constant needs a LOGBOOK entry (docs/planner.md).
GRID_MIN = 15
MIN_SESSION_MIN = 30
MAX_SESSION_MIN = 120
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
TYPE_WEIGHT = {
    TaskType.exam: 1.3,
    TaskType.quiz: 1.1,
    TaskType.lab: 1.0,
    TaskType.assignment: 1.0,
    TaskType.self_study: 0.8,
}
OPTIONAL_FACTOR = 0.1
SAME_TASK_AFFINITY = 1.25
SAME_COURSE_AFFINITY = 1.15
DEFAULT_HOURS = {
    TaskType.assignment: 6.0,
    TaskType.lab: 4.0,
    TaskType.quiz: 3.0,
    TaskType.exam: 10.0,
    TaskType.self_study: 2.0,
}

Interval = tuple[int, int]  # (start minute, end minute) on the planner timeline


def default_hours(task_type: TaskType) -> float:
    """Estimated hours used when a task is created without est_hours (SCH-02)."""
    return DEFAULT_HOURS[task_type]


def with_default_free(slots: list[FreeSlot], user_id: int) -> list[FreeSlot]:
    """Add the default week (every day 06:00–23:59 free) when no weekly slot was ever saved
    (SCH-03, ACC-06). Saving the grid replaces it: every weekly cell is then stored."""
    if any(s.weekday is not None for s in slots):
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
    """Free study intervals, minus class/busy time, rest hours, and buffers (SCH-04)."""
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


def _remaining(task: Task, fixed: list[StudySession], today: date, now_min: int) -> int:
    planned_ahead = sum(
        b - a
        for s in fixed
        if s.task_id == task.id and s.status == SessionStatus.planned
        for a, b in [_session_interval(today, s)]
        if b > now_min
    )
    minutes = round(task.est_hours * 60) - round(task.hours_done * 60) - planned_ahead
    return max(_ceil_grid(minutes), 0)


def score(task: Task, remaining_min: int, deadline_min: int, start_min: int) -> float:
    """Urgency x priority x hours left; higher = more urgent (SCH-04, shown in SCH-11)."""
    hours_to_deadline = max((deadline_min - start_min) / 60, 1)
    value = (
        PRIORITY_WEIGHT[task.priority]
        * TYPE_WEIGHT[task.type]
        * (remaining_min / 60)
        / hours_to_deadline
        * 100
    )
    if task.optional:
        value *= OPTIONAL_FACTOR
    return round(value, 3)


def _usable_minutes_until(
    cursor: int,
    target_min: int,
    timeline: list[Interval],
    day_used: dict[int, int],
    cap_per_day: int,
    session_min: int,
    break_min: int,
) -> int:
    """Usable study minutes in `timeline` from `cursor` to `target_min`, capped per day."""
    step_study = min(session_min, MAX_SESSION_MIN)
    step_break = _ceil_grid(break_min)
    cycle = step_study + step_break
    by_day: dict[int, int] = {}
    for start, end in timeline:
        if end <= cursor:
            continue
        if start >= target_min:
            break
        iv_a = _ceil_grid(max(start, cursor))
        iv_b = _floor_grid(min(end, target_min))
        span = iv_b - iv_a
        if span < MIN_SESSION_MIN:
            continue
        if step_break == 0:
            study_min = span
        else:
            full, rem = divmod(span, cycle)
            study_min = full * step_study + (min(rem, step_study) if rem >= MIN_SESSION_MIN else 0)
        day = iv_a // DAY_MIN
        by_day[day] = by_day.get(day, 0) + study_min
    return sum(
        min(mins, max(0, cap_per_day - day_used.get(day, 0)))
        for day, mins in by_day.items()
    )


def _urgent_edf_deadline(
    cursor: int,
    tasks: list[Task],
    remaining: dict[int, int],
    deadline: dict[int, int],
    timeline: list[Interval],
    day_used: dict[int, int],
    cap_per_day: int,
    prefs: StudyPreferences,
) -> int | None:
    """Earliest hard deadline whose mandatory tasks risk missing their deadline (EDF guard)."""
    mandatory = sorted(
        (t for t in tasks if not t.optional and remaining[t.id] > 0 and deadline[t.id] > cursor),
        key=lambda t: (deadline[t.id], t.id),
    )
    safety_margin = min(prefs.session_minutes, MAX_SESSION_MIN)
    cum_need = 0
    for t in mandatory:
        cum_need += remaining[t.id]
        cap = _usable_minutes_until(
            cursor,
            deadline[t.id],
            timeline,
            day_used,
            cap_per_day,
            prefs.session_minutes,
            prefs.break_minutes,
        )
        if cap - cum_need < safety_margin:
            return deadline[t.id]
    return None


def _prev_course_task(
    day: int,
    cursor: int,
    today: date,
    existing: list[StudySession],
    sessions: list[StudySession],
    task_course: dict[int, int],
) -> tuple[int | None, int | None]:
    """Return (task_id, course_id) of the latest session on `day` ending at or before `cursor`."""
    best_end = -1
    best_tid: int | None = None
    for s in existing + sessions:
        a, b = _session_interval(today, s)
        if a // DAY_MIN == day and b <= cursor and b > best_end:
            best_end = b
            best_tid = s.task_id
    if best_tid is None:
        return None, None
    return best_tid, task_course.get(best_tid)


def _fill(
    timeline: list[Interval],
    tasks: list[Task],
    remaining: dict[int, int],
    cutoff: dict[int, int],
    deadline: dict[int, int],
    day_used: dict[int, int],
    prefs: StudyPreferences,
    today: date,
    allow_partial: bool = True,
    existing: list[StudySession] | None = None,
) -> list[StudySession]:
    """Greedy earliest-slot-first fill with EDF feasibility guard (Step 4)."""
    cap_per_day = round(prefs.max_hours_per_day * 60)
    sessions: list[StudySession] = []
    task_course = {t.id: t.course_id for t in tasks}
    prior = existing or []
    for idx, (start, end) in enumerate(timeline):
        day = start // DAY_MIN
        cursor = start
        ineligible: set[int] = set()
        rem_timeline = timeline[idx:]
        while end - cursor >= MIN_SESSION_MIN:
            cap_today = cap_per_day - day_used.get(day, 0)
            if cap_today < MIN_SESSION_MIN:
                break
            candidates = [
                t
                for t in tasks
                if remaining[t.id] > 0
                and t.id not in ineligible
                and cutoff[t.id] >= cursor + MIN_SESSION_MIN
            ]
            if not candidates:
                break
            urgent_dl = _urgent_edf_deadline(
                cursor, tasks, remaining, deadline, rem_timeline, day_used, cap_per_day, prefs
            )
            urgent = (
                [t for t in candidates if not t.optional and deadline[t.id] <= urgent_dl]
                if urgent_dl is not None
                else []
            )
            if urgent:
                best = max(
                    urgent,
                    key=lambda t: (
                        -deadline[t.id],
                        score(t, remaining[t.id], deadline[t.id], cursor),
                        PRIORITY_WEIGHT[t.priority],
                        -t.id,
                    ),
                )
            else:
                prev_tid, prev_cid = _prev_course_task(
                    day, cursor, today, prior, sessions, task_course
                )

                def _affinity_score(
                    t: Task,
                    cur: int = cursor,
                    p_tid: int | None = prev_tid,
                    p_cid: int | None = prev_cid,
                ) -> float:
                    base = score(t, remaining[t.id], deadline[t.id], cur)
                    if p_tid is not None and t.id == p_tid:
                        return base * SAME_TASK_AFFINITY
                    if p_cid is not None and t.course_id == p_cid:
                        return base * SAME_COURSE_AFFINITY
                    return base

                best = max(
                    candidates,
                    key=lambda t: (
                        _affinity_score(t),
                        -deadline[t.id],
                        PRIORITY_WEIGHT[t.priority],
                        -t.id,
                    ),
                )
            length = _floor_grid(
                min(
                    prefs.session_minutes,
                    MAX_SESSION_MIN,
                    remaining[best.id],
                    end - cursor,
                    cap_today,
                    cutoff[best.id] - cursor,
                )
            )
            desired_len = min(prefs.session_minutes, MAX_SESSION_MIN, remaining[best.id])
            target_len = MIN_SESSION_MIN if allow_partial else max(MIN_SESSION_MIN, desired_len)
            if length < target_len:
                ineligible.add(best.id)
                continue
            on_date, s_time = _to_date_time(today, cursor)
            _, e_time = _to_date_time(today, cursor + length)
            days_left = max((deadline[best.id] - cursor) // DAY_MIN, 0)
            sessions.append(
                StudySession(
                    id=0,
                    plan_id=0,
                    task_id=best.id,
                    on_date=on_date,
                    start=s_time,
                    end=e_time,
                    reason=(
                        f"deadline in {days_left} days, {best.priority.value} priority, "
                        f"{remaining[best.id] / 60:.1f} h left"
                    ),
                    score=score(best, remaining[best.id], deadline[best.id], cursor),
                )
            )
            remaining[best.id] -= length
            day_used[day] = day_used.get(day, 0) + length
            cursor = _ceil_grid(cursor + length + prefs.break_minutes)
    return sessions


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


def _cluster_day_sessions(
    new: list[StudySession],
    fixed: list[StudySession],
    tasks: list[Task],
    cutoff: dict[int, int],
    deadline: dict[int, int],
    today: date,
) -> list[StudySession]:
    """Safely reorder same-duration new sessions within each day to group same courses/tasks."""
    if len(new) < 2:
        return new
    task_course = {t.id: t.course_id for t in tasks}
    max_end_for: list[int] = []
    for s in new:
        end_min = _abs(today, s.on_date, s.end)
        c_end = cutoff[s.task_id]
        max_end_for.append(c_end if end_min <= c_end else deadline[s.task_id])

    by_day: dict[date, list[int]] = {}
    for idx, s in enumerate(new):
        by_day.setdefault(s.on_date, []).append(idx)

    fixed_by_day: dict[date, list[StudySession]] = {}
    for s in fixed:
        fixed_by_day.setdefault(s.on_date, []).append(s)

    result = list(new)

    def _adj_score(day: date, indices: list[int]) -> tuple[int, int]:
        day_all = sorted(
            [(s.start, s.end, s.task_id) for s in fixed_by_day.get(day, [])]
            + [(result[i].start, result[i].end, result[i].task_id) for i in indices]
        )
        same_course, same_task = 0, 0
        for a, b in zip(day_all, day_all[1:], strict=False):
            tid_a, tid_b = a[2], b[2]
            if tid_a == tid_b:
                same_task += 1
            cid_a, cid_b = task_course.get(tid_a), task_course.get(tid_b)
            if cid_a is not None and cid_a == cid_b:
                same_course += 1
        return same_course, same_task

    for day, day_indices in sorted(by_day.items()):
        if len(day_indices) < 2:
            continue
        day_indices.sort(key=lambda i: result[i].start)
        by_dur: dict[int, list[int]] = {}
        for i in day_indices:
            dur = _tod(result[i].end) - _tod(result[i].start)
            by_dur.setdefault(dur, []).append(i)

        for dur_indices in by_dur.values():
            if len(dur_indices) < 2:
                continue
            improved = True
            while improved:
                improved = False
                cur_score = _adj_score(day, day_indices)
                for p in range(len(dur_indices)):
                    for q in range(p + 1, len(dur_indices)):
                        i, j = dur_indices[p], dur_indices[q]
                        si, sj = result[i], result[j]
                        if si.task_id == sj.task_id:
                            continue
                        end_i = _abs(today, si.on_date, si.end)
                        end_j = _abs(today, sj.on_date, sj.end)
                        if end_j > max_end_for[i] or end_i > max_end_for[j]:
                            continue
                        result[i] = si.model_copy(update={"start": sj.start, "end": sj.end})
                        result[j] = sj.model_copy(update={"start": si.start, "end": si.end})
                        new_score = _adj_score(day, day_indices)
                        if new_score > cur_score:
                            # max_end_for stays with its session: the limit belongs to the task,
                            # not the slot; swapping it let a later swap pass a deadline.
                            improved = True
                            break
                        result[i], result[j] = si, sj
                    if improved:
                        break
    return result


def build_plan(
    now: datetime,
    tasks: list[Task],
    slots: list[FreeSlot],
    prefs: StudyPreferences,
    fixed: list[StudySession],
    horizon_days: int = HORIZON_DAYS,
    tz: tzinfo | None = None,
) -> tuple[list[StudySession], dict[int, float]]:
    """Plan study sessions; return (fixed + new sessions sorted, shortfall hours) (SCH-04/05/07).

    New sessions have id=0 and plan_id=0; the service assigns real ids when saving.
    """
    tz = _tz(tz)
    local_now = now.astimezone(tz)
    today = local_now.date()
    now_min = local_now.hour * 60 + local_now.minute
    tasks = sorted((t for t in tasks if t.status != TaskStatus.done), key=lambda t: t.id)
    fixed = sorted(fixed, key=lambda s: (s.on_date, s.start, s.end, s.task_id, s.id))

    deadline = {t.id: _abs_dt(today, t.deadline, tz) for t in tasks}
    remaining = {t.id: _remaining(t, fixed, today, now_min) for t in tasks}
    new: list[StudySession] = []
    horizon_end = today + timedelta(days=horizon_days)
    if tasks:
        latest = max(t.deadline.astimezone(tz).date() for t in tasks)
        last_day = min(horizon_end, latest)
        timeline = build_timeline(now_min, today, last_day, slots, fixed, prefs=prefs)
        if prefs.break_minutes > 0:
            active_fixed = [s for s in fixed if s.status != SessionStatus.missed]
            timeline = _subtract_sessions(timeline, active_fixed, today, prefs.break_minutes)

        day_used: dict[int, int] = {}
        for s in fixed:
            if s.status != SessionStatus.missed:
                a, b = _session_interval(today, s)
                day_used[a // DAY_MIN] = day_used.get(a // DAY_MIN, 0) + (b - a)

        buffer = prefs.buffer_days_before_exam
        cutoff = {}
        for t in tasks:
            if t.type == TaskType.exam and buffer > 0:
                buffer_day = t.deadline.astimezone(tz).date() - timedelta(days=buffer)
                buffer_cutoff = (buffer_day - today).days * DAY_MIN
                # Buffer day only "when possible": if the exam work does not fit before
                # the buffer day, the exam may use the days up to its deadline (E2E-01).
                fits = (
                    _usable_minutes_until(
                        now_min,
                        buffer_cutoff,
                        timeline,
                        dict(day_used),
                        round(prefs.max_hours_per_day * 60),
                        prefs.session_minutes,
                        prefs.break_minutes,
                    )
                    >= remaining[t.id]
                )
                cutoff[t.id] = buffer_cutoff if fits else deadline[t.id]
            else:
                cutoff[t.id] = deadline[t.id]
        new = _fill(
            timeline,
            tasks,
            remaining,
            cutoff,
            deadline,
            day_used,
            prefs,
            today,
            allow_partial=False,
            existing=fixed,
        )

        if any(remaining[t.id] >= MIN_SESSION_MIN for t in tasks):
            leftover = _subtract_sessions(timeline, new, today, prefs.break_minutes)
            new += _fill(
                leftover,
                tasks,
                remaining,
                cutoff,
                deadline,
                day_used,
                prefs,
                today,
                allow_partial=True,
                existing=fixed + new,
            )

        exams = [t for t in tasks if t.type == TaskType.exam and buffer > 0 and remaining[t.id]]
        if exams:  # pass 3: "buffer day when possible"
            leftover = _subtract_sessions(timeline, new, today, prefs.break_minutes)
            new += _fill(
                leftover,
                exams,
                remaining,
                deadline,
                deadline,
                day_used,
                prefs,
                today,
                allow_partial=True,
                existing=fixed + new,
            )

        new = _cluster_day_sessions(new, fixed, tasks, cutoff, deadline, today)

    sessions = sorted(fixed + new, key=lambda s: (s.on_date, s.start, s.end, s.task_id, s.id))
    in_horizon = {t.id for t in tasks if t.deadline.astimezone(tz).date() <= horizon_end}
    shortfalls = {
        tid: round(m / 60, 2)
        for tid, m in sorted(remaining.items())
        if m > 0 and tid in in_horizon
    }
    return sessions, shortfalls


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
    task: Task,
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
    """Local minute intervals [start, end) on `day` allowed by free slots, rest, buffers, prefs."""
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
    tasks: dict[int, Task],
    prefs: StudyPreferences | None = None,
    now: datetime | None = None,
    tz: tzinfo | None = None,
    after_study_session: bool = True,
) -> tuple[list[tuple[StudySession, time, time]] | None, str | None]:
    """Cascading shift for planned sessions displaced by resizing, moving, or new busy slots.

    Finds the earliest valid slot on the same day for each displaced session, respecting
    break_minutes between sessions, rest intervals, preferred windows, class buffers,
    free time, grid rules, and task deadlines.
    Returns (updates, None) where updates is a list of (session, new_start, new_end),
    or (None, failure_reason).
    """
    tz = _tz(tz)
    day = modified.on_date
    now_dt = now or datetime.now(tz)
    now_naive = now_dt.replace(tzinfo=None)
    break_min = prefs.break_minutes if prefs else 10

    def _is_fixed_session(s: StudySession) -> bool:
        is_past = datetime.combine(s.on_date, s.end) <= now_naive
        return is_past or s.locked or s.status != SessionStatus.planned

    # Directly overlapping sessions must be movable
    for s in overlapping:
        if _is_fixed_session(s):
            return None, "Cannot push a locked, completed, or past session"

    day_free_intervals = day_free_timeline(day, now_dt, slots, prefs)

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

        task = tasks.get(s.task_id)
        if not task:
            return None, "Task not found"

        local_deadline = task.deadline.astimezone(tz)
        deadline_end_min = (
            (local_deadline.date() - day).days * DAY_MIN
            + local_deadline.hour * 60
            + local_deadline.minute
        )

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

