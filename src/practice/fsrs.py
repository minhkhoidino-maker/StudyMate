"""FSRS spaced repetition, written from the published FSRS-4.5 formulas (A14, v2 WP15). Pure.

A card has a stability S (days until recall drops to 90 %) and a difficulty D (1–10). After each
review with a grade 1 again · 2 hard · 3 good · 4 easy, S and D change and the card is due again
when recall would fall to `RETENTION`. The default weights are FSRS-4.5's.
"""

import math
from datetime import datetime, timedelta

from src.models.schemas import CardState

W = (
    0.4872, 1.4003, 3.7145, 13.8206, 5.1618, 1.2298, 0.8975, 0.031, 1.6474, 0.1367, 1.0461,
    2.1072, 0.0793, 0.3246, 1.587, 0.2272, 2.8755,
)  # fmt: skip
DECAY = -0.5
FACTOR = 19 / 81  # so that recall is 90 % after S days
RETENTION = 0.9
MAX_DAYS = 365
AGAIN, HARD, GOOD, EASY = 1, 2, 3, 4


def grade_of(credit: float, sure: bool | None = None, fast: bool = False) -> int:
    """A graded answer as an FSRS grade: wrong → again, half right → hard, right → good, right,
    sure and fast → easy."""
    if credit < 0.5:
        return AGAIN
    if credit < 0.8:
        return HARD
    return EASY if sure and fast else GOOD


def recall(stability: float, days: float) -> float:
    """Probability to remember after `days` without review."""
    if stability <= 0:
        return 0.0
    return (1 + FACTOR * max(days, 0) / stability) ** DECAY


def interval(stability: float) -> int:
    """Days until recall falls to RETENTION (at least one day)."""
    days = stability / FACTOR * (RETENTION ** (1 / DECAY) - 1)
    return max(1, min(MAX_DAYS, round(days)))


def _start_difficulty(grade: int) -> float:
    return W[4] - (grade - 3) * W[5]  # FSRS-4.5: D0(G) = w4 − (G − 3)·w5


def _clamp(d: float) -> float:
    return max(1.0, min(10.0, d))


def review(
    state: CardState,
    stability: float,
    difficulty: float,
    last: datetime | None,
    now: datetime,
    grade: int,
) -> tuple[CardState, float, float, datetime]:
    """One review: (state, stability, difficulty, due) after it."""
    if state == CardState.new or stability <= 0:
        s = W[grade - 1]
        d = _clamp(_start_difficulty(grade))
        new_state = CardState.learning if grade == AGAIN else CardState.review
    else:
        days = (now - last).total_seconds() / 86400 if last else 0.0
        r = recall(stability, days)
        d = difficulty - W[6] * (grade - 3)
        d = _clamp(W[7] * _start_difficulty(EASY) + (1 - W[7]) * d)
        if grade == AGAIN:
            s = (
                W[11]
                * difficulty ** (-W[12])
                * ((stability + 1) ** W[13] - 1)
                * math.exp(W[14] * (1 - r))
            )
            s = min(s, stability)
            new_state = CardState.relearning
        else:
            bonus = W[15] if grade == HARD else W[16] if grade == EASY else 1.0
            s = stability * (
                1
                + math.exp(W[8])
                * (11 - difficulty)
                * stability ** (-W[9])
                * (math.exp(W[10] * (1 - r)) - 1)
                * bonus
            )
            new_state = CardState.review
    due = now + (timedelta(minutes=10) if grade == AGAIN else timedelta(days=interval(s)))
    return new_state, round(s, 4), round(d, 4), due
