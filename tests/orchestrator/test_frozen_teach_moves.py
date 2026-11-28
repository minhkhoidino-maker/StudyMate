# FROZEN (2026-11-28, teaching-quality trace for the lead): change only with the lead's OK.
"""Pure rules behind the teaching fixes of 2026-11-28 (CHT-14, CHT-17): the reply language,
the checks of a teaching turn, the repair of an AI lesson plan and the in-lesson moves."""

import pytest

from src.models.schemas import CheckQuestion, LearnerLevel, LessonMove, SubUnit, UnitPlan
from src.orchestrator.memory import conversation_language
from src.orchestrator.teaching import rule_move
from src.safeguards import protocol_checks as checks
from src.safeguards.policy import dominant_language

STEP = SubUnit(
    title="The invisible hand",
    terms=[
        {
            "term": "bàn tay vô hình",
            "definition": "Adam Smith's idea that prices guide markets",
            "page": 2,
            "chunk_id": 7,
        }
    ],
    check_questions=[
        CheckQuestion(
            question="Why can prices coordinate millions of buyers?",
            expected_answer="Prices carry information about scarcity to every buyer and seller.",
        )
    ],
    chunk_ids=[7],
)
ENGLISH_TURN = (
    "Building on scarcity, the **bàn tay vô hình** (invisible hand) is Adam Smith's picture of "
    "how markets organise themselves. Nobody plans the whole economy, yet shops are full: each "
    "seller follows prices, and prices move when people want more or less. For example, when "
    "everyone wants umbrellas on a rainy day, their price rises, so more shops stock them. "
    "Smith called this guidance invisible because no single person directs it [ktdc.pdf, p. 2]."
    "\n\nWhat do you think would happen to umbrella prices on a sunny week, and why?"
)


def test_an_english_text_naming_vietnamese_terms_is_english() -> None:
    assert dominant_language(ENGLISH_TURN) == "en"
    vietnamese = "Kinh tế học nghiên cứu cách xã hội quản lý nguồn lực khan hiếm."
    assert dominant_language(vietnamese) == "vi"


def test_an_english_teaching_turn_passes_the_rewrite_rules() -> None:
    """The trace's teaching turns fell back because one Vietnamese term meant "Vietnamese"."""
    blocking, notes = checks.lesson_turn_rules(ENGLISH_TURN, STEP, "teach", None, "en")
    assert blocking == [] and "one_question" not in notes and "citation" not in notes


def test_only_real_problems_ask_for_a_rewrite() -> None:
    """HTML, the wrong language, a leaked answer or far too long: rewrite. A missing bold term,
    citation or example is only a note."""
    plain = ENGLISH_TURN.replace("**", "").replace(" [ktdc.pdf, p. 2]", "")
    blocking, notes = checks.lesson_turn_rules(plain, STEP, "teach", None, "en")
    assert blocking == [] and {"terms_bold", "citation"} <= set(notes)
    vietnamese = "Bàn tay vô hình là ý tưởng của Adam Smith về thị trường. Vì sao giá tăng?"
    assert "language" in checks.lesson_turn_rules(vietnamese, STEP, "teach", None, "en")[0]
    leak = "Right idea. Prices carry information about scarcity to every buyer and seller. Next?"
    assert "no_leak" in checks.lesson_turn_rules(leak, STEP, "answer", None, "en", False, "idk")[0]
    assert (
        "no_leak"
        not in checks.lesson_turn_rules(
            leak, STEP, "answer", None, "en", False, "prices carry information about scarcity"
        )[0]
    )  # the student said it first


def test_a_step_title_does_not_switch_the_reply_language() -> None:
    history = [("user", "teach me all about this file"), ("user", "I haven't learned it yet")]
    known = ("bàn tay vô hình", "kinh tế học")
    assert conversation_language("Go to: bàn tay vô hình", history, "vi", known) == "en"
    assert conversation_language("bạn có thể giải thích kĩ hơn được không", history, "en") == "vi"


def test_a_plan_with_a_wrong_page_or_id_is_repaired_not_thrown_away() -> None:
    """One wrong page used to fail the whole Claude plan (ids_exist) and fall back to a code plan
    of four stored terms; now code fixes the page and drops what it cannot use."""
    sources = {7: (2, "Bàn tay vô hình ...", False), 8: (3, "Chi phí cơ hội ...", False)}
    plan = UnitPlan.model_validate(
        {
            "topic": "Chapter 1",
            "units": [
                {
                    "title": "Markets",
                    "sub_units": [
                        {
                            **STEP.model_dump(),
                            "terms": [
                                {**STEP.terms[0].model_dump(), "page": 9},
                                {**STEP.terms[0].model_dump()},  # the same term twice
                            ],
                            "chunk_ids": [7, 99],
                        }
                    ],
                }
            ],
        }
    )
    fixed = checks.repair_unit_plan(plan, sources, LearnerLevel.university)
    step = fixed.units[0].sub_units[0]
    assert [t.page for t in step.terms] == [2] and step.chunk_ids == [7]
    assert checks.plan_blockers(fixed, sources) == []


@pytest.mark.parametrize(
    ("text", "move"),
    [
        ("explain in detials for me", LessonMove.deeper),
        ("bạn có thể giải thích kĩ hơn được không", LessonMove.deeper),
        ("turn to the next part", LessonMove.next),
        ("ok tiếp đi", LessonMove.next),
        ("I don't understand", LessonMove.simpler),
        ("can you give me an example?", LessonMove.example),
        ("quiz me on this part", LessonMove.quiz),
        ("go back", LessonMove.back),
        ("Go to: bàn tay vô hình", LessonMove.goto),
        ("I think prices go up when an example of scarcity happens", None),
        ("Prices carry information to buyers", None),
    ],
)
def test_lesson_moves_by_rules(text: str, move: LessonMove | None) -> None:
    """Rules first; None means "an answer, or ask the lesson_move card"."""
    assert rule_move(text) == move
