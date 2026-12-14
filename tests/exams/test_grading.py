import re

import pytest

from src.ai.llm import load_prompt
from src.exams.checks import dedupe_key, is_supported, structure_problem, support_ratio
from src.exams.fallback import build_questions
from src.exams.grading import grade_objective, normalize, score_percent, topic_scores
from src.models.schemas import Answer, Difficulty, GeneratedQuestion, Question, QuestionType


def q(type, answer, options=(), topic="", id=1, text="What is it?"):
    return Question(
        id=id,
        exam_id=1,
        position=0,
        type=type,
        text=text,
        options=list(options),
        correct_answer=answer,
        explanation="",
        topic=topic,
        source_chunk_id=None,
    )


def gen(type, text, answer, options=()):
    return GeneratedQuestion(
        type=type,
        text=text,
        options=list(options),
        correct_answer=answer,
        explanation="",
        topic="t",
        source_chunk_id=1,
    )


def test_normalize():
    assert normalize("  Đệ   Quy ") == "de quy"
    assert normalize("Cây NHỊ phân") == "cay nhi phan"


def test_grade_objective():
    assert grade_objective(q(QuestionType.fill_blank, "đệ quy|recursion"), "De Quy") == 1.0
    assert grade_objective(q(QuestionType.fill_blank, "đệ quy|recursion"), "recursion ") == 1.0
    assert grade_objective(q(QuestionType.fill_blank, "đệ quy|recursion"), "loop") == 0.0
    assert grade_objective(q(QuestionType.multiple_choice, "B", ["A", "B", "C", "D"]), "b") == 1.0
    assert grade_objective(q(QuestionType.multiple_choice, "B", ["A", "B", "C", "D"]), "  ") == 0.0
    assert grade_objective(q(QuestionType.true_false, "true"), "False") == 0.0
    mtf = q(
        QuestionType.true_false,
        "true|false|true|false",
        options=["Stmt A", "Stmt B", "Stmt C", "Stmt D"],
    )
    assert grade_objective(mtf, "true|false|true|false") == 1.0
    assert grade_objective(mtf, "true|true|true|false") == 0.75
    assert grade_objective(mtf, "  ") == 0.0
    with pytest.raises(ValueError):
        grade_objective(q(QuestionType.short_answer, "answer"), "response")


def test_score_percent():
    assert (
        score_percent([Answer(question_id=1, credit=1), Answer(question_id=2, credit=0.5)], 4)
        == 37.5
    )
    assert score_percent([], 0) == 0.0


def test_topic_scores() -> None:
    result = topic_scores(
        [
            q(QuestionType.true_false, "true", topic="Stack", id=1),
            q(QuestionType.true_false, "true", topic="", id=2),
        ],
        [Answer(question_id=1, credit=1)],
    )
    assert [(t.topic, t.correct, t.total) for t in result] == [("General", 0, 1), ("Stack", 1, 1)]


def test_structure_problem() -> None:
    mc = QuestionType.multiple_choice
    assert structure_problem(gen(mc, "Q?", "a", ["a", "a", "b", "c"])) == "needs 4 distinct options"
    assert (
        structure_problem(gen(mc, "Q?", "z", ["a", "b", "c", "d"]))
        == "needs exactly one correct option"
    )
    assert (
        structure_problem(gen(QuestionType.fill_blank, "No blank here", "x"))
        == "fill-in needs a ___ blank"
    )
    assert (
        structure_problem(gen(QuestionType.true_false, "Sky is blue", "maybe"))
        == "answer must be true or false"
    )
    assert structure_problem(gen(mc, "Q?", "B", ["A", "B", "C", "D"])) is None


def test_support_ratio():
    assert support_ratio("base case", "Every recursion needs a base case.") == 1.0
    assert support_ratio("heap memory", "Every recursion needs a base case.") == 0.0


def test_is_supported():
    assert (
        is_supported(
            gen(QuestionType.fill_blank, "A ___ stops recursion.", "base case|stop case"),
            "A base case stops recursion.",
        )
        is True
    )


def test_dedupe_key():
    assert dedupe_key("What is a Stack?") == dedupe_key("what is a stack")


def test_build_questions():
    TEXT = (
        "Recursion is a technique where a function calls itself. Every recursion needs a base "
        "case to stop. The stack stores each recursive call frame. A stack overflow happens when "
        "recursion never reaches the base case. Iteration can replace recursion using an "
        "explicit stack."
    )
    result = build_questions(
        [(7, TEXT)], 5, [QuestionType.multiple_choice, QuestionType.true_false]
    )
    assert len(result) >= 1
    assert all(q.source_chunk_id == 7 for q in result)
    assert all(structure_problem(q) is None for q in result)
    assert build_questions(
        [(7, TEXT)], 5, [QuestionType.multiple_choice, QuestionType.true_false]
    ) == build_questions([(7, TEXT)], 5, [QuestionType.multiple_choice, QuestionType.true_false])


def test_parse_prompt_difficulties_match_schema():
    """parse_exam.md may only offer difficulty values the schema accepts (EXM-15)."""
    line = next(x for x in load_prompt("parse_exam").splitlines() if "settings.difficulty" in x)
    offered = set(re.findall(r"\b(easy|medium|mixed|hard)\b", line))
    assert offered == {d.value for d in Difficulty}
