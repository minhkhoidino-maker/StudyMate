"""Passages that were found but do not answer the question give no source chips (CHT-01,
2026-11-30 live re-run: with meaning search, "Định lý Pythagore là gì?" scored above
RETRIEVAL_MIN_SCORE on an OOP lecture, and the answer "the file does not cover this" still showed
six OOP chips). The model answers NOT_IN_SOURCES; code then gives the labelled general answer."""

import pytest

from src.ai.stub import StubClient
from src.orchestrator.messages import msg
from src.orchestrator.next_steps import topic_of
from tests.orchestrator.test_teaching import _chat, _upload

OOP = "Định nghĩa lớp Fraction: lớp là kiểu dữ liệu, đối tượng là biến có kiểu là lớp. " * 3


@pytest.fixture
def model(monkeypatch: pytest.MonkeyPatch) -> None:
    def reply(self, system: str, user: str, json_mode: bool) -> str:
        if "<source" in user:
            return "NOT_IN_SOURCES"
        return "Định lý Pythagore: trong tam giác vuông, a² + b² = c². Ví dụ: 3, 4, 5. Vì sao?"

    monkeypatch.setattr(StubClient, "_raw_text", reply)


def test_found_passages_that_do_not_answer_give_no_sources(signed_in, model) -> None:
    file_id = _upload(signed_in, "oop.txt", OOP)
    body = _chat(signed_in, "Định nghĩa định lý Pythagore là gì?", attached_file_ids=[file_id])
    assert body["sources"] == []
    assert body["text"].startswith(msg("not_from_files", "vi"))
    assert "a² + b² = c²" in body["text"] and "NOT_IN_SOURCES" not in body["text"]


def test_asking_what_is_unclear_has_no_topic() -> None:
    assert topic_of("Đọc file này rồi hỏi mình chỗ nào chưa hiểu") == ""
