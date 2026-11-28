"""Claude requests leave out `temperature` and response_format (ADR 0016, IDEA-005).

Newer Claude models answer 400 "`temperature` is deprecated for this model" through the
OpenAI-compatible endpoint, which made every hard-tier call fall back to the free providers.
"""

import httpx
import pytest

from src.ai import openai_compat
from src.ai.openai_compat import GroqClient, HardTierClient, UserKeyClient


class _Reply:
    status_code = 200

    def json(self) -> dict:
        return {
            "choices": [{"message": {"content": "OK"}}],
            "usage": {"prompt_tokens": 3, "completion_tokens": 1},
        }


@pytest.fixture
def sent(monkeypatch: pytest.MonkeyPatch) -> list[dict]:
    bodies: list[dict] = []

    def fake_post(url: str, json: dict, headers: dict, timeout: float) -> _Reply:
        bodies.append(json)
        return _Reply()

    monkeypatch.setattr(openai_compat.httpx, "post", fake_post)
    return bodies


def test_hard_tier_sends_no_temperature_and_no_response_format(sent: list[dict]) -> None:
    """The hard tier (Claude) request body has neither field (ADR 0016)."""
    client = HardTierClient("https://api.anthropic.com/v1", "test-key", "claude-test")
    assert client.generate_text("Reply with one word.", "Say OK") == "OK"
    client._raw_text("sys", "user", json_mode=True)
    assert all("temperature" not in body for body in sent)
    assert all("response_format" not in body for body in sent)


def test_student_anthropic_key_sends_no_temperature(sent: list[dict]) -> None:
    """A student's own Anthropic key gets the same request shape (IDEA-005)."""
    client = UserKeyClient("anthropic", "test-key", "claude-test", user_id=7)
    client._raw_text("sys", "user", json_mode=True)
    assert "temperature" not in sent[-1]
    assert "response_format" not in sent[-1]


def test_other_providers_still_send_temperature(
    sent: list[dict], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Free providers keep temperature 0.2 (ai-integration.md prompt rules)."""
    monkeypatch.setattr(GroqClient, "_config", lambda self: ("https://x.test/v1", "k", "m"))
    GroqClient()._raw_text("sys", "user", json_mode=False)
    assert sent[-1]["temperature"] == 0.2


def test_httpx_is_the_transport() -> None:
    """Guard: the client posts through httpx, which the fixture replaces."""
    assert openai_compat.httpx is httpx
