"""Benchmark of the A05 planner (v2 WP10, WP11): the v2 rules against the planner before them.

Usage: python -m eval.v2.a05_planner [--seed 1] [--students 60] [--why]
(no AI, no network, no database). `--why` allows one more broken rule at a time at the heavy load.

The old planner is read from git (commit OLD). Invented students study three weeks with both: they
skip some missions and get new tasks on the way; every change is followed by a replan. All the
numbers about the students are chosen by hand, below."""

import argparse
import random
import subprocess
import time as clock
import types
from datetime import date, datetime, time, timedelta
from itertools import pairwise
from statistics import mean
from zoneinfo import ZoneInfo

from src.models.schemas import (
    DeadlineState,
    FreeSlot,
    PlanRule,
    Priority,
    SessionStatus,
    SlotKind,
    StudyPreferences,
    StudySession,
    Task,
    TaskStatus,
    TaskType,
)
from src.planner import scheduler, work

OLD = "168ef1d"  # the last commit before WP10
TZ = ZoneInfo("Asia/Ho_Chi_Minh")
START = datetime(2026, 11, 2, 7, 0, tzinfo=TZ)  # a Monday
DAYS = 21
HOURS = {TaskType.assignment: 5, TaskType.lab: 3, TaskType.quiz: 2, TaskType.exam: 8}
# first = tasks at the start, new = chance of a new task per day, skip = chance to miss a mission
LOADS = {
    "light": {"first": 3, "new": 0.2, "skip": 0.1},
    "normal": {"first": 5, "new": 0.35, "skip": 0.2},
    "heavy": {"first": 8, "new": 0.55, "skip": 0.25},
}


def old_scheduler() -> types.ModuleType:
    """The planner module as it was before WP10."""
    command = ["git", "show", f"{OLD}:src/planner/scheduler.py"]
    source = subprocess.run(command, capture_output=True, check=True).stdout.decode("utf-8")
    module = types.ModuleType("old_scheduler")
    exec(compile(source, "old_scheduler.py", "exec"), module.__dict__)  # noqa: S102 - our own code
    return module


def new_task(rng: random.Random, id: int, now: datetime) -> Task:
    """A task of one of four courses, due in 3 to 12 days at 23:00 or in the morning."""
    kind = rng.choices(list(HOURS), weights=(4, 3, 3, 1))[0]
    due = now.date() + timedelta(days=rng.randint(3, 12))
    return Task(
        id=id,
        user_id=1,
        course_id=rng.randint(1, 4),
        title=f"T{id}",
        type=kind,
        deadline=datetime.combine(due, time(rng.choice((8, 23))), tzinfo=TZ),
        est_hours=max(1, round(HOURS[kind] * rng.uniform(0.6, 1.5) * 2) / 2),
        priority=rng.choice(list(Priority)),
        created_at=now,
    )


def week(rng: random.Random) -> list[FreeSlot]:
    """Free every day 08:00–22:00, with five classes of two or three hours."""
    slots = [
        FreeSlot(id=d + 1, user_id=1, kind="free", weekday=d, start=time(8), end=time(22))
        for d in range(7)
    ]
    for n, day in enumerate(rng.sample(range(6), 5)):
        start = rng.choice((8, 9, 13, 14))
        end = time(start + rng.choice((2, 3)))
        kind = SlotKind.class_time
        slots.append(
            FreeSlot(id=20 + n, user_id=1, kind=kind, weekday=day, start=time(start), end=end)
        )
    return slots


def is_fixed(s: StudySession, now: datetime) -> bool:
    return s.status != SessionStatus.planned or ends(s) <= now


def ends(s: StudySession) -> datetime:
    return datetime.combine(s.on_date, s.end, tzinfo=TZ)


def plan_old(module, now, tasks, slots, prefs, sessions):
    """What the student got before: everything from now on was planned again."""
    fixed = [s for s in sessions if is_fixed(s, now)]
    return module.build_plan(now, tasks, slots, prefs, fixed, tz=TZ)[0]


def plan_new(_, now, tasks, slots, prefs, sessions):
    """The v2 replan: today stays, new sessions start tomorrow (R44). The first plan starts now."""
    items = work.work_items(tasks, [], sessions)
    if not sessions:
        return scheduler.plan_work(now, items, slots, prefs, [], tz=TZ)[0]
    keys = {i.key for i in items}
    kept = [s for s in sessions if is_fixed(s, now)]
    todays = [
        s
        for s in sessions
        if s not in kept and s.on_date == now.date() and work.session_key(s) in keys
    ]
    return scheduler.replan_work(now, items, slots, prefs, kept, todays, tz=TZ)[0]


def keeping(*rules: PlanRule):
    """v2 for a student who refuses these rules (R36), for `--why`."""

    def plan(_, now, tasks, slots, prefs, sessions):
        strict = prefs.model_copy(update={"refused_rules": list(rules)})
        return plan_new(_, now, tasks, slots, strict, sessions)

    return plan


LEVELS = scheduler.OPENS_TIME  # the mildest first
WHY = {"before": plan_old, "v2, no rule broken": keeping(*LEVELS)}
WHY |= {f"v2, up to {LEVELS[n].value}": keeping(*LEVELS[n + 1 :]) for n in range(len(LEVELS))}


def minute(t: time) -> int:
    return t.hour * 60 + t.minute


def quality(sessions: list[StudySession], tasks: list[Task]) -> dict[str, list[float]]:
    """Per day of a plan: pairs of one course in a row, longest study in a row, minutes."""
    course = {t.id: t.course_id for t in tasks}
    days: dict[date, list[StudySession]] = {}
    for s in sessions:
        days.setdefault(s.on_date, []).append(s)
    found: dict[str, list[float]] = {"pairs": [], "in_a_row": [], "minutes": []}
    for missions in days.values():
        missions.sort(key=lambda s: s.start)
        for one, two in pairwise(missions):
            same = one.task_id != two.task_id and course[one.task_id] == course[two.task_id]
            found["pairs"].append(same)
        longest = run = work.length(missions[0])
        for one, two in pairwise(missions):
            gap = minute(two.start) - minute(one.end)
            run = (run if gap < scheduler.LONG_BREAK_MIN else 0) + work.length(two)
            longest = max(longest, run)
        found["in_a_row"].append(longest)
        found["minutes"].append(sum(map(work.length, missions)))
    return found


def study(plan, module, seed: int, load: dict) -> dict[str, list[float]]:
    """One student, three weeks. The same seed gives both planners the same tasks and classes."""
    rng, luck = random.Random(seed), random.Random(seed + 10_000)
    slots = week(rng)
    prefs = StudyPreferences(user_id=1, preferred_start=time(8), preferred_end=time(22))
    tasks = [new_task(rng, n + 1, START) for n in range(load["first"])]
    coming = [(rng.random() < load["new"], rng.randint(0, 10**9)) for _ in range(DAYS)]
    sessions = plan(module, START, tasks, slots, prefs, [])
    found = quality(sessions, tasks)
    found |= {"moved": [], "today": [], "ms": []}
    warned: dict[int, datetime] = {}  # task → when the plan first said "impossible"

    by_id = {t.id: t for t in tasks}

    def warn(now: datetime, open_tasks: list[Task]) -> None:
        """The deadline check of v2 on the new plan (R54)."""
        items = work.work_items(open_tasks, [], [])
        ahead = [s for s in sessions if not is_fixed(s, now)]
        short = {
            i.key: (left - planned) / 60
            for i in items
            if (left := i.minutes)
            > (planned := sum(work.length(s) for s in ahead if work.session_key(s) == i.key))
            and i.deadline < now + timedelta(days=14)
        }
        for risk in scheduler.deadline_risks(now, items, slots, prefs, sessions, short, tz=TZ):
            if risk.state == DeadlineState.impossible:
                warned.setdefault(risk.task_id, now)

    def again(now: datetime) -> None:
        """Replan after a change, and note what it moved."""
        nonlocal sessions
        for t in tasks:
            if t.hours_done >= t.est_hours or t.deadline <= now:
                t.status = TaskStatus.done
        open_tasks = [t for t in tasks if t.status != TaskStatus.done]
        began = clock.perf_counter()
        after = plan(module, now, open_tasks, slots, prefs, sessions)
        found["ms"].append((clock.perf_counter() - began) * 1000)
        before = [s for s in sessions if not is_fixed(s, now)]
        later = [s for s in after if not is_fixed(s, now)]
        pairs, removed, _ = work.match_sessions(before, later)
        same = sum((a.on_date, a.start, a.end) == (b.on_date, b.start, b.end) for a, b in pairs)
        found["moved"].append(len(pairs) + len(removed) - same)
        today = [(s.task_id, s.start, s.end) for s in before if s.on_date == now.date()]
        now_today = [(s.task_id, s.start, s.end) for s in later if s.on_date == now.date()]
        found["today"].append(sorted(today) != sorted(now_today))
        sessions = after
        if plan is plan_new:
            warn(now, open_tasks)

    def live(until: datetime) -> None:
        """Do or skip the missions one by one; a skipped one is planned again at once."""
        while True:
            waiting = [s for s in sessions if s.status == SessionStatus.planned]
            mission = min((s for s in waiting if ends(s) <= until), key=ends, default=None)
            if mission is None:
                return
            missed = luck.random() < load["skip"]
            status = SessionStatus.missed if missed else SessionStatus.done
            sessions[sessions.index(mission)] = mission.model_copy(update={"status": status})
            if missed:
                again(ends(mission))
            else:
                by_id[mission.task_id].hours_done += work.length(mission) / 60

    for day in range(DAYS):
        morning = START + timedelta(days=day)
        if day:
            again(morning)
        noon = morning + timedelta(hours=5)
        live(noon)
        arrives, seed_of_task = coming[day]
        if arrives:
            task = new_task(random.Random(seed_of_task), len(tasks) + 1, noon)
            tasks.append(task)
            by_id[task.id] = task
            again(noon)
        live(noon.replace(hour=23, minute=59))
    due = [t for t in tasks if t.deadline <= START + timedelta(days=DAYS)]
    found["met"] = [t.hours_done >= t.est_hours - 0.01 for t in due]
    found["missing"] = [sum(max(t.est_hours - t.hours_done, 0) for t in due)]
    late = [t for t in due if t.hours_done < t.est_hours - 0.01]
    found["warned"] = [t.id in warned for t in late]
    early = [(t.deadline - warned[t.id]).total_seconds() / 86400 for t in late if t.id in warned]
    found["days_before"] = early
    done = [s for s in sessions if s.status == SessionStatus.done]
    for rule in PlanRule:
        found[f"rule:{rule.value}"] = [work.length(s) * (rule in s.rules_broken) / 60 for s in done]
    found["hours"] = [work.length(s) / 60 for s in done]
    return found


def main() -> None:
    """Print one table: each load, old and new."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--students", type=int, default=60)
    parser.add_argument("--why", action="store_true")
    args = parser.parse_args()
    old = old_scheduler()
    if args.why:
        print("| Heavy load | Deadlines met | Hours missing per student |\n|---|---|---|")
        for label, plan in WHY.items():
            runs = [
                study(plan, old, args.seed * 1000 + n, LOADS["heavy"]) for n in range(args.students)
            ]
            met = mean(value for run in runs for value in run["met"])
            missing = mean(value for run in runs for value in run["missing"])
            print(f"| {label} | {met:.1%} | {missing:.2f} |")
        return
    print(
        "| Load | Planner | Deadlines met | Hours missing per student | Same course in a row "
        "| Longest study in a row (95 %) | Days over 80 % of the maximum | Sessions moved per "
        "replan | Replans that change today | ms per replan (median) |\n" + "|---" * 10 + "|"
    )
    told = []
    for name, load in LOADS.items():
        for label, plan in (("before", plan_old), ("v2", plan_new)):
            total: dict[str, list[float]] = {}
            for n in range(args.students):
                for key, values in study(plan, old, args.seed * 1000 + n, load).items():
                    total.setdefault(key, []).extend(values)
            full = mean(m > 0.8 * 240 for m in total["minutes"])
            print(
                f"| {name} | {label} | {mean(total['met']):.1%} | {mean(total['missing']):.2f} "
                f"| {mean(total['pairs']):.1%} "
                f"| {sorted(total['in_a_row'])[int(0.95 * len(total['in_a_row']))]:.0f} min "
                f"| {full:.0%} | {mean(total['moved']):.1f} | {mean(total['today']):.0%} "
                f"| {sorted(total['ms'])[len(total['ms']) // 2]:.0f} |"
            )
            if label == "v2":
                told.append((name, total))
    rules = [rule for rule in PlanRule if rule != PlanRule.spare_room]
    print("\nShare of the study hours that broke a rule (v2)\n\n| Load | ", end="")
    print(" | ".join(rule.value for rule in rules), "|\n|---" + "|---" * len(rules) + "|")
    for name, total in told:
        shares = [sum(total[f"rule:{rule.value}"]) / sum(total["hours"]) for rule in rules]
        print(f"| {name} | " + " | ".join(f"{share:.1%}" for share in shares) + " |")
    print("\nMissed deadlines that were announced (v2)\n")
    print("| Load | Missed | Announced | Days before the deadline (median) |\n|---|---|---|---|")
    for name, total in told:
        days = sorted(total["days_before"])
        median = f"{days[len(days) // 2]:.1f}" if days else "-"
        print(f"| {name} | {len(total['warned'])} | {sum(total['warned'])} | {median} |")


if __name__ == "__main__":
    main()
