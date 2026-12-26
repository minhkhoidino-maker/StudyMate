"""A09 exam difficulty (v2 WP08). Pure functions.

Spec: docs/v2/04 Algorithms/A09 Exam difficulty.md. A question's difficulty comes from real answers
when there are enough, otherwise from its source asset and its type; an exam's from its questions.
"""

from math import exp, log, log10

from src.models.schemas import Difficulty, QuestionType

TYPE_WEIGHT = {
    QuestionType.true_false: 0.6,
    QuestionType.multiple_choice: 0.8,
    QuestionType.fill_blank: 1.0,
    QuestionType.short_answer: 1.2,
    QuestionType.essay: 1.5,
}
MIN_ANSWERS_P = 10
LENGTH_FACTOR, TIME_FACTOR = 0.15, 0.1
LEVEL_CUTS = (0.2, 0.4, 0.6, 0.8)
EXAM_BASE = 3  # stars per level per 10 questions
PRIOR_ANSWERED = 10  # how many answered questions it takes to half trust their correction
TARGETS = {Difficulty.easy: 0.25, Difficulty.medium: 0.45, Difficulty.hard: 0.8}
# The 1–5 target level and the easy / medium / hard choice must not contradict each other
ALLOWED_LEVELS = {Difficulty.easy: (1, 3), Difficulty.medium: (2, 4), Difficulty.hard: (3, 5)}


def estimate(asset_difficulty: float, qtype: QuestionType) -> float:
    """Difficulty 0–1 of a question nobody has answered: its source and its type."""
    return max(0.0, min(1.0, asset_difficulty * TYPE_WEIGHT[qtype]))


def to_elo(difficulty: float) -> float:
    """The same difficulty on the Elo scale of A08 (0.5 → 0)."""
    inside = max(0.05, min(0.95, difficulty))
    return log(inside / (1 - inside))


def from_elo(value: float) -> float:
    """Elo difficulty back to 0–1."""
    return 1 / (1 + exp(-value))


def starting_elo(difficulty: float, residuals: list[float]) -> float:
    """First Elo of a new question: from its features, corrected by how far the estimates of the
    answered questions of the same type were off (`residuals`), little while there are few."""
    return round(to_elo(difficulty) + sum(residuals) / (len(residuals) + PRIOR_ANSWERED), 4)


def question_difficulty(estimated: float, credits: list[float]) -> tuple[float, bool]:
    """(difficulty 0–1, True when it comes from real answers)."""
    if len(credits) >= MIN_ANSWERS_P:
        return 1 - sum(credits) / len(credits), True
    return estimated, False


def exam_difficulty(questions: list[float], timed: bool) -> float:
    """Mean question difficulty, a little more for long and for timed exams."""
    if not questions:
        return 0.0
    length = 1 + LENGTH_FACTOR * log10(len(questions) / 10)
    value = sum(questions) / len(questions) * length * (1 + TIME_FACTOR * timed)
    return max(0.0, min(1.0, value))


def level_of(difficulty: float) -> int:
    """1–5 by fixed cut points."""
    return 1 + sum(difficulty >= cut for cut in LEVEL_CUTS)


def confidence(from_answers: list[bool], measures: list[float]) -> float:
    """Sure when the questions have real answers. While they do not, half the confidence of the
    source measurements counts: the plain product of the spec would be 0 for every new exam."""
    if not from_answers:
        return 0.0
    known = sum(from_answers) / len(from_answers)
    measured = sum(measures) / len(measures) if measures else 0.0
    return round(known + (1 - known) * measured / 2, 3)


def star_value(level: float, questions: int) -> float:
    """Stars of a perfect score (A15 multiplies by the score)."""
    return round(EXAM_BASE * level * questions / 10, 2)


def contradiction(difficulty: Difficulty, target_level: int | None) -> tuple[int, int] | None:
    """The levels this difficulty allows when the target level is not one of them, else None."""
    allowed = ALLOWED_LEVELS.get(difficulty)
    if allowed is None or target_level is None or allowed[0] <= target_level <= allowed[1]:
        return None
    return allowed
