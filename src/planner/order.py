"""What the student likes to do first (A05, R57). Pure functions only.

Every time a mission is done before one that was planned earlier that day, we keep the pair. A small
pairwise model (logistic regression on the difference of the two sides, the same idea as
Bradley–Terry) learns how much this student likes a Course, a task type, a Course in the morning …
The planner multiplies its score by it, within narrow limits, and only while no deadline is in
danger.
"""

from collections.abc import Callable
from math import exp
from typing import Literal

from src.models.schemas import OrderPair, OrderSide, Priority, SessionKind, WorkItem

PREF_MIN, PREF_MAX = 0.85, 1.2  # how far the learned order may move a score
MIN_PAIRS = 10  # fewer observations change nothing
LAST_PAIRS = 200  # older habits are forgotten
STEPS, RATE, SHRINK = 200, 0.5, 0.05  # gradient descent; SHRINK keeps rare features near zero
SUGGEST_SHARE, SUGGEST_WINDOW = 0.7, 10
SUGGEST_COOLDOWN_DAYS = 14
RANK = {Priority.low: 0, Priority.normal: 1, Priority.high: 2}
SOON_HOURS = 48

PartOfDay = Literal["morning", "afternoon", "evening"]


def part_of_day(hour: int) -> PartOfDay:
    """The part of the day a mission is done in."""
    return "morning" if hour < 12 else "afternoon" if hour < 18 else "evening"


def side_of(item: WorkItem, hours_left: float | None) -> OrderSide:
    """The features of one piece of work."""
    kind, _, number = item.subject.partition(":")
    return OrderSide(
        course_id=int(number) if kind == "course" else None,
        type=item.type if item.kind == SessionKind.task else None,
        priority=item.priority,
        hours_left=hours_left,
    )


def _features(side: OrderSide, part: str) -> set[str]:
    found = {f"type:{side.type.value}" if side.type else "book", f"priority:{side.priority.value}"}
    if side.course_id is not None:
        found |= {f"course:{side.course_id}", f"course:{side.course_id}@{part}"}
    if side.hours_left is not None and side.hours_left < SOON_HOURS:
        found.add("soon")
    return found


def learn(pairs: list[OrderPair]) -> dict[str, float]:
    """The weight of every feature, from the newest pairs; nothing below MIN_PAIRS. The same pairs
    always give the same weights (R46)."""
    if len(pairs) < MIN_PAIRS:
        return {}
    newest = sorted(pairs, key=lambda p: p.created_at)[-LAST_PAIRS:]
    rows = []
    for pair in newest:
        a, b = _features(pair.chosen, pair.part_of_day), _features(pair.over, pair.part_of_day)
        rows.append((sorted(a - b), sorted(b - a)))
    weights = {name: 0.0 for one, two in rows for name in (*one, *two)}
    for _ in range(STEPS):
        slope = dict.fromkeys(weights, 0.0)
        for liked, other in rows:
            edge = sum(weights[n] for n in liked) - sum(weights[n] for n in other)
            surprise = 1 / (1 + exp(edge))
            for name in liked:
                slope[name] += surprise
            for name in other:
                slope[name] -= surprise
        for name in weights:
            weights[name] += RATE * (slope[name] / len(rows) - SHRINK * weights[name])
    return weights


def preference(pairs: list[OrderPair]) -> Callable[[WorkItem, int], float] | None:
    """The planner's multiplier for (work, hour of the day), between PREF_MIN and PREF_MAX; None
    while too little is known. More observations, more trust."""
    weights = learn(pairs)
    if not weights:
        return None
    trust = len(pairs) / (len(pairs) + MIN_PAIRS)

    def liked(item: WorkItem, hour: int) -> float:
        names = _features(side_of(item, None), part_of_day(hour))
        value = exp(trust * sum(weights.get(name, 0) for name in names))
        return min(max(value, PREF_MIN), PREF_MAX)

    return liked


def often_first(pairs: list[OrderPair], course_id: int) -> tuple[int, int] | None:
    """(times first, chances) when the Course was done first in at least SUGGEST_SHARE of its last
    SUGGEST_WINDOW chances, without a higher priority being the reason; else None."""
    chances = [
        p
        for p in sorted(pairs, key=lambda p: p.created_at)
        if (p.chosen.course_id == course_id) != (p.over.course_id == course_id)
    ][-SUGGEST_WINDOW:]
    first = sum(
        p.chosen.course_id == course_id and RANK[p.chosen.priority] <= RANK[p.over.priority]
        for p in chances
    )
    if len(chances) < SUGGEST_WINDOW or first < SUGGEST_SHARE * SUGGEST_WINDOW:
        return None
    return first, len(chances)
