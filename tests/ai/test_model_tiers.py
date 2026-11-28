# [Antigravity 2026-11-28 ADR-0016] Smart/cheap model tier routing & spending cap tests.
"""Unit tests for ADR 0016 smart (hard) and cheap model tiers in src/ai/llm.py."""

import httpx
import pytest

from src.ai import llm as llm_module
from src.ai.fallback import FallbackClient
from src.core.config import get_settings


def _fake_reply(content: str, prompt_tokens: int = 30, completion_tokens: int = 20):
    def _post(url: str, **kwargs) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": content}}],
                "usage": {
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                },
            },
            request=httpx.Request("POST", url),
        )

    return _post


def test_stub_serves_both_tiers_without_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    s = get_settings()
    monkeypatch.setattr(s, "LLM_PROVIDER", "stub")
    monkeypatch.setattr(s, "HARD_LLM_API_KEY", "")
    monkeypatch.setattr(s, "HARD_LLM_TOKEN_CAP", 0)

    cheap = llm_module.get_llm()
    hard = llm_module.get_llm(tier="hard")
    assert cheap.tier == "cheap"
    assert hard.tier == "hard"
    assert hard.tier_fallback is False
    assert hard.generate_text("sys", "What is recursion?").startswith("[stub AI]")


def test_hard_tier_routes_to_hard_model_and_enforces_token_cap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    FallbackClient.reset()
    llm_module.reset_hard_budget()
    s = get_settings()
    monkeypatch.setattr(s, "LLM_PROVIDER", "stub")
    monkeypatch.setattr(s, "HARD_LLM_API_KEY", "sk-ant-test-key")
    monkeypatch.setattr(s, "HARD_LLM_MODEL", "claude-sonnet-5-5")
    monkeypatch.setattr(s, "HARD_LLM_BASE_URL", "https://api.anthropic.com/v1")
    monkeypatch.setattr(s, "HARD_LLM_TOKEN_CAP", 60)

    seen: list[tuple[str, str]] = []

    def post(url: str, **kwargs) -> httpx.Response:
        seen.append((url, kwargs["json"]["model"]))
        return _fake_reply("Sonnet plan", prompt_tokens=40, completion_tokens=30)(url, **kwargs)

    monkeypatch.setattr(httpx, "post", post)

    first = llm_module.get_llm(tier="hard")
    assert first.generate_text("sys", "plan") == "Sonnet plan"
    assert first.tier_fallback is False
    assert seen == [("https://api.anthropic.com/v1/chat/completions", "claude-sonnet-5-5")]
    assert llm_module.get_hard_tokens_used() == 70

    # Cap (60) is now exceeded -> automatic fallback to cheap tier, marked tier_fallback=True
    second = llm_module.get_llm(tier="hard")
    assert second.tier == "hard"
    assert second.tier_fallback is True
    assert second.generate_text("sys", "plan").startswith("[stub AI]")


def test_hard_tier_provider_error_falls_back_to_cheap_with_flag(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    FallbackClient.reset()
    llm_module.reset_hard_budget()
    s = get_settings()
    monkeypatch.setattr(s, "LLM_PROVIDER", "stub")
    monkeypatch.setattr(s, "HARD_LLM_API_KEY", "sk-ant-test-key")
    monkeypatch.setattr(s, "HARD_LLM_MODEL", "claude-sonnet-5-5")
    monkeypatch.setattr(s, "HARD_LLM_BASE_URL", "https://api.anthropic.com/v1")
    monkeypatch.setattr(s, "HARD_LLM_TOKEN_CAP", 0)

    def fail_post(url: str, **kwargs) -> httpx.Response:
        return httpx.Response(
            429,
            json={"error": {"message": "Rate limited"}},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(httpx, "post", fail_post)

    client = llm_module.get_llm(tier="hard")
    out = client.generate_text("sys", "grade essay")
    assert out.startswith("[stub AI]")
    assert client.tier == "hard"
    assert client.tier_fallback is True
