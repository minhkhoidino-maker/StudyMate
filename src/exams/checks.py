"""Checks every generated question must pass before it is saved (EXM-03, EXM-05)."""

import re

from src.exams.grading import normalize
from src.models.schemas import GeneratedQuestion, QuestionType

MIN_SUPPORT = 0.5
# An essay's model answer adds working and wording the passage does not hold (EXM-24)
MIN_ESSAY_SUPPORT = 0.3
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
    elif q.type == QuestionType.essay:
        if not q.correct_answer.strip():
            return "needs a model answer"
        if q.rubric and sum(c.weight for c in q.rubric) != 100:
            return "rubric weights must add up to 100"
        if len({normalize(c.name) for c in q.rubric}) != len(q.rubric):
            return "rubric criteria need different names"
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
    floor = MIN_ESSAY_SUPPORT if q.type == QuestionType.essay else MIN_SUPPORT
    return support_ratio(answer, passage) >= floor


def dedupe_key(text: str) -> str:
    """Create a deduplication key for text (EXM-05)."""
    return re.sub(r"\W+", "", normalize(text))


# --- Reworded questions for the real exam (EXM-18) ---

MIN_KEPT = 0.4  # share of the original's words a reworded question must keep
_NUMBER = re.compile(r"\d+(?:[.,]\d+)?")
_NEGATION = re.compile(
    r"\b(?:not|no|never|none|neither|nor|cannot|without|khong|chang|chua)\b|n't", re.UNICODE
)


def reword_problem(original: str, reworded: str, q_type: QuestionType, answer: str) -> str | None:
    """Why a reworded question may not replace the original; None when it may (EXM-18).

    The answer key is never reworded, so the new text must still ask for the same thing: same
    blank, same numbers, same polarity, most key words kept, and no answer given away.
    """
    new = reworded.strip()
    if not new or dedupe_key(new) == dedupe_key(original):
        return "not reworded"
    if not 0.5 <= len(new) / max(len(original), 1) <= 2.0:
        return "length changed too much"
    if original.count("___") != new.count("___"):
        return "blank changed"
    if sorted(_NUMBER.findall(original)) != sorted(_NUMBER.findall(new)):
        return "numbers changed"
    if support_ratio(original, new) < MIN_KEPT:
        return "key words lost"
    old_norm, new_norm = normalize(original), normalize(new)
    if len(_NEGATION.findall(old_norm)) % 2 != len(_NEGATION.findall(new_norm)) % 2:
        return "negation changed"
    key = normalize(answer.split("|")[0])
    if q_type != QuestionType.true_false and len(key) >= 3:
        if key in new_norm and key not in old_norm:
            return "answer leaked"
    return None


# --- Source sentence (EXM-21) ---

_SENTENCE = re.compile(r"(?<=[.!?])\s+|\n+")
MAX_SNIPPET = 300


def best_sentence(passage: str, question: str, answer: str) -> str:
    """The sentence of the passage that best matches a question and its answer (EXM-21).

    Answer words count double. With no match at all the start of the passage is returned.
    """
    q_words = {w for w in _WORD.findall(normalize(question)) if len(w) >= 3}
    a_words = {w for w in _WORD.findall(normalize(answer)) if len(w) >= 3}
    best, best_score = "", 0
    for sentence in (s.strip() for s in _SENTENCE.split(passage)):
        words = set(_WORD.findall(normalize(sentence)))
        score = 2 * len(a_words & words) + len(q_words & words)
        if score > best_score:
            best, best_score = sentence, score
    return (best or passage.strip())[:MAX_SNIPPET]
