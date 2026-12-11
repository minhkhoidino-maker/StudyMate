"""A15 star rules (v2 WP09): how many stars each learning action is worth. Pure functions.

Spec: docs/v2/04 Algorithms/A15 Star rewards.md. The numbers are the spec's starting values; the
persona benchmark (`eval/v2/a15_personas.py`) checks them. `stars.award` applies them."""

from src.models.schemas import StarAction

# Stars per 10 measured minutes. The spec starts at 1, but A01 measures reading and review time: a
# note of 600 words is 4 minutes, so almost every asset would earn 0 (eval/v2/reports/A15.md).
ASSET_K = 10.0
ASSET_MAX = 10
ASSET_MIN_LENGTH = 30  # words
ANSWER_BASE = 0.5  # a right answer at level 1
MIN_ANSWERED = 3  # an exam with fewer real answers earns nothing
REPEAT_COOLDOWN_H = 24  # the same question again earns nothing
SESSION_BASE = 2
WEAK_CLEARED = 3
WEAK_CLEARED_DAYS = 30
# Stars a day per group of actions. Missions have no cap in the spec; 8 a day is more than the plan
# can hold, so the cap only stops someone from ticking sessions made for it.
DAILY_CAPS: list[tuple[frozenset[StarAction], float]] = [
    (frozenset({StarAction.asset_created, StarAction.asset_grown}), 40),
    (frozenset({StarAction.answer_correct}), 60),
    (frozenset({StarAction.mission_done}), 8 * SESSION_BASE),
]


def size_stars(minutes: float, words: int) -> int:
    """Stars an asset, lesson or unit of this measured size is worth in all."""
    if words < ASSET_MIN_LENGTH:
        return 0
    return min(ASSET_MAX, int(ASSET_K * minutes / 10 + 0.5))


def growth_stars(
    minutes: float,
    words: int,
    before_minutes: float,
    before_words: int,
    effort: float,
    given: float,
) -> float:
    """Stars for the new part of an asset. `given` = what it already earned: making it shorter and
    longer again never earns twice, and together an asset stays under ASSET_MAX."""
    worth = size_stars(minutes, words)
    grown = worth - size_stars(before_minutes, before_words)
    return round(max(0.0, min(grown * effort, worth - given)), 2)


def answer_stars(level: int, credit: float, weight: float) -> float:
    """Stars for one answer: harder questions more, partial credit and likely luck less (A21)."""
    return round(ANSWER_BASE * level * credit * weight, 2)


def exam_stars(star_value: float | None, score: float, answered: int) -> float:
    """An exam's star value (A09) times the score, nothing for a nearly empty one."""
    if not star_value or answered < MIN_ANSWERED:
        return 0.0
    return round(star_value * score / 100, 2)


def capped(action: StarAction, amount: float, today: dict[StarAction, float]) -> float:
    """What is left of the day's cap for this kind of action."""
    for group, cap in DAILY_CAPS:
        if action in group:
            earned = sum(today.get(one, 0) for one in group)
            return round(max(0.0, min(amount, cap - earned)), 2)
    return amount
