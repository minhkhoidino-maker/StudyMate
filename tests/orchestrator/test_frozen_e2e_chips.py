"""E2E-09: quick-reply chips come from a detected topic only, never from a whole sentence."""

import pytest

from src.orchestrator.next_steps import teacher_replies, topic_of


@pytest.mark.parametrize(
    "text",
    ["Chưa học gì", "mình chưa học gì cả", "I haven't studied anything", "không biết", "ok"],
)
def test_a_statement_is_not_a_topic(text: str) -> None:
    assert topic_of(text) == ""
    assert teacher_replies(text, "vi") == []
    assert teacher_replies(text, "en") == []


def test_real_topics_still_get_chips() -> None:
    assert topic_of("Giải thích đệ quy là gì?") == "đệ quy"
    assert topic_of("c++ pointer") == "c++ pointer"
    assert teacher_replies("Explain recursion", "en")[0] == "Real-life example of recursion"
