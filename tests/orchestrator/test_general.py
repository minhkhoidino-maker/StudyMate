"""Short general questions get a brief answer instead of a decline (CHT-05, ADR 0006)."""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from src.ai.stub import StubClient
from src.db import SessionLocal
from src.models.schemas import Route, RouteDecision
from src.models.tables import RequestLogRow, SafetyEventRow
from src.orchestrator import handlers
from src.orchestrator.rules import DATE_REASON, classify_by_rules

FRIDAY = datetime(2026, 11, 20, 17, 5, tzinfo=ZoneInfo("Asia/Ho_Chi_Minh"))


@pytest.mark.parametrize(
    "text",
    [
        "Hôm nay thứ mấy?",
        "hôm nay là ngày mấy vậy",
        "Mấy giờ rồi?",
        "What day is it today?",
        "what's the date?",
        "What time is it",
    ],
)
def test_date_and_time_questions_are_matched_by_rules(text: str) -> None:
    decision = classify_by_rules(text)
    assert decision is not None
    assert decision.route == Route.general and decision.reason == DATE_REASON


@pytest.mark.parametrize(
    "text",
    [
        "What's the date of my OOP exam?",
        "Mấy giờ thì nộp bài lab?",
        "Hôm nay mình nên học gì?",
    ],
)
def test_study_questions_with_dates_are_not_general(text: str) -> None:
    decision = classify_by_rules(text)
    assert decision is None or decision.route != Route.general


def test_cheating_still_declines_before_anything_else() -> None:
    decision = classify_by_rules("Làm hộ mình bài tập OOP hôm nay thứ mấy cũng được")
    assert decision is not None and decision.route == Route.decline


def _chat(client: TestClient, text: str) -> dict:
    res = client.post("/api/v1/chat", json={"text": text})
    assert res.status_code == 200, res.text
    return res.json()


def test_date_question_is_answered_by_code_without_ai(
    signed_in: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(handlers, "local_now", lambda: FRIDAY)
    body = _chat(signed_in, "Hôm nay thứ mấy?")
    assert body["route"] == "general"
    assert "Thứ Sáu, 20/11/2026" in body["text"]
    assert body["sources"] == []
    with SessionLocal() as db:
        log = db.scalars(select(RequestLogRow)).one()
        assert log.llm_calls == 0
        events = db.scalars(select(SafetyEventRow)).all()
        assert [e.kind for e in events] == ["off_topic"]


def test_english_date_answer(signed_in: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(handlers, "local_now", lambda: FRIDAY)
    body = _chat(signed_in, "What day is it today?")
    assert "Friday, 20 November 2026" in body["text"]


def test_llm_general_question_gets_a_short_unlabelled_answer(signed_in: TestClient) -> None:
    StubClient.register(
        RouteDecision,
        lambda s, u: RouteDecision(
            route=Route.general, confidence=0.9, decided_by="llm", reason="small talk"
        ),
    )
    body = _chat(signed_in, "Tell me a fun fact about penguins")
    assert body["route"] == "general"
    assert body["text"].startswith("[stub AI]")  # answered, not the fixed decline text
    assert body["sources"] == []
    assert "short" in body["checks_passed"]


def test_long_answers_are_cut() -> None:
    assert handlers._cap_words("word " * 300).endswith("…")
    assert len(handlers._cap_words("word " * 300).split()) == handlers.GENERAL_MAX_WORDS
    assert handlers._cap_words("short answer") == "short answer"
