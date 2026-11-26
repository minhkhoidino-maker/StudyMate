"""The student's own AI key (IDEA-005). No network: httpx in openai_compat is faked."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from src.ai import openai_compat
from src.ai.fallback import FallbackClient
from src.core.config import get_settings
from src.core.security import decrypt_secret, encrypt_secret
from src.db import SessionLocal
from src.models.tables import UserAiKeyRow

API = "/api/v1"
KEY = "sk-or-test-1234abcd"
MODELS = ["openai/gpt-4o-mini", "anthropic/claude-sonnet-5-5", "openai/text-embedding-3-small"]


class _Res:
    def __init__(self, status: int, body: dict) -> None:
        self.status_code = status
        self._body = body

    def json(self) -> dict:
        return self._body


@pytest.fixture
def fake_provider(monkeypatch: pytest.MonkeyPatch) -> dict:
    """A fake OpenRouter: lists MODELS and answers chats. Set state["fail"] to refuse calls."""
    FallbackClient.reset()
    state: dict = {"fail": False, "chats": []}

    def get(url: str, headers: dict, timeout: float) -> _Res:
        if headers.get("Authorization") != f"Bearer {KEY}":
            return _Res(401, {"error": {"message": "Invalid API key"}})
        return _Res(200, {"data": [{"id": m} for m in MODELS]})

    def post(url: str, json: dict, headers: dict, timeout: float) -> _Res:
        state["chats"].append((url, json["model"]))
        if state["fail"]:
            return _Res(402, {"error": {"message": "No credit left"}})
        return _Res(200, {"choices": [{"message": {"content": "OK từ key của bạn"}}]})

    monkeypatch.setattr(openai_compat.httpx, "get", get)
    monkeypatch.setattr(openai_compat.httpx, "post", post)
    return state


def test_encrypt_round_trip_and_changed_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    token = encrypt_secret(KEY)
    assert KEY not in token and decrypt_secret(token) == KEY
    monkeypatch.setattr(get_settings(), "SECRET_KEY", "another-secret")
    assert decrypt_secret(token) is None


def test_save_picks_the_strongest_model_and_hides_the_key(
    signed_in: TestClient, fake_provider: dict
) -> None:
    res = signed_in.put(f"{API}/settings/ai-key", json={"provider": "openrouter", "api_key": KEY})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["model"] == "anthropic/claude-sonnet-5-5" and body["status"] == "ok"
    assert body["key_hint"] == "…abcd" and KEY not in res.text
    assert [m["id"] for m in body["models"]] == MODELS[1::-1]  # embeddings left out
    with SessionLocal() as db:
        row = db.scalars(select(UserAiKeyRow)).one()
        assert KEY not in row.key_encrypted and decrypt_secret(row.key_encrypted) == KEY
    assert signed_in.get(f"{API}/settings/ai-key").json()["provider"] == "openrouter"


def test_a_refused_key_is_not_stored(signed_in: TestClient, fake_provider: dict) -> None:
    res = signed_in.put(
        f"{API}/settings/ai-key", json={"provider": "openrouter", "api_key": "sk-or-wrong-key"}
    )
    assert res.status_code == 400 and res.json()["error"]["code"] == "AI_KEY_INVALID"
    assert res.json()["error"]["message"].startswith("openrouter error 401: Invalid API key")
    assert signed_in.get(f"{API}/settings/ai-key").json() is None


def test_unknown_model_and_model_change(signed_in: TestClient, fake_provider: dict) -> None:
    bad = signed_in.put(
        f"{API}/settings/ai-key",
        json={"provider": "openrouter", "api_key": KEY, "model": "gpt-9"},
    )
    assert bad.json()["error"]["code"] == "AI_KEY_MODEL_UNKNOWN"
    signed_in.put(f"{API}/settings/ai-key", json={"provider": "openrouter", "api_key": KEY})
    res = signed_in.patch(f"{API}/settings/ai-key", json={"model": "openai/gpt-4o-mini"})
    assert res.status_code == 200 and res.json()["model"] == "openai/gpt-4o-mini"


def test_test_records_a_failure_and_delete_forgets(
    signed_in: TestClient, fake_provider: dict
) -> None:
    signed_in.put(f"{API}/settings/ai-key", json={"provider": "openrouter", "api_key": KEY})
    fake_provider["fail"] = True
    body = signed_in.post(f"{API}/settings/ai-key/test").json()
    assert body["status"] == "failed" and "No credit left" in body["message"]
    assert signed_in.delete(f"{API}/settings/ai-key").status_code == 204
    assert signed_in.get(f"{API}/settings/ai-key").json() is None


def test_chat_tries_the_own_key_first_then_falls_back(
    signed_in: TestClient, fake_provider: dict
) -> None:
    signed_in.put(f"{API}/settings/ai-key", json={"provider": "openrouter", "api_key": KEY})
    first = signed_in.post(f"{API}/chat", json={"text": "giải thích đệ quy"}).json()
    assert "OK từ key của bạn" in first["text"]
    assert fake_provider["chats"][-1] == (
        "https://openrouter.ai/api/v1/chat/completions",
        "anthropic/claude-sonnet-5-5",
    )
    fake_provider["fail"] = True
    second = signed_in.post(f"{API}/chat", json={"text": "giải thích con trỏ"}).json()
    assert "[stub AI]" in second["text"]  # the team's provider answered


def test_default_secret_key_blocks_saving(
    signed_in: TestClient, fake_provider: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R7: with the published default SECRET_KEY the encryption protects nothing, so outside the
    tests no key is stored (and the provider is not even called)."""
    s = get_settings()
    monkeypatch.setattr(s, "APP_ENV", "dev")
    monkeypatch.setattr(s, "SECRET_KEY", "change-me")
    res = signed_in.put(f"{API}/settings/ai-key", json={"provider": "openrouter", "api_key": KEY})
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "AI_KEY_SECRET_NOT_SET"
    assert fake_provider["chats"] == []
    with SessionLocal() as db:
        assert db.scalar(select(UserAiKeyRow)) is None
    monkeypatch.setattr(s, "SECRET_KEY", "a-long-random-secret-set-by-the-admin")
    res = signed_in.put(f"{API}/settings/ai-key", json={"provider": "openrouter", "api_key": KEY})
    assert res.status_code == 200


def test_key_checks_are_rate_limited(
    signed_in: TestClient, fake_provider: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R7: each save / test / model switch calls the provider, so they are limited per user."""
    monkeypatch.setattr(get_settings(), "AI_KEY_CHECKS_PER_HOUR", 2)
    body = {"provider": "openrouter", "api_key": KEY}
    assert signed_in.put(f"{API}/settings/ai-key", json=body).status_code == 200
    assert signed_in.post(f"{API}/settings/ai-key/test").status_code == 200
    res = signed_in.post(f"{API}/settings/ai-key/test")
    assert res.status_code == 429 and res.json()["error"]["code"] == "RATE_LIMITED"
    assert signed_in.get(f"{API}/settings/ai-key").status_code == 200  # reading is not limited
