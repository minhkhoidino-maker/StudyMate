"""The protocol card files and render_card (CHT-14, framework section 2)."""

import pytest

from src.ai.llm import PROMPTS_DIR
from src.models.schemas import LearnerLevel, ProtocolCard
from src.orchestrator.protocols import card_meta, card_turns, render_card

CARD_FILES = sorted(p.stem for p in (PROMPTS_DIR / "protocols").glob("*.md") if p.stem != "_rules")
LEVEL_WORDS = {
    LearnerLevel.primary: "Level: primary",
    LearnerLevel.middle: "Level: middle",
    LearnerLevel.high: "Level: high",
    LearnerLevel.university: "Level: university",
}
MAX_CARD_TOKENS = 820  # one level block + the longest turn block (chars / 4)
MAX_RULES_TOKENS = 300


def _tokens(text: str) -> int:
    return len(text) // 4


def test_there_is_one_file_per_card_and_step() -> None:
    expected = {
        "general_question", "lesson_plan", "lesson_unit", "unit_quiz", "cram_plan", "cram_turn",
        "solve_plan", "solve_turn", "solve_check", "support_stressed", "exam_grade_essay",
        "exam_supervise", "schedule_interview", "offer_revisit", "infer_level", "lesson_move",
    }  # fmt: skip
    assert set(CARD_FILES) == expected
    for card in ProtocolCard:
        if card.value not in ("file_lesson", "cram_review", "guided_solve"):  # sets of steps
            assert card.value in CARD_FILES


@pytest.mark.parametrize("name", CARD_FILES)
def test_every_card_has_a_header_with_its_tier(name: str) -> None:
    meta = card_meta(name)
    assert meta["name"] == name
    assert meta["tier"].split()[0] in ("hard", "cheap")
    assert "check" in meta and "output" in meta


@pytest.mark.parametrize("name", CARD_FILES)
def test_render_keeps_one_level_and_one_turn_and_no_comments(name: str) -> None:
    turns = card_turns(name) or [None]
    for level in LearnerLevel:
        for turn in turns:
            text = render_card(name, level, turn)
            assert "<!--" not in text
            assert "Always:" in text  # the shared rules, once
            assert text.count("Always:\n") == 1
            others = [w for lv, w in LEVEL_WORDS.items() if lv != level]
            assert not any(w in text for w in others), (name, level)
            if name not in ("infer_level", "solve_check", "lesson_move"):  # same for every level
                assert LEVEL_WORDS[level] in text, (name, level)
            for other in turns:
                if turn and other != turn:
                    assert f"Turn: {other}" not in text
            body = render_card(name, level, turn, rules=False)
            assert _tokens(body) <= MAX_CARD_TOKENS, (name, level, turn, _tokens(body))


def test_shared_rules_are_short_and_ask_for_latex_math() -> None:
    rules = render_card("offer_revisit").split("Always:")[1]
    assert _tokens(rules) <= MAX_RULES_TOKENS
    assert "$$" in rules and "never put a formula" in " ".join(rules.lower().split())


def test_without_a_level_the_university_block_is_used() -> None:
    assert "Level: university" in render_card("general_question")


def test_multi_turn_cards_need_a_known_turn() -> None:
    assert card_turns("lesson_unit") == [
        "teach", "deeper", "simpler", "example", "answer", "side", "reteach",
    ]  # fmt: skip
    with pytest.raises(ValueError):
        render_card("lesson_unit", LearnerLevel.middle)
    with pytest.raises(ValueError):
        render_card("lesson_unit", LearnerLevel.middle, "quiz")
    with pytest.raises(ValueError):
        render_card("general_question", LearnerLevel.middle, "teach")
