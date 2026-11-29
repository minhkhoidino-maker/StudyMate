"""Claude (Haiku by default) as an everyday provider in LLM_PROVIDER (ADR 0016 update 2026-11-29):
the lead asked for the whole app on Claude Haiku. It reuses the hard-tier key, sends no
temperature or response_format, and falls back to the next provider like any other."""

import pytest

from src.ai import openai_compat
from src.ai.fallback import FallbackClient
from src.ai.llm import PROVIDERS, LLMError, provider_label
from src.ai.openai_compat import AnthropicClient
from src.core.config import get_settings


class _Reply:
    status_code = 200

    def json(self) -> dict:
        return {
            "choices": [{"message": {"content": '{"ok": true}'}}],
            "usage": {"prompt_tokens": 3, "completion_tokens": 1},
        }


@pytest.fixture
def settings(monkeypatch: pytest.MonkeyPatch):
    def use(**values: str):
        for key, value in values.items():
            monkeypatch.setenv(key, value)
        get_settings.cache_clear()
        return get_settings()

    yield use
    get_settings.cache_clear()


def test_it_uses_the_hard_tier_key_and_haiku_by_default(settings, monkeypatch) -> None:
    settings(ANTHROPIC_API_KEY="", ANTHROPIC_MODEL="", HARD_LLM_API_KEY="hard-key")
    sent: list[tuple[str, dict, dict]] = []

    def fake_post(url: str, json: dict, headers: dict, timeout: float) -> _Reply:
        sent.append((url, json, headers))
        return _Reply()

    monkeypatch.setattr(openai_compat.httpx, "post", fake_post)
    client = AnthropicClient()
    client._raw_text("sys", "user", json_mode=True)
    url, body, headers = sent[-1]
    assert url == "https://api.anthropic.com/v1/chat/completions"
    assert body["model"] == "claude-haiku-5-5" and headers["Authorization"] == "Bearer hard-key"
    assert "temperature" not in body and "response_format" not in body
    assert provider_label("anthropic") == "anthropic claude-haiku-5-5"


def test_its_own_key_and_model_win(settings) -> None:
    settings(ANTHROPIC_API_KEY="own", ANTHROPIC_MODEL="claude-sonnet-5-5", HARD_LLM_API_KEY="h")
    client = AnthropicClient()
    assert client.model == "claude-sonnet-5-5" and client._headers["Authorization"] == "Bearer own"


def test_without_any_key_it_is_left_out_of_the_chain(settings) -> None:
    settings(ANTHROPIC_API_KEY="", HARD_LLM_API_KEY="")
    with pytest.raises(LLMError):
        AnthropicClient()
    assert "anthropic" in PROVIDERS


def test_when_claude_fails_the_next_provider_answers(settings, monkeypatch) -> None:
    settings(LLM_PROVIDER="anthropic,stub", ANTHROPIC_API_KEY="k", HARD_LLM_API_KEY="")

    def down(*args, **kwargs):
        raise LLMError("LLM_UNAVAILABLE", "test")

    monkeypatch.setattr(AnthropicClient, "_raw_text", down)
    client = FallbackClient(["anthropic", "stub"])
    assert client.generate_text("sys", "hello")
    assert client.answered_by == "stub"


def test_a_json_request_ends_with_a_json_reminder(settings, monkeypatch) -> None:
    """Without response_format Haiku sometimes followed a card's "plain sentences" line and
    answered in prose; the reminder goes last in the user message (2026-11-29)."""
    settings(ANTHROPIC_API_KEY="k", ANTHROPIC_MODEL="")
    sent: list[dict] = []

    def fake_post(url: str, json: dict, headers: dict, timeout: float) -> _Reply:
        sent.append(json)
        return _Reply()

    monkeypatch.setattr(openai_compat.httpx, "post", fake_post)
    client = AnthropicClient()
    client._raw_text("sys", "question", json_mode=True)
    assert sent[-1]["messages"][-1]["content"].endswith(openai_compat.JSON_REMINDER)
    client._raw_text("sys", "question", json_mode=False)
    assert sent[-1]["messages"][-1]["content"] == "question"
