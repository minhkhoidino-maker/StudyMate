"""AI usage in Settings (SET-05, schema v1.12): tokens counted per provider and summed per day."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from src.ai import openai_compat
from src.ai.fallback import FallbackClient
from src.ai.llm import LLMClient, LLMError, _provider
from src.auth.ai_usage import usage_label
from src.core.config import get_settings
from src.db import SessionLocal, utcnow
from src.models.tables import AiUsageLogRow, ConversationRow, RequestLogRow, UserRow

API = "/api/v1"


class _Res:
    def __init__(self, status: int, body: dict) -> None:
        self.status_code = status
        self._body = body

    def json(self) -> dict:
        return self._body


def test_groq_reports_its_tokens(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "GROQ_API_KEY", "gsk-test")
    reply = {
        "choices": [{"message": {"content": "hi"}}],
        "usage": {"prompt_tokens": 120, "completion_tokens": 30},
    }
    monkeypatch.setattr(openai_compat.httpx, "post", lambda *a, **k: _Res(200, reply))
    client = _provider("groq")()
    client.generate_text("sys", "hello")
    assert (client.tokens_in, client.tokens_out, client.main_provider) == (120, 30, "groq")


class _Fake(LLMClient):
    def __init__(self, name: str, tokens: tuple[int, int], fails: bool = False) -> None:
        super().__init__()
        self.name, self.tokens, self.fails = name, tokens, fails

    def _raw_text(self, system: str, user: str, json_mode: bool) -> str:
        self.add_usage(*self.tokens)
        if self.fails:
            raise LLMError("LLM_BAD_OUTPUT", "empty")
        return "hi"


def test_fallback_sums_every_provider_and_names_the_biggest() -> None:
    """A provider that answered badly still used tokens; the request is filed under the one
    that used the most."""
    FallbackClient.reset()
    llm = FallbackClient(
        [], first=[_Fake("groq", (500, 0), fails=True), _Fake("gemini", (900, 80))]
    )
    assert llm.generate_text("sys", "hello") == "hi"
    assert (llm.tokens_in, llm.tokens_out) == (1400, 80)
    assert llm.usage == {"groq": [500, 0], "gemini": [900, 80]}
    assert llm.main_provider == "gemini"


def test_usage_label_hides_the_user_id() -> None:
    assert usage_label("user12-openrouter") == "own:openrouter"
    assert usage_label("groq") == "groq"
    assert usage_label(None) is None


def _log(user_id: int, provider: str | None, tokens: tuple[int, int], days_ago: int = 0) -> None:
    with SessionLocal() as db:
        conv = ConversationRow(user_id=user_id, title="t")
        db.add(conv)
        db.flush()
        db.add(
            RequestLogRow(
                user_id=user_id,
                conversation_id=conv.id,
                route="explain",
                decided_by="llm",
                confidence=0.9,
                latency_ms=10,
                provider=provider,
                tokens_in=tokens[0],
                tokens_out=tokens[1],
                created_at=utcnow() - timedelta(days=days_ago),
            )
        )
        db.commit()


def test_settings_shows_today_and_the_last_7_days(signed_in: TestClient) -> None:
    with SessionLocal() as db:
        me = db.scalar(select(UserRow.id))
    _log(me, "groq", (3000, 500))
    _log(me, "groq", (1000, 200))
    _log(me, "gemini", (400, 100), days_ago=3)
    _log(me, "groq", (9999, 9999), days_ago=8)  # older than a week
    _log(me, None, (0, 0))  # offline stub: no provider, not shown
    body = signed_in.get(f"{API}/settings/ai-usage").json()
    assert body["today"] == [
        {
            "provider": "groq",
            "requests": 2,
            "tokens_in": 4000,
            "tokens_out": 700,
            "tokens_per_minute": 8000,
        }
    ]
    assert [(r["provider"], r["requests"]) for r in body["last_7_days"]] == [
        ("groq", 2),
        ("gemini", 1),
    ]
    assert body["last_7_days"][1]["tokens_per_minute"] is None


def test_usage_is_private(signed_in: TestClient, client: TestClient) -> None:
    with SessionLocal() as db:
        other = UserRow(name="B", email="b@example.com", password_hash="x")
        db.add(other)
        db.commit()
        other_id = other.id
    _log(other_id, "groq", (5000, 500))
    assert signed_in.get(f"{API}/settings/ai-usage").json() == {
        "today": [],
        "last_7_days": [],
        "today_by_feature": [],
        "last_7_days_by_feature": [],
    }


# --- v1.13: AI use outside chat ---------------------------------------------------------------
def _fake_llm(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every get_llm() returns a fake Groq client that reports 100 + 20 tokens per call."""
    from src.ai import llm as llm_module

    monkeypatch.setattr(llm_module, "_build", lambda names, key: _Fake("groq", (100, 20)))


def test_task_parsing_is_counted_as_planner(
    signed_in: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The planner router counts its AI calls; the fake answer is bad JSON, so it is retried
    once and both calls are counted (their tokens were used)."""
    _fake_llm(monkeypatch)
    signed_in.post(f"{API}/courses", json={"code": "CSC1", "name": "Algo"})
    signed_in.post(f"{API}/tasks/parse", json={"text": "lab 3 due Friday"})
    with SessionLocal() as db:
        rows = list(db.scalars(select(AiUsageLogRow)))
    assert [(r.feature, r.provider, r.llm_calls, r.tokens_in, r.tokens_out) for r in rows] == [
        ("planner", "groq", 2, 200, 40)
    ]
    body = signed_in.get(f"{API}/settings/ai-usage").json()
    assert body["today_by_feature"] == [
        {"feature": "planner", "requests": 1, "tokens_in": 200, "tokens_out": 40}
    ]
    assert body["today"][0]["provider"] == "groq"


def test_chat_and_plain_requests_add_no_usage_row(
    signed_in: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Chat is already in RequestLog; a request that never calls the AI stores nothing."""
    _fake_llm(monkeypatch)
    signed_in.post(f"{API}/chat", json={"text": "giải thích đệ quy"})
    signed_in.get(f"{API}/tasks")
    with SessionLocal() as db:
        assert list(db.scalars(select(AiUsageLogRow))) == []


def test_chat_and_features_add_up_per_service(signed_in: TestClient) -> None:
    with SessionLocal() as db:
        me = db.scalar(select(UserRow.id))
        db.add(
            AiUsageLogRow(
                user_id=me,
                feature="exam",
                provider="groq",
                llm_calls=3,
                tokens_in=900,
                tokens_out=300,
            )
        )
        db.add(AiUsageLogRow(user_id=me, feature="library", provider=None, llm_calls=1))  # stub
        db.commit()
    _log(me, "groq", (100, 50))
    body = signed_in.get(f"{API}/settings/ai-usage").json()
    assert [(r["provider"], r["requests"], r["tokens_in"]) for r in body["today"]] == [
        ("groq", 2, 1000)
    ]
    assert [(r["feature"], r["requests"]) for r in body["today_by_feature"]] == [
        ("exam", 1),
        ("chat", 1),
    ]


def test_background_photo_reading_is_counted_as_library(
    signed_in: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Reading an uploaded photo runs as a background task after the reply; it still counts."""
    _fake_llm(monkeypatch)
    png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
    signed_in.post(f"{API}/files", files={"file": ("notes.png", png, "image/png")})
    with SessionLocal() as db:
        rows = list(db.scalars(select(AiUsageLogRow)))
    assert [(r.feature, r.llm_calls) for r in rows] == [("library", 1)]
