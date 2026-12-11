"""A21 part 2 (v2 WP07): does a right answer show knowledge, or luck? Pure functions.

Spec: docs/v2/04 Algorithms/A21 Effort and luck checks.md. The result is a list of flags and a
credit weight: how much the answer counts for mastery (A08) and stars (A15).
"""

from src.models.schemas import AnswerFlag, Certainty, QuestionType

RAPID_SHARE, RAPID_MAX_S = 0.2, 10
LUCK_P = 0.3  # the student was expected to fail, and did not
NOT_SURE = LUCKY = 0.5
MIN_WEIGHT = 0.3  # doubts are not stacked below this
READ_WPM = 238
THINK_S = {  # seconds to think and answer after reading, before real times are known
    QuestionType.true_false: 6,
    QuestionType.multiple_choice: 10,
    QuestionType.fill_blank: 12,
    QuestionType.short_answer: 40,
    QuestionType.essay: 240,
}
# Chance to be right without knowing: it makes an existing doubt heavier.
CHANCE = {QuestionType.true_false: 0.5, QuestionType.multiple_choice: 0.25}


def usual_seconds(qtype: QuestionType, words: int, seen_ms: list[int] | None = None) -> float:
    """Normal answer time: the median of earlier answers, or from the question's length while
    there are fewer than five."""
    times = sorted(seen_ms or [])
    if len(times) >= 5:
        middle = len(times) // 2
        median = times[middle] if len(times) % 2 else (times[middle - 1] + times[middle]) / 2
        return median / 1000
    return words / READ_WPM * 60 + THINK_S[qtype]


def judge(
    credit: float,
    certainty: Certainty | None,
    qtype: QuestionType,
    *,
    time_ms: int | None = None,
    usual_s: float | None = None,
    expected: float | None = None,
) -> tuple[list[AnswerFlag], float]:
    """(flags, credit weight) of one graded answer. `expected` = chance of success A08 foresaw.
    A wrong answer always counts fully: only a right one can be luck."""
    if certainty == Certainty.dont_know:
        return [AnswerFlag.dont_know], 1.0
    if time_ms is not None and usual_s is not None:
        if time_ms / 1000 < min(RAPID_MAX_S, RAPID_SHARE * usual_s):
            return [AnswerFlag.rapid_guess], 0.0
    if credit < 0.75:
        return [], 1.0
    weight, flags = 1.0, []
    if certainty == Certainty.not_sure:
        weight *= NOT_SURE
    if expected is not None and expected < LUCK_P:
        weight *= LUCKY
    if weight < 1:
        flags = [AnswerFlag.maybe_luck]
        weight *= 1 - CHANCE.get(qtype, 0) / 2
    return flags, round(max(MIN_WEIGHT, weight), 3)
