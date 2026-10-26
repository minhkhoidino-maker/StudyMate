"""Checks every generated question must pass before it is saved (EXM-03, EXM-05)."""

import re

from src.exams.grading import normalize
from src.models.schemas import GeneratedQuestion, QuestionType

MIN_SUPPORT = 0.5
_WORD = re.compile(r"\w+", re.UNICODE)


def structure_problem(q: GeneratedQuestion) -> str | None:
    """Check structure of the question (EXM-03)."""
    if not q.text.strip():
        return "empty question"
    if q.type == QuestionType.multiple_choice:
        if len(q.options) != 4 or len(set(normalize(o) for o in q.options)) != 4:
            return "needs 4 distinct options"
        if sum(1 for o in q.options if normalize(o) == normalize(q.correct_answer)) != 1:
            return "needs exactly one correct option"
    elif q.type == QuestionType.true_false:
        if normalize(q.correct_answer) not in ("true", "false"):
            return "answer must be true or false"
    elif q.type == QuestionType.fill_blank:
        if "___" not in q.text:
            return "fill-in needs a ___ blank"
        if not q.correct_answer.strip():
            return "needs a reference answer"
    elif q.type == QuestionType.short_answer:
        if not q.correct_answer.strip():
            return "needs a reference answer"
    return None


def support_ratio(answer: str, passage: str) -> float:
    """Calculate support ratio of answer in passage (EXM-05)."""
    answer_words = _WORD.findall(normalize(answer))
    passage_words = set(_WORD.findall(normalize(passage)))
    valid_answer_words = [w for w in answer_words if len(w) >= 3]
    if not valid_answer_words:
        return 1.0
    matched = sum(1 for w in valid_answer_words if w in passage_words)
    return round(matched / len(valid_answer_words), 3)


def is_supported(q: GeneratedQuestion, passage: str) -> bool:
    """Check if answer is supported by passage (EXM-05)."""
    if q.type == QuestionType.true_false:
        answer = q.text
    elif q.type == QuestionType.fill_blank:
        answer = q.correct_answer.split("|")[0]
    else:
        answer = q.correct_answer
    return support_ratio(answer, passage) >= MIN_SUPPORT


def dedupe_key(text: str) -> str:
    """Create a deduplication key for text (EXM-05)."""
    return re.sub(r"\W+", "", normalize(text))
