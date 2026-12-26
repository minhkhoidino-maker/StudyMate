"""Deterministic grading (EXM-08, EXM-09). No AI: objective types, and the clear cases of
free-text answers so the AI only judges the unclear ones."""

import difflib
import re
import unicodedata

from src.models.schemas import (
    CREDIT_STEPS,
    Answer,
    CertaintyMatrix,
    Question,
    QuestionType,
    RubricCriterion,
    RubricScore,
    TopicScore,
)


def normalize(text: str) -> str:
    """Normalize text for grading comparison (EXM-08)."""
    text = text.strip().casefold().replace("đ", "d")
    text = unicodedata.normalize("NFD", text)
    text = "".join(char for char in text if unicodedata.category(char) != "Mn")
    return " ".join(text.split())


def grade_objective(question: Question, answer: str) -> float:
    """Grade objective question (EXM-08)."""
    answer = answer.strip()
    if not answer:
        return 0.0
    if question.type == QuestionType.multiple_choice:
        return 1.0 if normalize(answer) == normalize(question.correct_answer) else 0.0
    if question.type == QuestionType.true_false:
        opts = [o.strip() for o in question.options if o and o.strip()]
        if len(opts) >= 2 and [o.lower() for o in opts] != ["true", "false"]:
            expected = [normalize(p) for p in question.correct_answer.split("|")]
            given = [normalize(p) for p in answer.split("|")]
            if not expected:
                return 0.0
            matched = sum(
                1
                for i, exp in enumerate(expected)
                if i < len(given) and given[i] in ("true", "false") and given[i] == exp
            )
            return to_step(matched / len(expected))
        return 1.0 if normalize(answer) == normalize(question.correct_answer) else 0.0
    if question.type == QuestionType.fill_blank:
        alternatives = [normalize(a) for a in question.correct_answer.split("|")]
        return 1.0 if normalize(answer) in alternatives else 0.0
    if question.type == QuestionType.short_answer:
        raise ValueError("short answers are graded by the LLM")
    return 0.0


# --- Free-text matching before the AI (EXM-09) ---

_WORD = re.compile(r"\w+")
_NUMBER = re.compile(r"\d+(?:[.,]\d+)?")
# Compared after normalize(), so Vietnamese words are written without accents here.
_FILLER = set(
    "a an the of to in on at by for with from as is are was were be it its this that these those "
    "and or which there their they also very la cua va cac nhung mot cho de duoc trong voi khi thi "
    "co nay do o ra vao tu den nen ma vi se da dang bi boi nhu theo ve".split()
)
_NEGATION = set("khong chua chang cannot never not no none isnt arent doesnt dont".split())
FULL_COVERAGE = 0.85  # this share of the reference's key words present → full credit, no AI
NO_COVERAGE = 0.2  # below this share → no credit, no AI
_FUZZY = 0.82  # a typo still counts: "algoritm" ~ "algorithm"
RULE_CONFIDENCE = 0.85


def key_words(text: str) -> list[str]:
    """The words of a text that carry meaning: no filler words, no one-letter tokens (EXM-09)."""
    return [w for w in _WORD.findall(normalize(text)) if w not in _FILLER and len(w) > 1]


def _present(word: str, given: set[str]) -> bool:
    if word in given:
        return True
    if len(word) < 5:  # short words must match exactly: "mot" is not "mat"
        return False
    return any(difflib.SequenceMatcher(None, word, g).ratio() >= _FUZZY for g in given)


def coverage(reference: str, answer: str) -> float:
    """Share of the reference's key words found in the answer, typos allowed (EXM-09)."""
    wanted = key_words(reference)
    if not wanted:
        return 0.0
    given = set(key_words(answer))
    return round(sum(_present(w, given) for w in wanted) / len(wanted), 3)


def is_reference_answer(reference: str, answer: str) -> bool:
    """The answer is one of the accepted answers; accents, case and spacing are ignored (EXM-09)."""
    return normalize(answer) in [normalize(a) for a in reference.split("|")]


def rule_grade(reference: str, answer: str) -> tuple[float | None, float]:
    """Grade a free-text answer without the AI when the case is clear (EXM-09).

    Returns (credit, coverage). credit is None when the rules are unsure and the AI should decide:
    partial coverage, a negation on one side only, or a number in the reference that is missing.
    """
    if is_reference_answer(reference, answer):
        return 1.0, 1.0
    share = coverage(reference, answer)
    ref_words, ans_words = set(key_words(reference)), set(_WORD.findall(normalize(answer)))
    negation_differs = bool(ref_words & _NEGATION) != bool(ans_words & _NEGATION)
    numbers_missing = not set(_NUMBER.findall(reference)) <= set(_NUMBER.findall(answer))
    if share < NO_COVERAGE:
        return 0.0, share
    if share >= FULL_COVERAGE and not negation_differs and not numbers_missing:
        return 1.0, share
    return None, share


def free_text_grade(reference: str, answer: str) -> tuple[float, float, list[str]]:
    """(credit, confidence, missing key words) of a free-text answer, always with a grade (A16).
    Between the clear ends the credit follows the coverage and the confidence falls to 0.5; a
    changed negation or a missing number never gets full credit."""
    credit, share = rule_grade(reference, answer)
    given = set(key_words(answer))
    wanted = dict.fromkeys(_WORD.findall(reference.casefold()))
    missing = [w for w in wanted if (keys := key_words(w)) and not _present(keys[0], given)]
    if credit is not None:
        return credit, RULE_CONFIDENCE, [] if credit == 1 else missing
    middle = (FULL_COVERAGE + NO_COVERAGE) / 2
    away = min(1.0, abs(share - middle) / (FULL_COVERAGE - middle))
    if share >= FULL_COVERAGE:  # every key word, but "không" or a number differs
        return 0.5, 0.5, missing
    return to_step(share), round(0.5 + (RULE_CONFIDENCE - 0.5) * away, 3), missing


# --- Essays (EXM-24) ---

ESSAY_GAP = 0.5  # AI credit this far from key-word coverage → "check yourself"


def is_vietnamese(text: str) -> bool:
    """True when the text has Vietnamese letters, so feedback is written in Vietnamese."""
    return "đ" in text.casefold() or normalize(text) != " ".join(text.casefold().split())


def default_rubric(vietnamese: bool) -> list[RubricCriterion]:
    """The marking scheme for an essay that has none: content, reasoning, presentation."""
    names = (
        ("Đúng và đủ ý", "Lập luận / các bước hợp lý", "Trình bày rõ ràng")
        if vietnamese
        else ("Correct and complete", "Sound reasoning / steps", "Clear presentation")
    )
    return [RubricCriterion(name=n, weight=w) for n, w in zip(names, (50, 30, 20), strict=True)]


_LIST_MARK = re.compile(r"^(?:[-*•]\s+|\d+[.)]\s+)")
_WEIGHT = re.compile(r"\s*(?:[:,–-]\s*)?[(\[]?\s*\d+(?:[.,]\d+)?\s*%\s*[)\]]?\s*:?$")


def criterion_key(name: str) -> str:
    """A criterion's name for comparing: AI often copies the list mark or the weight with it, so
    "- Correct idea (60%)" is "correct idea" (EXM-24)."""
    key = normalize(name)
    return _WEIGHT.sub("", _LIST_MARK.sub("", key)) or key


def to_step(value: float) -> float:
    """Round a 0..1 score to the nearest allowed credit step (0, 0.25, ... 1)."""
    return min(CREDIT_STEPS, key=lambda step: abs(step - max(0.0, min(1.0, value))))


def weighted_credit(rubric: list[RubricCriterion], scores: list[RubricScore]) -> float:
    """Add up criterion scores by weight; code does the sum, not the AI (EXM-24)."""
    total = sum(c.weight for c in rubric) or 1
    by_name = {s.name: s.score for s in scores}
    return to_step(sum(c.weight * by_name.get(c.name, 0) for c in rubric) / total)


def score_percent(answers: list[Answer], total_questions: int) -> float:
    """Calculate the score as a percentage (EXM-08)."""
    if total_questions == 0:
        return 0.0
    total_score = sum(answer.credit for answer in answers)
    return round((total_score / total_questions) * 100, 1)


def topic_scores(questions: list[Question], answers: list[Answer]) -> list[TopicScore]:
    """Group answers by topic and calculate topic scores (EXM-08)."""
    answer_map: dict[int, float] = {answer.question_id: answer.credit for answer in answers}
    topic_data: dict[str, dict[str, float]] = {}

    for question in questions:
        topic = question.topic or "General"
        credit = answer_map.get(question.id, 0.0)
        if topic not in topic_data:
            topic_data[topic] = {"correct": 0.0, "total": 0}
        topic_data[topic]["correct"] += credit
        topic_data[topic]["total"] += 1

    return [
        TopicScore(topic=topic, correct=data["correct"], total=data["total"])
        for topic, data in sorted(topic_data.items())
    ]


def counted(answers: list[Answer]) -> list[Answer]:
    """Answers that count toward a score: reported questions are left out (EXM-17)."""
    return [answer for answer in answers if not answer.reported]


def certainty_matrix(answers: list[Answer]) -> CertaintyMatrix:
    """Set the sure / guessing marks against the result; right means full credit (EXM-19)."""
    matrix = CertaintyMatrix()
    for answer in counted(answers):
        right = answer.credit == 1
        if answer.sure is None:
            matrix.unmarked += 1
        elif answer.sure and right:
            matrix.sure_right += 1
        elif answer.sure:
            matrix.sure_wrong += 1
        elif right:
            matrix.guess_right += 1
        else:
            matrix.guess_wrong += 1
    return matrix


def lives_left(answers: list[Answer], lives: int) -> int:
    """Lives remaining in a three-lives attempt: each answer with no credit costs one;
    an answer whose question was reported costs none (EXM-17, EXM-23)."""
    wrong = sum(1 for answer in counted(answers) if answer.correct is False and answer.credit == 0)
    return max(lives - wrong, 0)
