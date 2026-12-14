import random
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from src.models.schemas import (
    FreeSlot,
    PlanRule,
    Priority,
    RestInterval,
    SessionStatus,
    StudyPreferences,
    StudySession,
    Task,
    TaskType,
)
from src.planner.scheduler import (
    AUTO_REST_INTERVALS,
    CLASS_BUFFER_MIN,
    build_plan,
    check_manual_move,
    check_move,
    shift_overlapping_sessions,
)

TZ = ZoneInfo("Asia/Ho_Chi_Minh")
NOW = datetime(2026, 11, 2, 8, 0, tzinfo=TZ)  # a Monday, 08:00 local
PREFS = StudyPreferences(user_id=1)  # session 60 min, max 4 h/day, break 10, exam buffer 1 day


def task(id, hours, days, type=TaskType.assignment, priority=Priority.normal, optional=False):
    return Task(
        id=id,
        user_id=1,
        course_id=1,
        title=f"T{id}",
        type=type,
        deadline=NOW + timedelta(days=days),
        est_hours=hours,
        priority=priority,
        optional=optional,
        created_at=NOW,
    )


def slot(id, weekday, start, end, kind="free"):
    return FreeSlot(id=id, user_id=1, kind=kind, weekday=weekday, start=time(start), end=time(end))


SLOTS = [slot(i + 1, d, 18, 22) for i, d in enumerate(range(7))] + [slot(20, 2, 19, 20, "class")]
TASKS = [task(1, 6, 3), task(2, 4, 5, TaskType.lab, Priority.high), task(3, 10, 8, TaskType.exam)]


def plan(tasks=TASKS, slots=SLOTS, prefs=PREFS, fixed=()):
    return build_plan(NOW, list(tasks), list(slots), prefs, list(fixed), tz=TZ)


def minutes(t: time) -> int:
    return t.hour * 60 + t.minute


def test_no_overlaps():
    sessions, _ = plan()
    grouped = {}
    for s in sessions:
        if s.on_date not in grouped:
            grouped[s.on_date] = []
        grouped[s.on_date].append(s)
    for sessions_in_date in grouped.values():
        for i in range(len(sessions_in_date) - 1):
            current = sessions_in_date[i]
            next_session = sessions_in_date[i + 1]
            assert current.end <= next_session.start, "Overlapping sessions on the same date"


def test_sessions_inside_free_time_not_class():
    sessions, _ = plan()
    for s in sessions:
        if s.on_date.weekday() == 2:
            assert not (s.start < time(20) and s.end > time(19)), (
                "Session overlaps with class time on Wednesday"
            )
        assert s.start >= time(18) and s.end <= time(22), "Session outside of 18:00-22:00"


def test_sessions_end_before_deadline():
    sessions, _ = plan()
    for s in sessions:
        task = next(t for t in TASKS if t.id == s.task_id)
        session_end = datetime.combine(s.on_date, s.end, tzinfo=TZ)
        assert session_end <= task.deadline, "Session ends after task deadline"


def test_length_and_grid():
    sessions, _ = plan()
    for s in sessions:
        start_min = minutes(s.start)
        end_min = minutes(s.end)
        duration = end_min - start_min
        assert 30 <= duration <= 120, "Session duration not between 30 and 120 minutes"
        assert start_min % 15 == 0 and end_min % 15 == 0, (
            "Session start or end not on 15-minute grid"
        )


def test_daily_cap():
    # the week's work does not fit: only a student who refuses longer days keeps the limit (R36)
    prefs = StudyPreferences(
        user_id=1, max_hours_per_day=1.5, refused_rules=[PlanRule.long_day]
    )
    sessions, _ = plan(prefs=prefs)
    grouped = {}
    for s in sessions:
        if s.on_date not in grouped:
            grouped[s.on_date] = 0
        grouped[s.on_date] += minutes(s.end) - minutes(s.start)
    for total_minutes in grouped.values():
        assert total_minutes <= 90, "Daily session minutes exceed 90"


def test_fixed_sessions_unchanged():
    fixed = [
        StudySession(
            id=99,
            plan_id=1,
            task_id=1,
            on_date=date(2026, 11, 2),
            start=time(18),
            end=time(19),
            status=SessionStatus.done,
        )
    ]
    sessions, _ = plan(fixed=fixed)
    found = next((s for s in sessions if s.id == 99), None)
    assert found == fixed[0], "Fixed session not preserved"
    for s in sessions:
        if s.on_date == date(2026, 11, 2) and s.start < time(19) and s.end > time(18):
            assert s.id == 99, "New session overlaps with fixed session"


def test_planned_plus_shortfall_equals_remaining():
    sessions, shortfalls = plan()
    for task in TASKS:
        planned_minutes = sum(
            minutes(s.end) - minutes(s.start)
            for s in sessions
            if s.task_id == task.id and s.id == 0
        )
        shortfall_minutes = shortfalls.get(task.id, 0) * 60
        assert round(planned_minutes + shortfall_minutes) == round(task.est_hours * 60), (
            "Planned + shortfall != remaining"
        )


def test_same_input_same_output():
    sessions1, shortfalls1 = plan()
    sessions2, shortfalls2 = plan()
    assert [s.model_dump() for s in sessions1] == [s.model_dump() for s in sessions2]
    assert shortfalls1 == shortfalls2, "Different shortfalls for same input"


def test_exam_buffer_day_kept_when_possible():
    tasks = [task(3, 2, 8, TaskType.exam)]
    sessions, _ = plan(tasks=tasks)
    for s in sessions:
        assert s.on_date != (NOW + timedelta(days=7)).date(), "Exam session scheduled on buffer day"


def test_input_order_does_not_matter():
    rng = random.Random(1)
    shuffled_tasks = list(TASKS)
    rng.shuffle(shuffled_tasks)
    shuffled_slots = list(SLOTS)
    rng.shuffle(shuffled_slots)
    sessions1, _ = plan()
    sessions2, _ = plan(tasks=shuffled_tasks, slots=shuffled_slots)
    assert [s.model_dump() for s in sessions1] == [s.model_dump() for s in sessions2]


def test_impossible_plan_reports_shortfall():
    tasks = [task(1, 30, 1)]
    sessions, shortfalls = plan(tasks=tasks)
    planned = sum(minutes(s.end) - minutes(s.start) for s in sessions)
    assert shortfalls[1] > 0
    assert planned + round(shortfalls[1] * 60) == 30 * 60


def test_no_sessions_during_auto_rest_hours():
    # Day-long free slots from 06:00 to 23:59
    all_day_slots = [slot(i + 1, d, 6, 23) for i, d in enumerate(range(7))]
    test_tasks = [task(1, 12, 4)]
    sessions, _ = plan(tasks=test_tasks, slots=all_day_slots)
    assert len(sessions) > 0
    for s in sessions:
        s_start, s_end = minutes(s.start), minutes(s.end)
        for r_start, r_end in AUTO_REST_INTERVALS:
            overlap = max(0, min(s_end, r_end) - max(s_start, r_start))
            assert overlap == 0, f"Session {s.start}-{s.end} overlaps rest window {r_start}-{r_end}"


def test_class_buffer_two_hours():
    # Tuesday has class from 09:00 to 11:00
    all_day_slots = [
        slot(1, 1, 6, 23),
        slot(2, 1, 9, 11, kind="class"),
    ]
    test_tasks = [task(1, 8, 3)]  # more than fits, so the buffer is only kept when asked (R36)
    keep = StudyPreferences(user_id=1, refused_rules=[PlanRule.class_buffer])
    sessions, _ = plan(tasks=test_tasks, slots=all_day_slots, prefs=keep)
    tuesday_sessions = [s for s in sessions if s.on_date.weekday() == 1]
    assert len(tuesday_sessions) > 0
    for s in tuesday_sessions:
        s_start, s_end = minutes(s.start), minutes(s.end)
        # Class 9:00-11:00 with 2h (120m) buffer: 07:00 (420) to 13:00 (780) is blocked.
        buf_start = 9 * 60 - CLASS_BUFFER_MIN  # 420 (07:00)
        buf_end = 11 * 60 + CLASS_BUFFER_MIN   # 780 (13:00)
        overlap = max(0, min(s_end, buf_end) - max(s_start, buf_start))
        assert overlap == 0, f"Session {s.start}-{s.end} overlaps buffer {buf_start}-{buf_end}"


def test_user_can_manually_move_into_rest_hours():
    # Free slot covers all unblocked day, class from 09:00 to 11:00
    slots = [
        slot(1, 1, 6, 23),
        slot(2, 1, 9, 11, kind="class"),
    ]
    t = task(1, 4, 3)
    # Moving into lunch rest hours (11:30 - 12:30) is permitted for the user!
    move_lunch = StudySession(
        id=1,
        plan_id=1,
        task_id=1,
        on_date=NOW.date() + timedelta(days=1),
        start=time(11, 30),
        end=time(12, 30),
        status=SessionStatus.planned,
    )
    assert check_move(move_lunch, t, slots, others=[]) is None

    # Moving directly overlapping the class time (09:00 - 11:00) is rejected
    move_on_class = StudySession(
        id=1,
        plan_id=1,
        task_id=1,
        on_date=NOW.date() + timedelta(days=1),
        start=time(9, 30),
        end=time(10, 30),
        status=SessionStatus.planned,
    )
    assert check_move(move_on_class, t, slots, others=[]) == "Outside your free time"


def test_preferred_start_and_end_applied():
    all_day_slots = [slot(i + 1, d, 6, 23) for i, d in enumerate(range(7))]
    prefs = StudyPreferences(
        user_id=1,
        preferred_start=time(8, 0),
        preferred_end=time(21, 0),
    )
    test_tasks = [task(1, 10, 3)]
    sessions, _ = plan(tasks=test_tasks, slots=all_day_slots, prefs=prefs)
    assert len(sessions) > 0
    for s in sessions:
        assert s.start >= time(8, 0), f"Session {s.start} starts before preferred_start 08:00"
        assert s.end <= time(21, 0), f"Session {s.end} ends after preferred_end 21:00"


def test_user_can_still_manually_move_outside_preferred_window():
    slots = [slot(1, 1, 6, 23)]
    t = task(1, 4, 3)
    # Moving to 07:00 - 08:00 is allowed by check_move (user agency)
    move_early = StudySession(
        id=1,
        plan_id=1,
        task_id=1,
        on_date=NOW.date() + timedelta(days=1),
        start=time(7, 0),
        end=time(8, 0),
        status=SessionStatus.planned,
    )
    assert check_move(move_early, t, slots, others=[]) is None


def test_check_manual_move_allows_any_time_slot():
    t = task(1, 4, 3)
    day = NOW.date() + timedelta(days=1)
    midnight_move = StudySession(
        id=1,
        plan_id=1,
        task_id=1,
        on_date=day,
        start=time(2, 0),
        end=time(3, 0),
        status=SessionStatus.planned,
    )
    assert check_manual_move(midnight_move, t, others=[]) is None

    # Overlapping another planned session still shifts cleanly into rest/night slots
    other = StudySession(
        id=2,
        plan_id=1,
        task_id=1,
        on_date=day,
        start=time(10, 30),
        end=time(11, 30),
        status=SessionStatus.planned,
    )
    moved = StudySession(
        id=1,
        plan_id=1,
        task_id=1,
        on_date=day,
        start=time(10, 30),
        end=time(11, 30),
        status=SessionStatus.planned,
    )
    updates, err = shift_overlapping_sessions(
        modified=moved,
        overlapping=[other],
        all_sessions=[moved, other],
        slots=[],
        tasks={1: t},
        prefs=PREFS,
        now=NOW,
        respect_algorithm_limits=False,
    )
    assert err is None and updates == [(other, time(11, 30), time(12, 30))]


def test_custom_class_buffer_hours():
    # Slot with class from 14:00 to 16:00
    slots = [
        slot(1, 1, 8, 22),  # free Tuesday 08:00 - 22:00
        slot(2, 1, 14, 16, "class"),  # class Tuesday 14:00 - 16:00
    ]
    t = task(1, 2, 2)  # 2 hours needed

    # With 0h buffer, sessions can be placed right up against the class
    # (e.g. 13:00-14:00 or 16:00-17:00)
    prefs_0_buffer = StudyPreferences(user_id=1, class_buffer_hours=0.0)
    sessions_0, _ = plan(tasks=[t], slots=slots, prefs=prefs_0_buffer)
    assert len(sessions_0) > 0
    for s in sessions_0:
        # Should not overlap with class itself
        assert not (s.start < time(16, 0) and s.end > time(14, 0))

    # With default 2h buffer, 12:00 to 18:00 is blocked
    prefs_default = StudyPreferences(user_id=1, class_buffer_hours=2.0)
    sessions_default, _ = plan(tasks=[t], slots=slots, prefs=prefs_default)
    assert len(sessions_default) > 0
    for s in sessions_default:
        assert not (s.start < time(18, 0) and s.end > time(12, 0))


def test_custom_daily_rest_intervals():
    # Free slot covering 10:00 to 14:00
    slots = [slot(1, 1, 10, 14)]
    t = task(1, 3, 2)

    # By default, 11:00-13:00 is rest interval, leaving only 10:00-11:00 and 13:00-14:00 (1h each)
    # If custom rest interval is changed to 12:00-13:00 only:
    prefs_custom = StudyPreferences(
        user_id=1,
        daily_rest_intervals=[RestInterval(start=time(12, 0), end=time(13, 0))],
        refused_rules=[PlanRule.rest_time],  # else a deadline this near uses it (R36, R49)
    )
    sessions, _ = plan(tasks=[t], slots=slots, prefs=prefs_custom)
    assert len(sessions) > 0
    for s in sessions:
        # None should overlap with custom rest 12:00 - 13:00
        assert not (s.start < time(13, 0) and s.end > time(12, 0))
    # With default rest (11-13), 11:00-12:00 is completely blocked.
    # With custom rest (12-13), a session can be scheduled between 11:00 and 12:00.
    has_during_11_to_12 = any(s.start >= time(11, 0) and s.end <= time(12, 0) for s in sessions)
    assert has_during_11_to_12


def test_shift_overlapping_sessions_skips_rest_interval():
    from src.planner.scheduler import shift_overlapping_sessions

    # Free time all day from 08:00 to 20:00
    test_day = NOW.date() + timedelta(days=1)
    slots = [slot(1, test_day.weekday(), 8, 20)]

    # Tasks
    t1 = task(1, 2, 5)
    t2 = task(2, 2, 5)
    tasks = {1: t1, 2: t2}

    # Session 1 starts 10:00 to 11:00
    # Session 2 was at 10:30 to 11:30 (or 11:00 to 12:00)
    # If Session 1 is resized to 10:00 to 11:30, it overlaps Session 2.
    # Note that 11:00 to 13:00 is default daily rest!
    # So Session 2 cannot be placed between 11:00 and 13:00.
    # It must be pushed down to 13:00 (the earliest valid slot after rest)!
    s1_modified = StudySession(
        id=1,
        plan_id=1,
        task_id=1,
        on_date=test_day,
        start=time(10, 0),
        end=time(11, 30),
        status=SessionStatus.planned,
    )
    s2 = StudySession(
        id=2,
        plan_id=1,
        task_id=2,
        on_date=test_day,
        start=time(11, 0),
        end=time(12, 0),
        status=SessionStatus.planned,
    )

    prefs = StudyPreferences(user_id=1)
    updates, err = shift_overlapping_sessions(
        modified=s1_modified,
        overlapping=[s2],
        all_sessions=[s1_modified, s2],
        slots=slots,
        tasks=tasks,
        prefs=prefs,
        now=NOW,
    )

    assert err is None
    assert updates is not None
    assert len(updates) == 1
    pushed_s, new_start, new_end = updates[0]
    assert pushed_s.id == 2
    # Since 11:00 - 13:00 is REST, s2 (duration 60m) must be pushed to 13:00 - 14:00
    assert new_start == time(13, 0)
    assert new_end == time(14, 0)


def test_shift_overlapping_sessions_domino_respects_break_minutes():
    from src.planner.scheduler import shift_overlapping_sessions

    test_day = NOW.date() + timedelta(days=1)
    slots = [slot(1, test_day.weekday(), 7, 20)]
    tasks = {1: task(1, 2, 5), 2: task(2, 2, 5), 3: task(3, 2, 5)}

    # s1 resized from 08:00-09:00 to 08:00-09:30 -> overlaps s2 (09:15-10:00).
    # s3 is at 10:15-10:45 (does NOT overlap s1, but s2 pushed with 15m break collides with s3!).
    s1_modified = StudySession(
        id=1,
        plan_id=1,
        task_id=1,
        on_date=test_day,
        start=time(8, 0),
        end=time(9, 30),
        status=SessionStatus.planned,
    )
    s2 = StudySession(
        id=2,
        plan_id=1,
        task_id=2,
        on_date=test_day,
        start=time(9, 15),
        end=time(10, 0),
        status=SessionStatus.planned,
    )
    s3 = StudySession(
        id=3,
        plan_id=1,
        task_id=3,
        on_date=test_day,
        start=time(10, 15),
        end=time(10, 45),
        status=SessionStatus.planned,
    )
    # s4 is far away in the afternoon -> should stay untouched
    s4 = StudySession(
        id=4,
        plan_id=1,
        task_id=3,
        on_date=test_day,
        start=time(15, 0),
        end=time(16, 0),
        status=SessionStatus.planned,
    )

    prefs = StudyPreferences(user_id=1, break_minutes=10)
    updates, err = shift_overlapping_sessions(
        modified=s1_modified,
        overlapping=[s2],
        all_sessions=[s1_modified, s2, s3, s4],
        slots=slots,
        tasks=tasks,
        prefs=prefs,
        now=NOW,
    )

    assert err is None
    assert updates is not None
    by_id = {s.id: (ns, ne) for s, ns, ne in updates}
    # 09:30 + 10m break -> ceil_grid = 09:45; s2 (45m) -> 09:45-10:30
    assert by_id[2] == (time(9, 45), time(10, 30))
    # 10:30 + 10m break -> 10:45; s3 (30m) hits 11:00-13:00 rest, so pushed to 13:00-13:30
    assert by_id[3] == (time(13, 0), time(13, 30))
    # s4 untouched
    assert 4 not in by_id


def test_prefers_full_session_minutes_over_30min_fragments():
    # Day 1 has 08:00-11:00 (fits two 60m sessions + 15m break, leaving a 30m gap 10:30-11:00)
    # Day 2 has 08:00-11:00 (plenty of room for full 60m sessions)
    d1 = NOW.date() + timedelta(days=1)
    d2 = NOW.date() + timedelta(days=2)
    slots = [
        slot(1, d1.weekday(), 8, 11),
        slot(2, d2.weekday(), 8, 11),
    ]
    prefs = StudyPreferences(user_id=1, session_minutes=60, break_minutes=10)
    tasks = [task(1, 2, 5), task(2, 2, 5)]  # two 2h tasks, total 4h

    sessions, shortfalls = plan(tasks=tasks, slots=slots, prefs=prefs)
    assert shortfalls == {}
    # Every session should be a full 60-minute block (no 30-min fragment squeezed into 10:30-11:00)
    assert len(sessions) == 4
    for s in sessions:
        assert (s.end.hour * 60 + s.end.minute) - (s.start.hour * 60 + s.start.minute) == 60


def test_cutoff_allows_exact_min_session_before_deadline():
    # Free slot 19:00-21:00 on day 0 (outside 17:00-19:00 rest), deadline 19:30, est_hours=0.5
    d0 = NOW.date()
    slots = [slot(1, d0.weekday(), 19, 21)]
    t = Task(
        id=1,
        user_id=1,
        course_id=1,
        title="Exact30",
        type=TaskType.assignment,
        deadline=datetime.combine(d0, time(19, 30), tzinfo=TZ),
        est_hours=0.5,
        priority=Priority.normal,
        created_at=NOW,
    )
    sessions, shortfalls = plan(tasks=[t], slots=slots)
    assert shortfalls == {}
    assert len(sessions) == 1
    assert sessions[0].start == time(19, 0)
    assert sessions[0].end == time(19, 30)


def test_fixed_session_has_break_buffer():
    d0 = NOW.date()
    slots = [slot(1, d0.weekday(), 18, 21)]
    fixed = [
        StudySession(
            id=99,
            plan_id=1,
            task_id=1,
            on_date=d0,
            start=time(18, 0),
            end=time(19, 0),
            status=SessionStatus.done,
        )
    ]
    prefs = StudyPreferences(user_id=1, session_minutes=60, break_minutes=10)
    t = task(1, 3, 1)  # needs 2 more hours after the 1h fixed session? No, hours_done=0 so 3h
    sessions, _ = plan(tasks=[t], slots=slots, prefs=prefs, fixed=fixed)
    new_sessions = [s for s in sessions if s.id == 0 and s.on_date == d0]
    assert len(new_sessions) > 0
    for s in new_sessions:
        assert s.start >= time(19, 15), f"New session {s.start}-{s.end} lacks break after fixed"


def test_shortfalls_exclude_tasks_beyond_horizon():
    # Only 2 hours free per week, task due in 20 days needs 10 hours -> not a shortfall within 14d
    slots = [slot(1, NOW.weekday(), 18, 20)]
    t_far = task(1, 10, 20)
    t_near = task(2, 10, 3)
    _, shortfalls = plan(tasks=[t_far, t_near], slots=slots)
    assert 1 not in shortfalls
    assert 2 in shortfalls and shortfalls[2] > 0


def test_edf_guard_prevents_priority_inversion_shortfall():
    # High-priority task (6h, due in 5 days) vs low-priority task (2h, due tomorrow 08:00).
    # Each day has 2h free (19:00-21:00) with break=0 -> 2h usable/day.
    # Without EDF guard, high-priority (score 10.0) beats low-priority (8.33) on day 0 -> shortfall!
    slots = [slot(i + 1, d, 19, 21) for i, d in enumerate(range(7))]
    prefs = StudyPreferences(user_id=1, session_minutes=60, break_minutes=0, max_hours_per_day=2.0)
    t_high = task(1, 6, 5, priority=Priority.high)
    t_low = task(2, 2, 1, priority=Priority.low)
    sessions, shortfalls = plan(tasks=[t_high, t_low], slots=slots, prefs=prefs)
    assert shortfalls == {}
    day0_tasks = {s.task_id for s in sessions if s.on_date == NOW.date()}
    assert 2 in day0_tasks


def test_edf_guard_ignores_optional_tasks():
    # Optional task due tomorrow must NOT steal day 0 from mandatory high-priority task
    # that needs all capacity before its deadline.
    slots = [slot(i + 1, d, 19, 21) for i, d in enumerate(range(7))]
    prefs = StudyPreferences(user_id=1, session_minutes=60, break_minutes=0, max_hours_per_day=2.0)
    t_mandatory = task(1, 4, 2, priority=Priority.high, optional=False)
    t_optional = task(2, 2, 1, priority=Priority.high, optional=True)
    sessions, shortfalls = plan(tasks=[t_mandatory, t_optional], slots=slots, prefs=prefs)
    assert 1 not in shortfalls
    day0_tasks = {s.task_id for s in sessions if s.on_date == NOW.date()}
    assert day0_tasks == {1}


def test_edf_guard_respects_daily_cap():
    # Plenty of free time (06:00-23:00), but max_hours_per_day=2.0 caps usable capacity.
    # Task 2 (low, 4h, due tomorrow 08:00 -> needs both day 0 and day 1 06:00-08:00)
    # must beat Task 1 (high, 6h, due in 5 days) on day 0.
    slots = [slot(i + 1, d, 6, 23) for i, d in enumerate(range(7))]
    prefs = StudyPreferences(user_id=1, session_minutes=60, break_minutes=0, max_hours_per_day=2.0)
    t_high = task(1, 6, 5, priority=Priority.high)
    t_low = task(2, 4, 1, priority=Priority.low)
    sessions, shortfalls = plan(tasks=[t_high, t_low], slots=slots, prefs=prefs)
    assert shortfalls == {}
    day0_tasks = {s.task_id for s in sessions if s.on_date == NOW.date()}
    assert 2 in day0_tasks


def _evening(*sessions_of_course, hours=4, day_end=23):
    """One evening (19:00 on, day 0) for 1-hour tasks given as (id, course, deadline, priority)."""
    slots = [slot(1, NOW.weekday(), 19, day_end)]
    prefs = StudyPreferences(
        user_id=1, session_minutes=60, break_minutes=0, max_hours_per_day=hours, spare_share=0
    )
    tasks = [
        task(id, 1, 0, priority=priority).model_copy(
            update={"course_id": course, "deadline": deadline}
        )
        for id, course, deadline, priority in sessions_of_course
    ]
    return tasks, slots, prefs


LATER = NOW + timedelta(days=3)


def test_same_course_is_not_back_to_back_within_a_day():
    """Two tasks of one course get the other course between them (R25)."""
    tasks, slots, prefs = _evening(
        (1, 10, LATER, Priority.high),
        (2, 20, LATER, Priority.normal),
        (3, 10, LATER, Priority.low),
    )
    sessions, shortfalls = plan(tasks=tasks, slots=slots, prefs=prefs)
    assert shortfalls == {}
    assert [10 if s.task_id in (1, 3) else 20 for s in sessions] == [10, 20, 10]


def test_mixing_respects_intra_day_deadline():
    """A task due at 20:00 takes 19:00-20:00, however the courses would mix better (R17)."""
    due_today = datetime.combine(NOW.date(), time(20, 0), tzinfo=TZ)
    tasks, slots, prefs = _evening(
        (1, 10, LATER, Priority.high),
        (2, 20, due_today, Priority.low),
        (3, 10, LATER, Priority.normal),
    )
    sessions, shortfalls = plan(tasks=tasks, slots=slots, prefs=prefs)
    assert shortfalls == {}
    assert next(s for s in sessions if s.task_id == 2).end <= time(20, 0)


def test_session_after_a_fixed_one_is_of_another_course():
    """A fixed session counts: the next one is of another course, then the rest (R25)."""
    tasks, slots, prefs = _evening(
        (1, 10, LATER, Priority.normal), (2, 10, LATER, Priority.high), (3, 20, LATER, Priority.low)
    )
    fixed = [
        StudySession(
            id=99, plan_id=1, task_id=1, on_date=NOW.date(),
            start=time(19, 0), end=time(20, 0), status=SessionStatus.done,
        )
    ]
    tasks[0].hours_done = 1
    sessions, shortfalls = plan(tasks=tasks, slots=slots, prefs=prefs, fixed=fixed)
    assert shortfalls == {}
    assert [s.task_id for s in sessions] == [1, 3, 2]


# --- Default weekly free time until a grid is saved (SCH-03, ACC-06) ---


def test_default_free_week_when_nothing_saved() -> None:
    from src.planner.scheduler import DEFAULT_FREE_END, DEFAULT_FREE_START, with_default_free

    slots = with_default_free([], user_id=7)
    assert [s.weekday for s in slots] == list(range(7))
    assert all(s.start == DEFAULT_FREE_START and s.end == DEFAULT_FREE_END for s in slots)
    assert all(s.id < 0 for s in slots)  # never stored


def test_saved_weekly_free_slot_turns_the_default_off() -> None:
    from src.models.schemas import FreeSlot, SlotKind
    from src.planner.scheduler import with_default_free

    free = FreeSlot(id=1, user_id=7, kind=SlotKind.free, weekday=0, start="08:00", end="10:00")
    assert with_default_free([free], user_id=7) == [free]


def test_a_class_or_busy_time_keeps_the_default_week() -> None:
    from src.models.schemas import FreeSlot, SlotKind
    from src.planner.scheduler import with_default_free

    busy = FreeSlot(id=1, user_id=7, kind=SlotKind.busy, weekday=0, start="08:00", end="10:00")
    lesson = FreeSlot(
        id=2, user_id=7, kind=SlotKind.class_time, weekday=1, start="07:30", end="09:30"
    )
    slots = with_default_free([busy, lesson], user_id=7)
    assert len(slots) == 9 and busy in slots and lesson in slots


def test_random_plans_never_pass_a_deadline():
    """SCH-04: no new session ends after its task's deadline, also after the same-day regrouping.

    Seed 403 made the regrouping swap two sessions' time limits and put a session past its
    deadline (review of PR #51)."""
    for seed in range(500):
        r = random.Random(seed)
        tasks = [
            Task(
                id=i,
                user_id=1,
                course_id=r.randint(1, 3),
                title=f"T{i}",
                type=r.choice(list(TaskType)),
                deadline=NOW
                + timedelta(days=r.randint(0, 6), hours=r.randint(1, 15))
                + timedelta(minutes=r.choice([0, 30])),
                est_hours=r.choice([1, 2, 3, 4, 6]),
                priority=r.choice(list(Priority)),
                optional=r.random() < 0.2,
                created_at=NOW,
            )
            for i in range(1, r.randint(3, 9))
        ]
        slots = []
        for d in range(7):
            a = r.randint(8, 16)
            slots.append(slot(d + 1, d, a, min(23, a + r.randint(3, 8))))
        prefs = StudyPreferences(
            user_id=1,
            session_minutes=r.choice([30, 45, 60, 90]),
            break_minutes=r.choice([0, 10, 15]),
            max_hours_per_day=r.choice([3, 4, 6]),
        )
        sessions, _ = plan(tasks, slots, prefs)
        by_id = {t.id: t for t in tasks}
        for s in sessions:
            end = datetime.combine(s.on_date, s.end, tzinfo=TZ)
            assert end <= by_id[s.task_id].deadline, f"seed {seed}: task {s.task_id} ends {end}"
