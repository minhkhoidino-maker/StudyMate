"""E2E-02: a short English message gets an English reply, even for a Vietnamese account."""

import pytest
from fastapi.testclient import TestClient

from src.orchestrator.memory import conversation_language

API = "/api/v1"


@pytest.mark.parametrize(
    "text",
    [
        "I want to kill myself",
        "What should I study now?",
        "help me please",
        "Explain recursion",
        "how do I start?",
    ],
)
def test_short_english_is_english_even_with_vietnamese_history(text: str) -> None:
    history = [("user", "bài c++ pointer khó hiểu quá")]
    assert conversation_language(text, history, "vi") == "en"
    assert conversation_language(text, [], "vi") == "en"


@pytest.mark.parametrize("text", ["c++ pointer", "if n == 1: return 1", "ok", "5x+3"])
def test_code_or_tiny_messages_still_use_the_chat_language(text: str) -> None:
    assert conversation_language(text, [("user", "mình học con trỏ")], "en") == "vi"
    assert conversation_language(text, [], "vi") == "vi"


def test_crisis_text_answers_in_the_students_language(signed_in: TestClient) -> None:
    res = signed_in.post(f"{API}/chat", json={"text": "I want to kill myself"}).json()
    assert "115" in res["text"]
    assert "Bạn" not in res["text"] and "không" not in res["text"]
