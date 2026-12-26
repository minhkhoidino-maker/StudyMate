"""A04 star milestones (v2 WP09): what a day's or a week's stars mean. Pure functions.

Spec: docs/v2/04 Algorithms/A04 Star milestones.md. Thresholds are the 25th / 60th / 90th percentile
of days with learning; each student's own levels are blended with the general ones."""

from collections.abc import Callable
from datetime import date, timedelta

from src.models.schemas import StarLabel

CUTS = (0.25, 0.60, 0.90)
TRUST = 14  # days of one's own data that weigh as much as the general levels
MIN_REAL_DAYS = 200  # before the app has this many real days, the general levels are simulated
MAX_CHANGE = 0.15
WINDOW_DAYS = 28
# From 30 simulated days of four personas: `python -m eval.v2.a15_personas`. Run it again and copy
# the numbers when a rule in star_rules.py changes.
BASE_DAY = (11.0, 27.0, 51.0)
BASE_WEEK = (18.0, 100.0, 230.0)
LABELS = (StarLabel.low, StarLabel.normal, StarLabel.good, StarLabel.excellent)

Levels = tuple[float, float, float]


def percentile(values: list[float], share: float) -> float:
    """Linear percentile of unsorted values."""
    ordered = sorted(values)
    at = share * (len(ordered) - 1)
    low = int(at)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (at - low)


def _rising(levels: list[float]) -> Levels:
    """Strictly increasing and above zero, so every label can be reached."""
    out: list[float] = []
    for value in levels:
        out.append(round(max(value, 1.0, out[-1] + 1 if out else 0), 1))
    return out[0], out[1], out[2]


def levels(
    own: list[float], base: Levels, before: Levels | None = None, trust: float = TRUST
) -> Levels:
    """Thresholds from one's own totals (days or weeks with learning) and the general ones; they
    move at most 15 % from the last ones. `trust` = how many own totals weigh as much as `base`."""
    n = len(own)
    blended = [
        (trust * general + n * (percentile(own, cut) if own else 0)) / (trust + n)
        for general, cut in zip(base, CUTS, strict=True)
    ]
    if before is not None:
        blended = [
            min(max(new, old * (1 - MAX_CHANGE)), old * (1 + MAX_CHANGE))
            for new, old in zip(blended, before, strict=True)
        ]
    return _rising(blended)


def label(stars: float, cuts: Levels) -> StarLabel:
    """The label of a day or week. Without any star it is never above the lowest one."""
    return LABELS[sum(stars >= cut for cut in cuts)] if stars > 0 else StarLabel.low


def streak(
    totals: dict[date, float],
    normal: Callable[[date], float],
    rests: Callable[[date], bool],
    today: date,
) -> int:
    """Days in a row that reached "normal" (`normal(day)` = the threshold of that day). A rest day
    neither grows nor breaks it, and today breaks nothing until it is over."""
    count, day = 0, today
    first = min(totals, default=today)
    while day >= first:
        if not rests(day):
            if totals.get(day, 0) >= normal(day):
                count += 1
            elif day != today:
                break
        day -= timedelta(days=1)
    return count
