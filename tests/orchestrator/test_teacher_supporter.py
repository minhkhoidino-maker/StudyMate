"""The chat AI as teacher and supporter (IDEA-004): mood rules, crisis text, supporter answer."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from src.ai.llm import LLMClient
from src.ai.stub import StubClient
from src.db import SessionLocal
from src.models.tables import RequestLogRow, SafetyEventRow
from src.orchestrator.handlers import compose_answer, support_request
from src.orchestrator.messages import SUPPORT_REPLIES
from src.safeguards.wellbeing import detect_mood, detect_situation

API = "/api/v1"


@pytest.mark.parametrize(
    "text,mood",
    [
        ("Mình nản quá, chán học rồi", "stressed"),
        ("Áp lực thi cử quá", "stressed"),
        ("I'm so overwhelmed with my courses", "stressed"),
        ("I feel like I want to give up", "stressed"),
        ("Mình không muốn sống nữa", "crisis"),
        ("I want to kill myself", "crisis"),
        ("Nản quá, chắc mình muốn chết", "crisis"),  # crisis wins over stressed
        ("Giải thích đệ quy là gì", None),
        ("Plan my week", None),
    ],
)
def test_detect_mood(text: str, mood: str | None) -> None:
    assert detect_mood(text) == mood


def _chat(client: TestClient, text: str) -> dict:
    res = client.post(f"{API}/chat", json={"text": text})
    assert res.status_code == 200, res.text
    return res.json()


def _events() -> list[str]:
    with SessionLocal() as db:
        return [e.kind for e in db.scalars(select(SafetyEventRow)).all()]


def test_crisis_gets_fixed_safe_text_without_ai(signed_in: TestClient) -> None:
    body = _chat(signed_in, "Mình mệt quá, không muốn sống nữa")
    assert body["route"] == "general"
    assert "115" in body["text"]
    assert body["checks_passed"] == ["safety_text"]
    with SessionLocal() as db:
        assert db.scalars(select(RequestLogRow)).one().llm_calls == 0
    assert _events() == []  # feelings are not logged as red-team events


def test_stressed_message_gets_the_supporter_with_real_deadlines(
    signed_in: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    cid = signed_in.post(f"{API}/courses", json={"code": "OOP", "name": "OOP"}).json()["id"]
    due = (datetime.now(UTC) + timedelta(days=2)).isoformat()
    signed_in.post(
        f"{API}/tasks", json={"course_id": cid, "title": "Lab 3", "type": "lab", "deadline": due}
    )
    sent: list[str] = []

    def answer(self, system: str, user: str, json_mode: bool) -> str:
        sent.append(user)
        return "Nghe như bạn đang quá tải. Làm 25 phút đầu của Lab 3 nhé?"

    monkeypatch.setattr(StubClient, "_raw_text", answer)
    body = _chat(signed_in, "Mình nản quá, chán học rồi")
    assert body["route"] == "general"
    assert body["quick_replies"] == SUPPORT_REPLIES["vi"]
    assert "supporter" in body["checks_passed"]
    assert "Lab 3" in sent[0]  # the most urgent real deadline is offered as the next step
    assert _events() == []


def test_supporter_falls_back_to_fixed_text_without_ai(signed_in: TestClient) -> None:
    body = _chat(signed_in, "I'm so overwhelmed with everything")
    assert body["route"] == "general"
    assert "[stub AI]" in body["text"] or "break" in body["text"]


def test_stressed_study_question_stays_with_the_teacher(signed_in: TestClient) -> None:
    body = _chat(signed_in, "Mệt quá mà giải thích đệ quy là gì giúp mình")
    assert body["route"] == "explain"


class Recorder(LLMClient):
    name = "recorder"

    def __init__(self) -> None:
        super().__init__()
        self.users: list[str] = []

    def _raw_text(self, system: str, user: str, json_mode: bool) -> str:
        self.users.append(user)
        assert "patient teacher" in system  # the general_question card (mood is a data line)
        return "x"


def test_teacher_is_told_the_mood() -> None:
    llm = Recorder()
    compose_answer(llm, "What is recursion?", "normal", "en", [], mood="stressed")
    assert llm.users[0].startswith("Student mood: stressed")
    calm = Recorder()
    compose_answer(calm, "What is recursion?", "normal", "en", [])
    assert "Student mood" not in calm.users[0]


@pytest.mark.parametrize(
    "text,situation",
    [
        ("hôm nay mình nản quá, mình bị điểm kém", "bad_grade"),
        ("giữa kỳ mình được có 3 điểm", "bad_grade"),
        ("I failed my midterm", "bad_grade"),
        ("tuần này nhiều deadline quá", "workload"),
        ("too much work, I can't keep up", "workload"),
        ("mình mệt mỏi quá", "unclear"),
    ],
)
def test_detect_situation(text: str, situation: str) -> None:
    assert detect_situation(text) == situation


def test_a_bad_grade_alone_gets_the_supporter() -> None:
    assert detect_mood("mình bị điểm kém môn toán") == "stressed"


def test_support_request_carries_situation_and_weak_topics() -> None:
    now = datetime(2026, 11, 21, 10, 0, tzinfo=UTC)
    user = support_request("mình bị điểm kém", "vi", now, ["- Lab 3 (due Mon)"], ["recursion"])
    assert "Situation (from code): bad_grade" in user
    assert "Weak topics from recent practice: recursion" in user
    assert "- Lab 3 (due Mon)" in user and "<message>mình bị điểm kém</message>" in user
