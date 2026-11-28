"""Learner level inferred from what the student posts, corrected by a chip (ACC-12)."""

import json

from src.ai.llm import LLMClient, LLMError
from src.models.schemas import LearnerLevel, LevelGuess, LevelSource
from src.orchestrator.level import (
    decide_level,
    guess_level,
    level_from_signals,
    level_of_grade,
    looks_like_child,
    should_ask_ai,
)


class Scripted(LLMClient):
    """Returns the given raw answers in order; an exception in the list is raised."""

    name = "scripted"

    def __init__(self, answers: list) -> None:
        super().__init__()
        self.answers = answers
        self.prompts: list[tuple[str, str]] = []

    def _raw_text(self, system: str, user: str, json_mode: bool) -> str:
        self.prompts.append((system, user))
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def test_grades_map_to_school_levels() -> None:
    assert [level_of_grade(g) for g in (1, 5, 6, 9, 10, 12)] == [
        LearnerLevel.primary,
        LearnerLevel.primary,
        LearnerLevel.middle,
        LearnerLevel.middle,
        LearnerLevel.high,
        LearnerLevel.high,
    ]


def test_code_signals() -> None:
    assert level_from_signals(["em học lớp 3, phân số là gì ạ"]) == LearnerLevel.primary
    assert level_from_signals(["mình học lớp 7"]) == LearnerLevel.middle
    assert level_from_signals(["sắp thi THPT rồi"]) == LearnerLevel.high
    assert level_from_signals(["mình là sinh viên năm 2"]) == LearnerLevel.university
    assert (
        level_from_signals(["con trỏ là gì"], course_codes=["CSC10014"]) == LearnerLevel.university
    )
    assert level_from_signals(["con trỏ là gì"]) is None
    assert level_from_signals(["em lớp 3", "sinh viên năm 2"]) is None  # conflicting: no guess


def test_child_style_and_when_the_ai_is_asked() -> None:
    assert looks_like_child("cô giáo bảo em hỏi phép chia ạ")
    assert not looks_like_child("explain the master theorem for divide and conquer recurrences")
    assert should_ask_ai(None, None, messages=3, has_file=False, asked_today=False)
    assert should_ask_ai(None, None, messages=0, has_file=True, asked_today=False)
    assert not should_ask_ai(None, None, messages=2, has_file=False, asked_today=False)
    assert not should_ask_ai(None, LevelSource.student, 9, True, False)
    assert not should_ask_ai(LearnerLevel.high, LevelSource.inferred, 9, True, False)
    assert not should_ask_ai(None, None, 9, True, asked_today=True)


def test_the_students_choice_is_never_overwritten() -> None:
    guess = LevelGuess(level=LearnerLevel.middle, confidence=0.9, evidence="lớp 7")
    assert decide_level(LearnerLevel.high, LevelSource.student, LearnerLevel.primary, guess) is None
    assert decide_level(None, None, LearnerLevel.primary) == (
        LearnerLevel.primary,
        LevelSource.inferred,
    )
    assert decide_level(None, None, None, guess) == (LearnerLevel.middle, LevelSource.inferred)
    low = guess.model_copy(update={"confidence": 0.5})
    assert decide_level(None, None, None, low) is None
    assert decide_level(LearnerLevel.middle, LevelSource.inferred, None, guess) is None  # same


def test_guess_with_the_card_and_the_evidence_check() -> None:
    answer = {"level": "middle", "confidence": 0.8, "evidence": "phương trình bậc nhất lớp 8"}
    llm = Scripted([json.dumps(answer, ensure_ascii=False)])
    guess = guess_level(llm, ["giải phương trình bậc nhất", "cô cho bài tập lớp 8"], "", ["Toán 8"])
    assert guess is not None and guess.level == LearnerLevel.middle
    system, user = llm.prompts[0]
    assert "school level" in system and "<message>" in user and "Toán 8" in user


def test_a_guess_that_points_to_nothing_or_a_failing_ai_saves_nothing() -> None:
    made_up = {"level": "university", "confidence": 0.9, "evidence": "quantum chromodynamics"}
    assert guess_level(Scripted([json.dumps(made_up)]), ["phân số là gì"]) is None
    assert guess_level(Scripted([LLMError("LLM_UNAVAILABLE", "down")]), ["phân số"]) is None
