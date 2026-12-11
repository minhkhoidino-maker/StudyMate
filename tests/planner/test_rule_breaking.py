"""Breaking rules for a deadline (A05 part 2, WP11, R48–R55): pure planner, no database."""

import random
from datetime import date, time, timedelta

import pytest

from src.models.schemas import (
    DeadlineState,
    PlanRule,
    SessionKind,
    SlotKind,
    StudyPreferences,
    StudySession,
    TaskType,
    WorkItem,
    WorkPart,
)
from src.planner import scheduler, work
from tests.planner.test_rules import ALL_DAY, NOW, TODAY, TZ, book, by_day, plan, prefs, task
from tests.planner.test_scheduler import slot

ORDER = list(PlanRule)
LUNCH = [{"start": time(11), "end": time(13)}]


def broken(sessions: list[StudySession]) -> set[PlanRule]:
    return {rule for s in sessions for rule in s.rules_broken}


def minute(t: time) -> int:
    return t.hour * 60 + t.minute


def risks(tasks=(), books=(), slots=ALL_DAY, **changes):
    items = work.work_items(list(tasks), list(books), [])
    chosen = prefs(**changes)
    sessions, shortfalls = scheduler.plan_work(NOW, items, list(slots), chosen, [], tz=TZ)
    return scheduler.deadline_risks(NOW, items, slots, chosen, sessions, shortfalls, tz=TZ)


# --- Each level, the mildest first -------------------------------------------------------------


def test_a_deadline_that_fits_breaks_nothing():
    """Enough time: no rule is broken and the spare room stays free."""
    sessions, shortfalls = plan([task(1, 6, 5)], spare_share=0.2)
    assert shortfalls == {} and broken(sessions) == set()
    [risk] = risks([task(1, 6, 5)], spare_share=0.2)
    assert risk.state == DeadlineState.safe and risk.coefficient < 0.8


def test_a_tight_deadline_only_uses_the_spare_room():
    """4 h a day, 2 days: 8 h fit only with the spare room, which is no broken rule (level 0)."""
    tight = task(1, 8, 1.6)
    sessions, shortfalls = plan([tight], spare_share=0.2)
    assert shortfalls == {} and broken(sessions) == set()
    [risk] = risks([tight], spare_share=0.2)
    assert risk.state == DeadlineState.tight and 0.8 < risk.coefficient <= 1


@pytest.mark.parametrize(
    ("hours", "changes", "expected"),
    [
        (5, {"max_hours_per_day": 10, "daily_rest_intervals": LUNCH}, PlanRule.rest_time),
        (6, {"max_hours_per_day": 4}, PlanRule.long_day),
    ],
)
def test_the_rule_that_helps_is_broken(hours, changes, expected):
    """Only today until 14:00 (or 22:00): the one rule that stands in the way gives way."""
    days = 6 / 24 if expected == PlanRule.rest_time else 14 / 24
    sessions, _ = plan([task(1, hours, days)], **changes)
    assert expected in broken(sessions)
    assert max(map(ORDER.index, broken(sessions))) == ORDER.index(expected)


def test_class_buffer_gives_way_before_rest_time():
    """The time around classes is the milder loss (R51)."""
    slots = [slot(1, 0, 8, 14), slot(2, 0, 8, 9, kind="class")]
    sessions, shortfalls = plan(
        [task(1, 2, 6 / 24)], slots=slots, daily_rest_intervals=LUNCH, class_buffer_hours=2
    )
    assert shortfalls == {}
    assert broken(sessions) == {PlanRule.class_buffer}


def test_a_rest_day_is_the_last_resort():
    """Tuesday is a rest day. It is used only when today, even as a long day, is not enough, only
    for the work in danger, and never after its deadline."""
    changes = {"rest_weekdays": [1], "max_hours_per_day": 4}
    sessions, shortfalls = plan([task(1, 7, 1.6), task(2, 3, 9, 2)], **changes)
    assert shortfalls == {} and PlanRule.rest_day not in broken(sessions)
    assert PlanRule.long_day in broken(sessions)
    sessions, shortfalls = plan([task(1, 12, 1.6), task(2, 3, 9, 2)], **changes)
    assert shortfalls == {}
    tuesday = [s for s in sessions if s.on_date == TODAY + timedelta(days=1)]
    assert tuesday and {s.task_id for s in tuesday} == {1}
    assert all(PlanRule.rest_day in s.rules_broken for s in tuesday)
    assert all(not s.rules_broken for s in sessions if s.task_id == 2)


def test_an_exam_uses_its_buffer_day_and_says_so():
    """The day before the exam is taken when the work does not fit without it (level 1)."""
    exam = task(1, 7, 2, type=TaskType.exam)
    sessions, shortfalls = plan([exam], buffer_days_before_exam=1)
    assert shortfalls == {}
    late = [s for s in sessions if s.on_date >= TODAY + timedelta(days=1)]
    assert late and all(s.rules_broken == [PlanRule.exam_buffer] for s in late)


def test_same_subject_is_told_only_for_a_deadline_in_danger():
    """Two tasks of one Course in a row is no news in a calm week (R25 is soft)."""
    calm, _ = plan([task(1, 2, 6), task(2, 2, 6)], spare_share=0.2)
    assert broken(calm) == set()
    tight, _ = plan([task(1, 4, 1.6), task(2, 4, 1.6)], spare_share=0.2)
    assert broken(tight) == {PlanRule.same_subject}


# --- R36: the student refuses a rule -----------------------------------------------------------


def test_a_refused_rule_is_never_broken():
    """ "Not my Tuesday": the next level is tried, and what does not fit is a warning."""
    work_to_do = [task(1, 12, 1.6)]
    changes = {"rest_weekdays": [1], "refused_rules": [PlanRule.rest_day]}
    sessions, shortfalls = plan(work_to_do, **changes)
    assert {s.on_date for s in sessions} == {TODAY}
    assert shortfalls == {"task:1": pytest.approx(4)}
    [risk] = risks(work_to_do, **changes)
    assert risk.state == DeadlineState.impossible and risk.missing_minutes == 240


def test_refusing_every_rule_plans_like_before():
    """Nothing is ever broken then."""
    sessions, shortfalls = plan([task(1, 12, 1.6), task(2, 6, 1.6)], refused_rules=ORDER)
    assert broken(sessions) == set() and shortfalls


# --- R54: impossible deadlines -----------------------------------------------------------------


def test_impossible_is_seen_weeks_ahead():
    """A deadline after the 14 planned days already warns when its work can never fit."""
    [far] = risks([task(1, 100, 20)], rest_weekdays=[1, 2, 3, 4, 5, 6])
    assert far.state != DeadlineState.impossible  # 8 h on rest days would still do
    refused = {"rest_weekdays": [1, 2, 3, 4, 5, 6], "refused_rules": [PlanRule.rest_day]}
    [far] = risks([task(1, 100, 20)], **refused)
    assert far.state == DeadlineState.impossible and far.missing_minutes > 60 * 60
    assert far.coefficient > 1


def test_the_coefficient_counts_the_work_due_before():
    """Two tasks due on one day are short of time together, not each alone."""
    one = risks([task(1, 6, 2)])
    both = risks([task(1, 6, 2), task(2, 6, 2, 2)])
    assert one[0].coefficient < 1 < both[1].coefficient
    assert risks([task(1, 6, 2, optional=True)]) == []


def test_no_time_left_is_a_number_too():
    """A deadline without any free time before it."""
    [risk] = risks([task(1, 2, 0.4)], slots=[slot(1, 3, 8, 12)])
    assert risk.coefficient == scheduler.NO_TIME_RISK
    assert risk.state == DeadlineState.impossible


# --- The caps and everything that never breaks (R52, R55) ---------------------------------------


@pytest.mark.parametrize("seed", range(60))
def test_limits_hold_in_overloaded_weeks(seed: int):
    """Random full weeks: the caps hold, hard rules never break, and every broken rule is told."""
    rng = random.Random(seed)
    slots = list(ALL_DAY)
    for n, day in enumerate(rng.sample(range(7), 4)):
        start = rng.choice((8, 9, 13, 15))
        kind = rng.choice((SlotKind.class_time, SlotKind.busy)).value
        slots.append(slot(20 + n, day, start, start + 2, kind=kind))
    chosen = StudyPreferences(
        user_id=1,
        session_minutes=rng.choice((45, 60, 90)),
        break_minutes=rng.choice((0, 10, 20)),
        max_hours_per_day=rng.choice((2, 4, 6)),
        rest_weekdays=rng.sample(range(7), rng.randint(0, 2)),
        refused_rules=rng.sample(ORDER, rng.randint(0, 2)),
        preferred_start=time(8),
        preferred_end=time(22),
    )
    tasks = [
        task(
            *(n, rng.randint(2, 14), rng.uniform(0.5, 9), rng.randint(1, 3)),
            type=rng.choice(list(TaskType)),
        )
        for n in range(1, 8)
    ]
    items = work.work_items(tasks, [], [])
    sessions, shortfalls = scheduler.plan_work(NOW, items, slots, chosen, [], tz=TZ)
    again, _ = scheduler.plan_work(NOW, items[::-1], slots[::-1], chosen, [], tz=TZ)
    assert sessions == again  # R46
    by_id = {t.id: t for t in tasks}
    assert not broken(sessions) & set(chosen.refused_rules)
    planned = {t.id: 0 for t in tasks}
    for day, missions in by_day(sessions).items():
        total = sum(map(work.length, missions))
        long_day = any(PlanRule.long_day in s.rules_broken for s in missions)
        usual = chosen.max_hours_per_day * 60
        assert total <= (max(usual, scheduler.MAX_DAY_CAP) if long_day else usual)
        run = 0
        shorter = any(PlanRule.short_break in s.rules_broken for s in missions)
        for n, s in enumerate(missions):
            start, end = minute(s.start), minute(s.end)
            planned[s.task_id] += end - start
            assert 30 <= end - start <= 120 and start % 15 == end % 15 == 0
            assert end <= minute(time(22)) and start >= minute(time(8))
            due = by_id[s.task_id].deadline
            assert due.date() > day or (due.date() == day and end <= minute(due.time()))
            gap = start - minute(missions[n - 1].end) if n else 999
            assert gap >= min(chosen.break_minutes, scheduler.MIN_BREAK_CAP)
            run = end - start + (run if gap < scheduler.LONG_BREAK_MIN else 0)
            most = scheduler.MAX_NONSTOP_CAP if shorter else scheduler.MAX_CONTINUOUS_MIN
            assert run <= most
            if gap < chosen.break_minutes:
                assert PlanRule.short_break in {*s.rules_broken, *missions[n - 1].rules_broken}
            blocks = [(x.start, x.end, x.kind) for x in slots if x.weekday == day.weekday()]
            for a, b, kind in blocks:
                if kind == SlotKind.free:
                    continue
                assert end <= minute(a) or minute(b) <= start  # class and busy time
                near = kind == SlotKind.class_time and (
                    minute(a) - 120 < end and start < minute(b) + 120
                )
                assert not near or PlanRule.class_buffer in s.rules_broken
            rests = any(a < end and start < b for a, b in scheduler.AUTO_REST_INTERVALS)
            assert rests == (PlanRule.rest_time in s.rules_broken)
            rest_day = day.weekday() in chosen.rest_weekdays
            assert rest_day == (PlanRule.rest_day in s.rules_broken)
    for t in tasks:  # nothing is lost: planned or reported (R45)
        missing = shortfalls.get(f"task:{t.id}", 0) * 60
        assert planned[t.id] + missing == pytest.approx(t.est_hours * 60, abs=1)


# --- Replans -----------------------------------------------------------------------------------


def test_a_replan_prefers_todays_free_time_to_broken_rules():
    """A task due tomorrow: the free hours of today come before a longer day tomorrow (R49)."""
    items = work.work_items([task(1, 6, 1.5)], [], [])
    sessions, shortfalls = scheduler.replan_work(NOW, items, ALL_DAY, prefs(), [], [], tz=TZ)
    assert shortfalls == {} and broken(sessions) == set()
    assert {s.on_date for s in sessions} == {TODAY, TODAY + timedelta(days=1)}


def test_the_rule_is_kept_again_when_the_work_shrinks():
    """Rules are only broken for as long as they have to be."""
    tasks = [task(1, 12, 1.6)]
    items = work.work_items(tasks, [], [])
    chosen = prefs(rest_weekdays=[1])
    first, _ = scheduler.plan_work(NOW, items, ALL_DAY, chosen, [], tz=TZ)
    assert PlanRule.rest_day in broken(first)
    fewer = work.work_items([task(1, 3, 1.6)], [], [])
    after, _ = scheduler.replan_work(
        NOW, fewer, ALL_DAY, chosen, [], [s for s in first if s.on_date == TODAY], tz=TZ
    )
    assert all(s.on_date == TODAY for s in after)


# --- R39: reviews give way ---------------------------------------------------------------------


def review(asset: int, days: float) -> WorkItem:
    return WorkItem(
        key=f"review:{asset}",
        kind=SessionKind.weak_review,
        book_id=5,
        subject="course:9",
        title="Pointers",
        deadline=NOW + timedelta(days=days),
        minutes=30,
        parts=[WorkPart(asset_id=asset, minutes=30)],
    )


def plan_with_review(*tasks):
    items = [*work.work_items(list(tasks), [], []), review(7, 1.6)]
    return scheduler.plan_work(NOW, items, ALL_DAY, prefs(), [], tz=TZ)


def test_a_review_is_planned_in_time():
    """30 minutes on the weak asset before its date, next to other work."""
    sessions, shortfalls = plan_with_review(task(1, 10, 8))
    [found] = [s for s in sessions if s.kind == SessionKind.weak_review]
    assert found.asset_id == 7 and work.length(found) == 30 and shortfalls == {}
    assert found.on_date <= TODAY + timedelta(days=1)


def test_a_review_never_costs_a_deadline():
    """When time is short the review is left out, without breaking a rule for it."""
    sessions, shortfalls = plan_with_review(task(1, 8, 1.6))
    assert shortfalls == {} and broken(sessions) == set()
    assert all(s.kind == SessionKind.task for s in sessions)


# --- R33: in-between targets -------------------------------------------------------------------


def test_big_far_work_gets_targets():
    """A quarter of the work after a quarter of the time; small or near work has none."""
    big = task(1, 8, 20, hours_done=3)
    [risk] = risks([big])
    assert [t.percent for t in risk.targets] == [25, 50, 75]
    assert [t.on_date for t in risk.targets] == [TODAY + timedelta(days=n) for n in (5, 10, 15)]
    assert [t.done for t in risk.targets] == [True, False, False]
    assert risks([task(1, 4, 20)])[0].targets == []
    assert risks([task(1, 8, 5)])[0].targets == []


def test_books_have_a_risk_too():
    """A chosen Book with a deadline is watched like a task; one without is not."""
    [risk] = risks(books=[book(3, 60, 60, days=5), book(4, 60)])
    assert (risk.book_id, risk.task_id, risk.minutes_left) == (3, None, 120)


# --- D16: this week's load ---------------------------------------------------------------------


def test_load_changes_this_week_only():
    """× 0.85 plans less until Sunday; next week is planned as usual."""
    items = work.work_items([task(1, 30, 13)], [], [])

    chosen = prefs(spare_share=0.2, session_minutes=30)

    def minutes(load: float) -> dict[date, int]:
        found, _ = scheduler.plan_work(NOW, items, ALL_DAY, chosen, [], tz=TZ, load=load)
        return {day: sum(map(work.length, ms)) for day, ms in by_day(found).items()}

    usual, less, more = minutes(1), minutes(0.85), minutes(1.1)
    wednesday, next_tuesday = TODAY + timedelta(days=2), TODAY + timedelta(days=8)
    assert less[wednesday] < usual[wednesday] < more[wednesday]
    assert less[next_tuesday] == usual[next_tuesday]
