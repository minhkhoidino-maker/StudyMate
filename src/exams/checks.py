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
MAX_AROUND = 1500


def around(text: str, question: str, answer: str, size: int = MAX_AROUND) -> str:
    """The part of a long text around the sentence that carries the answer (v2 WP08)."""
    if len(text) <= size:
        return text
    sentence = best_sentence(text, question, answer)
    at = max(0, text.find(sentence[:60]) if sentence else 0)
    start = max(0, at - size // 3)
    start = text.rfind("\n", 0, start) + 1 if start else 0
    return text[start : start + size]


# English function words that never belong in a Vietnamese explanation (EXM-22, 2026-11-29:
# Claude Haiku wrote "ghi each dòng của A thành cột"). Terms copied from a passage are nouns and
# are not in this list; text in quotes, brackets or code is skipped.
_ENGLISH_GLUE = frozenset(
    "the each every of is are was were and or but with which that this these those from into "
    "then than because so its their there here when where while what how why also only".split()
)
_QUOTED = re.compile(r"(`[^`]*`|\"[^\"]*\"|“[^”]*”|\([^)]*\)|\[[^\]]*\])")


def stray_english(text: str) -> list[str]:
    """English function words in a text meant to be Vietnamese (EXM-22)."""
    words = re.findall(r"[A-Za-z]+", _QUOTED.sub(" ", text))
    return [w for w in words if w.lower() in _ENGLISH_GLUE]


_LINE_BREAK = re.compile(r"(\S*)\n(?=(\w))")
_GLUED_SYMBOL = re.compile(r"([^\W\d_])([A-Z])(?![^\W\d_])")
# A line that ends with one of these words (or a comma) goes on on the next line, even when that
# line starts with a capital math symbol: "ký hiệu là\nAt (hay AT) là ma trận …"
_GOES_ON = frozenset(
    "là và của hoặc với cho bằng thì nên mà các những một từ khi nếu "
    "is are the of and or with to a an by".split()
)


def _joined(match: re.Match[str]) -> str:
    last, first = match.group(1), match.group(2)
    goes_on = last.endswith(",") or last.lower() in _GOES_ON
    return f"{last} " if first.islower() or goes_on else f"{last}\n"


def _readable(passage: str) -> str:
    """PDF text as sentences a student can read (EXM-21, 2026-11-29): a line break is the PDF
    wrapping a sentence, not its end, when the next line starts lowercase or the line ends with
    a comma or a joining word ("nhân tất\ncả các phần tử" was cut to "cả các phần tử …"), and a
    one-letter math symbol the PDF glued to the word before it gets its space back ("củaA" ->
    "của A")."""
    text = _LINE_BREAK.sub(_joined, passage)
    return _GLUED_SYMBOL.sub(
        lambda m: f"{m.group(1)} {m.group(2)}" if m.group(1).islower() else m.group(0), text
    )


def best_sentence(passage: str, question: str, answer: str) -> str:
    """The sentence of the passage that best matches a question and its answer (EXM-21).

    Answer words count double. With no match at all the start of the passage is returned.
    """
    q_words = {w for w in _WORD.findall(normalize(question)) if len(w) >= 3}
    a_words = {w for w in _WORD.findall(normalize(answer)) if len(w) >= 3}
    best, best_score = "", 0
    for sentence in (s.strip() for s in _SENTENCE.split(_readable(passage))):
        words = set(_WORD.findall(normalize(sentence)))
        score = 2 * len(a_words & words) + len(q_words & words)
        if score > best_score:
            best, best_score = sentence, score
    return (best or passage.strip())[:MAX_SNIPPET]
