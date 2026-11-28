"""Review #11: the hard-tier token cap is checked on every call, not once per client."""

import threading

import httpx
import pytest

from src.ai import llm as llm_module
from src.ai.fallback import FallbackClient
from src.core.config import get_settings


def _reply(url: str, **kwargs) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "choices": [{"message": {"content": "Sonnet answer"}}],
            "usage": {"prompt_tokens": 40, "completion_tokens": 30},
        },
        request=httpx.Request("POST", url),
    )


def test_one_client_stops_using_the_hard_model_once_the_cap_is_reached(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    FallbackClient.reset()
    llm_module.reset_hard_budget()
    s = get_settings()
    monkeypatch.setattr(s, "LLM_PROVIDER", "stub")
    monkeypatch.setattr(s, "HARD_LLM_API_KEY", "sk-test")
    monkeypatch.setattr(s, "HARD_LLM_MODEL", "claude-sonnet-5-5")
    monkeypatch.setattr(s, "HARD_LLM_BASE_URL", "https://api.anthropic.com/v1")
    monkeypatch.setattr(s, "HARD_LLM_TOKEN_CAP", 60)
    posts: list[str] = []

    def post(url: str, **kwargs) -> httpx.Response:
        posts.append(url)
        return _reply(url, **kwargs)

    monkeypatch.setattr(httpx, "post", post)
    client = llm_module.get_llm(tier="hard")  # built while the cap is still free
    assert client.generate_text("sys", "first") == "Sonnet answer"  # 70 tokens: cap reached
    second = client.generate_text("sys", "second")  # same client, same request
    assert second.startswith("[stub AI]")
    assert len(posts) == 1
    assert client.tier_fallback is True


def test_the_token_counter_is_safe_across_threads() -> None:
    llm_module.reset_hard_budget()

    def work() -> None:
        for _ in range(2000):
            client = llm_module.LLMClient()
            client.tier = "hard"
            client.add_usage(1, 0, "hard-tier")

    threads = [threading.Thread(target=work) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert llm_module.get_hard_tokens_used() == 8 * 2000
