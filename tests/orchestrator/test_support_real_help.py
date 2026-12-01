"""The supporter names a real person when the feelings last or isolate (support_stressed.md §4,
2026-11-29 Claude test, F6). "Suggest real help" was hard-coded "no", so "mấy tuần nay không
ngủ được" got breathing tips and no word about friends, family or the counselling service."""

import pytest

from src.models.schemas import LearnerLevel
from src.orchestrator.teaching import needs_real_help, support_turns
from src.safeguards import protocol_checks as checks
from tests.orchestrator.test_teaching import _chat

WEEKS = "Dạo này mình áp lực quá, mấy tuần nay không ngủ được"
UNIVERSITY = LearnerLevel.university


@pytest.mark.parametrize(
    ("text", "turns", "level", "situation", "expected"),
    [
        (WEEKS, 1, UNIVERSITY, "unclear", True),
        ("I've felt alone for weeks", 1, UNIVERSITY, "unclear", True),
        ("hôm nay mình hơi nản", 1, UNIVERSITY, "unclear", False),
        ("hôm nay mình hơi nản", 3, UNIVERSITY, "unclear", True),
        ("em buồn quá", 1, LearnerLevel.primary, "unclear", True),
        ("em nhiều bài quá, nản", 1, LearnerLevel.middle, "workload", False),
    ],
)
def test_when_a_real_person_is_suggested(text, turns, level, situation, expected) -> None:
    assert needs_real_help(text, turns, level, situation) is expected


def test_support_turns_count_the_stressed_messages_in_a_row() -> None:
    history = [("user", "giải thích đệ quy"), ("assistant", "..."), ("user", "mình nản quá")]
    assert support_turns(history, "vẫn chán học lắm") == 2
    assert support_turns([], "mình nản quá") == 1


def test_the_reply_names_a_real_person_even_when_the_ai_leaves_it_out(
    signed_in, monkeypatch
) -> None:
    seen: dict[str, str] = {}
    real = checks.run_text_card

    def no_person(llm, system, user, check, fallback=None, **kw):
        if kw.get("step") == "support_stressed":
            seen["user"] = user
            text = "Nghe bạn mệt thật. Bạn thử nghỉ 10 phút rồi kể mình nghe điều gì nặng nhất nhé?"
            return text, check(text), "rewrite"
        return real(llm, system, user, check, fallback, **kw)

    monkeypatch.setattr(checks, "run_text_card", no_person)
    body = _chat(signed_in, WEEKS)
    assert "Suggest real help: yes" in seen["user"]
    assert "support_stressed" in " ".join(body["checks_passed"])
    assert "phòng tư vấn" in body["text"] or "bạn bè" in body["text"]


def test_the_fixed_text_names_a_real_person_too(signed_in, monkeypatch) -> None:
    from src.ai.llm import LLMError

    def down(*args, **kwargs):
        raise LLMError("LLM_UNAVAILABLE", "test")

    monkeypatch.setattr(checks, "run_text_card", down)
    body = _chat(signed_in, WEEKS)
    assert "support_stressed:fallback" in body["checks_passed"]
    assert "phòng tư vấn" in body["text"]
