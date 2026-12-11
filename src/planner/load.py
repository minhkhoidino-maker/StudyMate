"""This week's load from the last two weeks (A04 feedback loop, decision D16). Pure functions."""

from src.models.schemas import StarLabel

LOAD_DOWN, LOAD_UP = 0.85, 1.10
KEEP_MIN = 0.9  # share of the missions done before the load may grow


def week_load(labels: list[StarLabel], keep_rate: float | None) -> float:
    """Two low weeks in a row: a smaller plan the student can keep. Two excellent ones, with the
    plan kept: a bit more. `labels` = the last two full weeks, `keep_rate` = missions done ÷
    missions planned in them."""
    if len(labels) < 2:
        return 1
    if all(label == StarLabel.low for label in labels):
        return LOAD_DOWN
    if all(label == StarLabel.excellent for label in labels) and (keep_rate or 0) >= KEEP_MIN:
        return LOAD_UP
    return 1
