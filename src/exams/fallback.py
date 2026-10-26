"""Deterministic question builder used when the AI is unavailable (EXM-03 fallback)."""

import re
from collections import Counter

from src.exams.grading import normalize
from src.models.schemas import GeneratedQuestion, QuestionType

_SENTENCE = re.compile(r"(?<=[.!?])\s+")
_TERM = re.compile(r"[^\W\d_]{5,}", re.UNICODE)
COMMON = set(
    "which there their these those about after before would could should other because "
    "between through where while being every since until using other nhung trong nguoi".split()
)


def _blank(sentence: str, term: str) -> str:
    return re.sub(re.escape(term), "___", sentence, count=1, flags=re.IGNORECASE)


def build_questions(
    passages: list[tuple[int, str]], count: int, types: list[QuestionType]
) -> list[GeneratedQuestion]:
    """Cloze-style questions from source sentences; every question keeps its chunk id (EXM-03)."""
    freq: Counter[str] = Counter()
    spelling: dict[str, str] = {}
    for _, text in passages:
        for match in _TERM.finditer(text):
            key = normalize(match.group())
            if key not in COMMON:
                freq[key] += 1
                spelling.setdefault(key, match.group())
    if not freq:
        return []
    ranked = sorted(freq, key=lambda k: (-freq[k], -len(k), k))
    topic = spelling[ranked[0]]

    questions: list[GeneratedQuestion] = []
    used: set[str] = set()
    for chunk_id, text in passages:
        for sentence in (s.strip() for s in _SENTENCE.split(text)):
            if not 40 <= len(sentence) <= 300:
                continue
            keys = {normalize(m.group()) for m in _TERM.finditer(sentence)}
            keys = [k for k in keys if freq[k] >= 2 and k not in used and k not in COMMON]
            if not keys:
                continue
            key = min(keys, key=lambda k: (-freq[k], -len(k), k))
            q_type = types[len(questions) % len(types)]
            if q_type == QuestionType.short_answer:
                q_type = QuestionType.fill_blank
            term = re.search(re.escape(spelling[key]), sentence, re.IGNORECASE)
            answer = term.group(0) if term else spelling[key]
            options: list[str] = []
            if q_type == QuestionType.multiple_choice:
                distractors = [spelling[k] for k in ranked if k != key][:3]
                if len(distractors) < 3:
                    continue
                options = sorted([answer, *distractors], key=normalize)
            if q_type == QuestionType.true_false:
                swap = next((spelling[k] for k in ranked if k != key), None)
                if swap and len(questions) % 2:  # every other statement is made false
                    q_text, answer = re.sub(re.escape(answer), swap, sentence, count=1), "false"
                else:
                    q_text, answer = sentence, "true"
                options = ["true", "false"]
            else:
                q_text = _blank(sentence, answer)
            used.add(key)
            questions.append(
                GeneratedQuestion(
                    type=q_type,
                    text=q_text,
                    options=options,
                    correct_answer=answer,
                    explanation=sentence,
                    topic=topic,
                    source_chunk_id=chunk_id,
                )
            )
            if len(questions) >= count:
                return questions
    return questions
