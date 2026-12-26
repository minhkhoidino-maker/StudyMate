"""The student's school level, inferred from what they post (ACC-12). Owner: lead.

Lead's decision (2026-11-27): no onboarding question. Code signals first (free, explainable);
the cheap AI card protocols/infer_level.md only when code is unsure; a guess is saved with
source "inferred" and the chat shows a chip to correct it; a level the student chose (source
"student") is never overwritten. Design: docs/agents/agent1/protocols/infer_level.md.
Not wired into the chat yet (after Agent 3's integration).
"""

import re
from collections.abc import Iterable

from src.ai.llm import LLMClient, LLMError
from src.models.schemas import LearnerLevel, LevelGuess, LevelSource
from src.orchestrator.protocols import render_card
from src.safeguards.protocol_checks import check_level_guess

MIN_GUESS_CONFIDENCE = 0.7  # below this a guess is not saved
MIN_MESSAGES_FOR_AI = 3  # or one ready file
TEXT_CHARS = 300  # each message / passage sent to the guess

_GRADE = re.compile(r"\b(?:lớp|grade|class)\s*(1[0-2]|[1-9])\b", re.IGNORECASE)
_SIGNALS: list[tuple[LearnerLevel, re.Pattern[str]]] = [
    (LearnerLevel.primary, re.compile(r"\b(tiểu học|primary school|elementary school)\b", re.I)),
    (LearnerLevel.middle, re.compile(r"\b(thcs|cấp 2|cấp hai|middle school|junior high)\b", re.I)),
    (
        LearnerLevel.high,
        re.compile(
            r"\b(thpt|cấp 3|cấp ba|thi tốt nghiệp|thi đại học|high school|senior high)\b", re.I
        ),
    ),
    (
        LearnerLevel.university,
        re.compile(
            r"\b(sinh viên|đại học|năm (nhất|hai|ba|tư|cuối)|học phần|tín chỉ|"
            r"university|college|semester|undergrad)\b",
            re.I,
        ),
    ),
]
_COURSE_CODE = re.compile(r"^[A-Z]{2,4}\d{4,5}$")  # CSC10014: a university course code
_CHILD_STYLE = re.compile(
    r"(\bạ\b|\b(em|con)\s+(học|làm|không|chưa|muốn|hỏi)\b|cô giáo|thầy giáo)", re.I
)


def level_of_grade(grade: int) -> LearnerLevel:
    """Vietnam's school grades: 1–5 primary, 6–9 middle, 10–12 high."""
    if grade <= 5:
        return LearnerLevel.primary
    if grade <= 9:
        return LearnerLevel.middle
    return LearnerLevel.high


def level_from_signals(
    texts: Iterable[str], course_codes: Iterable[str] = ()
) -> LearnerLevel | None:
    """A level from explicit words ("em học lớp 3", "THPT", "sinh viên năm 2") or a university
    course code, or None. Conflicting signals give None (the AI or the chip decides)."""
    found: set[LearnerLevel] = set()
    for text in texts:
        found.update(level_of_grade(int(g)) for g in _GRADE.findall(text))
        found.update(level for level, pattern in _SIGNALS if pattern.search(text))
    if any(_COURSE_CODE.match(code.strip()) for code in course_codes):
        found.add(LearnerLevel.university)
    return found.pop() if len(found) == 1 else None


def looks_like_child(text: str) -> bool:
    """Very short message or a child's way of writing ("ạ", "em hỏi", "cô giáo"): cards use
    beginner depth while the level is still unknown."""
    return bool(_CHILD_STYLE.search(text)) or len(text.split()) <= 3


def should_ask_ai(
    current: LearnerLevel | None,
    source: LevelSource | None,
    messages: int,
    has_file: bool,
    asked_today: bool,
) -> bool:
    """The AI guesses only for an unknown level, never over the student's choice, once a day,
    and only when the student has posted enough to judge."""
    if source == LevelSource.student or current is not None or asked_today:
        return False
    return messages >= MIN_MESSAGES_FOR_AI or has_file


def guess_level(
    llm: LLMClient, messages: list[str], file_start: str = "", course_names: Iterable[str] = ()
) -> LevelGuess | None:
    """One cheap call to protocols/infer_level.md; None when the AI fails or the guess does not
    point to the student's own words (check_level_guess)."""
    texts = [m[:TEXT_CHARS] for m in messages[-3:]]
    parts = ["Reply in English."]
    parts += [f"<message>{t}</message>" for t in texts]
    if file_start:
        parts.append(f'<source kind="file-start">{file_start[:TEXT_CHARS]}</source>')
    names = ", ".join(course_names)
    parts.append(f"Courses (names only): {names or 'none'}")
    try:
        guess = llm.generate_json(render_card("infer_level"), "\n".join(parts), LevelGuess)
    except LLMError:
        return None
    failed = check_level_guess(guess, [*texts, file_start])
    if not guess.evidence.strip():
        # No evidence to point at: only the evidence_real part is waived, never child_evidence.
        failed = [rule for rule in failed if rule != "evidence_real"]
    if failed:
        return None
    return guess


def decide_level(
    current: LearnerLevel | None,
    source: LevelSource | None,
    signal: LearnerLevel | None,
    guess: LevelGuess | None = None,
) -> tuple[LearnerLevel, LevelSource] | None:
    """What to save, or None to change nothing. The student's choice always wins; a code signal
    beats an AI guess; a guess needs MIN_GUESS_CONFIDENCE."""
    if source == LevelSource.student:
        return None
    if signal is not None:
        return None if signal == current else (signal, LevelSource.inferred)
    if guess is not None and guess.confidence >= MIN_GUESS_CONFIDENCE and guess.level != current:
        return guess.level, LevelSource.inferred
    return None
