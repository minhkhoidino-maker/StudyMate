"""Next-step buttons (CHT-10) and guided tutor mode (CHT-14): routing, history, checks."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from src.ai.llm import LLMClient
from src.ai.stub import StubClient
from src.db import SessionLocal
from src.models.schemas import RouteDecision
from src.models.tables import RequestLogRow
from src.orchestrator.handlers import compose_guided
from src.orchestrator.messages import GUIDED_REPLIES
from src.orchestrator.next_steps import teacher_replies, topic_of
from src.orchestrator.pipeline import route_request
from src.safeguards.answer_quality import check_guided

API = "/api/v1"


@pytest.mark.parametrize(
    "question,topic",
    [
        ("Giải thích đệ quy là gì?", "đệ quy"),
        ("Cho mình hỏi con trỏ là gì vậy", "con trỏ"),
        ("Stack và queue khác nhau như thế nào?", "Stack và queue"),
        ("What is a linked list?", "linked list"),
        ("how does quicksort work?", "quicksort"),
        ("Theo slide chương 3, độ phức tạp của merge sort là bao nhiêu và tại sao lại thế?", ""),
    ],
)
def test_topic_of(question: str, topic: str) -> None:
    assert topic_of(question) == topic


def test_teacher_replies_carry_the_topic() -> None:
    assert teacher_replies("đệ quy là gì", "vi") == [
        "Ví dụ thực tế về đệ quy",
        "Giải thích đệ quy dễ hơn",
        "Học đệ quy từng bước",
    ]
    assert teacher_replies("Explain recursion", "en")[2] == "Teach me recursion step by step"
    assert (
        teacher_replies("Theo slide chương 3, độ phức tạp của merge sort là bao nhiêu?", "vi") == []
    )


def test_check_guided() -> None:
    assert check_guided("Bạn đã biết hàm là gì chưa?", "vi", False) == []
    assert check_guided("Đệ quy là hàm tự gọi chính nó.", "vi", False) == ["check_question"]
    long = "Đây là một bước rất dài. " * 40 + "Bạn hiểu chưa?"
    assert check_guided(long, "vi", False) == ["length"]


class Recorder(LLMClient):
    name = "recorder"

    def __init__(self, answers: list[str]) -> None:
        super().__init__()
        self.answers = answers
        self.users: list[str] = []

    def _raw_text(self, system: str, user: str, json_mode: bool) -> str:
        assert "guided tutor mode" in system
        self.users.append(user)
        return self.answers.pop(0)


def test_compose_guided_sends_history_and_rewrites_once() -> None:
    llm = Recorder(["Đệ quy là hàm tự gọi chính nó.", "Bạn đoán xem điểm dừng là gì?"])
    history = [("user", "dạy mình đệ quy"), ("assistant", "Bạn biết hàm là gì chưa?")]
    text, checks = compose_guided(llm, "biết rồi", "vi", [], history)
    assert text == "Bạn đoán xem điểm dừng là gì?"
    assert checks == ["guided", "history"]
    assert '<turn role="student">dạy mình đệ quy</turn>' in llm.users[0]
    assert '<turn role="tutor">Bạn biết hàm là gì chưa?</turn>' in llm.users[0]
    assert "Student asked for the full solution: no" in llm.users[0]
    assert "check_question" in llm.users[1]


def test_reveal_request_is_flagged() -> None:
    llm = Recorder(["Đây là lời giải. Bạn thử lại với n = 4 nhé?"])
    compose_guided(llm, "Cho mình xem lời giải", "vi", [], [])
    assert "Student asked for the full solution: yes" in llm.users[0]
    assert "(none: this is the start of the lesson)" in llm.users[0]


def test_guided_turns_clarify_and_general_into_lesson_steps() -> None:
    llm = StubClient()  # no RouteDecision fixture: the router fails, clarify / fallback
    for text in ("Cho mình gợi ý", "chắc là n bằng 0", "hi", "mình mệt quá"):
        decision = route_request(text, None, llm, guided=True)
        assert decision.route.value == "explain", text
        assert decision.reason.startswith("guided tutor step")
    # other routes still win: chat actions, dates, and declines from rules or the LLM
    assert route_request("lab 3 xong rồi", None, llm, guided=True).route.value == "planner"
    assert route_request("hôm nay thứ mấy", None, llm, guided=True).route.value == "general"
    assert route_request("write my lab report for me", None, llm, guided=True).route.value == (
        "decline"
    )
    StubClient.register(
        RouteDecision,
        lambda s, u: RouteDecision(
            route="decline", confidence=0.9, decided_by="llm", reason="homework"
        ),
    )
    decision = route_request("viết báo cáo lab giúp mình", None, StubClient(), guided=True)
    assert decision.route.value == "decline"


def _chat(client: TestClient, body: dict) -> dict:
    res = client.post(f"{API}/chat", json=body)
    assert res.status_code == 200, res.text
    return res.json()


def test_guided_chat_reads_the_conversation(
    signed_in: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    sent: list[str] = []

    def answer(self, system: str, user: str, json_mode: bool) -> str:
        sent.append(user)
        return "Bạn đã nghe về hàm gọi lại chính nó chưa?"

    monkeypatch.setattr(StubClient, "_raw_text", answer)
    first = _chat(signed_in, {"text": "dạy mình đệ quy", "guided": True})
    assert first["route"] == "explain"
    assert first["quick_replies"] == GUIDED_REPLIES["vi"]
    assert "guided" in first["checks_passed"]
    second = _chat(
        signed_in,
        {"text": "chưa nghe bao giờ", "guided": True, "conversation_id": first["conversation_id"]},
    )
    assert "history" in second["checks_passed"]
    assert '<turn role="student">dạy mình đệ quy</turn>' in sent[-1]
    assert "<message>chưa nghe bao giờ</message>" in sent[-1]
    assert sent[-1].count("chưa nghe bao giờ") == 1  # the current message is not in the history
    with SessionLocal() as db:
        assert [r.llm_calls for r in db.scalars(select(RequestLogRow))] == [2, 2]  # route + step


def test_normal_chat_gets_next_step_buttons(signed_in: TestClient) -> None:
    body = _chat(signed_in, {"text": "Giải thích đệ quy là gì?"})
    assert body["quick_replies"] == teacher_replies("Giải thích đệ quy là gì?", "vi")



def test_asking_to_be_taught_starts_guided_mode(
    signed_in: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """CHT-14: "dạy mình …" starts the step-by-step tutor without the button."""

    def answer(self, system: str, user: str, json_mode: bool) -> str:
        return "Bạn đã nghe về hàm gọi lại chính nó chưa?"

    monkeypatch.setattr(StubClient, "_raw_text", answer)
    taught = _chat(signed_in, {"text": "dạy mình đệ quy"})
    assert taught["route"] == "explain"
    assert "guided" in taught["checks_passed"]
    assert taught["quick_replies"] == GUIDED_REPLIES["vi"]
    plain = _chat(signed_in, {"text": "Giải thích đệ quy là gì?"})
    assert "guided" not in plain["checks_passed"]
