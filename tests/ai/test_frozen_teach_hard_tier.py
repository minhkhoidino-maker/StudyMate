# FROZEN (2026-11-28, teaching-quality trace for the lead): change only with the lead's OK.
"""The hard tier after the 2026-11-28 trace (ADR 0016 update, LIB-15, CHT-11).

Trace: every Claude lesson plan ended in "hard-tier unreachable: ReadTimeout" after the shared
20 s LLM_TIMEOUT_S, and pictures only went to Gemini (over quota), so the lead's slides lost every
figure. These tests lock: the hard tier's own timeout, answer cap and effort; Claude reading a
picture as an OpenAI-compatible image_url data URI (shrunk first); the image reader trying the
free reader and then Claude; and the call log behind "Why this answer?".
"""

import base64
import io

import httpx
import pytest
from PIL import Image

from src.ai import llm as llm_module
from src.ai import openai_compat
from src.ai.fallback import FallbackClient
from src.ai.llm import ai_step
from src.ai.openai_compat import HardTierClient
from src.core.config import get_settings
from src.models.schemas import OcrResult


@pytest.fixture
def hard(monkeypatch: pytest.MonkeyPatch) -> list[dict]:
    """A configured hard tier whose HTTP calls are recorded (no network)."""
    FallbackClient.reset()
    llm_module.reset_hard_budget()
    s = get_settings()
    monkeypatch.setattr(s, "LLM_PROVIDER", "stub")
    monkeypatch.setattr(s, "HARD_LLM_API_KEY", "sk-test")
    monkeypatch.setattr(s, "HARD_LLM_PROVIDER", "anthropic")
    monkeypatch.setattr(s, "HARD_LLM_MODEL", "claude-test")
    monkeypatch.setattr(s, "HARD_LLM_BASE_URL", "https://api.anthropic.com/v1")
    monkeypatch.setattr(s, "HARD_LLM_TOKEN_CAP", 0)
    monkeypatch.setattr(s, "HARD_LLM_TIMEOUT_S", 90.0)
    monkeypatch.setattr(s, "HARD_LLM_MAX_TOKENS", 5000)
    monkeypatch.setattr(s, "HARD_LLM_EFFORT", "low")
    sent: list[dict] = []

    def post(url: str, json: dict, headers: dict, timeout: float) -> httpx.Response:
        sent.append({"url": url, "body": json, "timeout": timeout})
        content = '{"text": "Supply > Demand", "confidence": 0.9}'
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": content}}],
                "usage": {"prompt_tokens": 50, "completion_tokens": 10},
            },
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(openai_compat.httpx, "post", post)
    return sent


def _png(width: int, height: int) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (width, height), "white").save(out, "PNG")
    return out.getvalue()


def test_hard_tier_has_its_own_timeout_answer_cap_and_effort(hard: list[dict]) -> None:
    """A lesson plan takes Claude 25-60 s: the hard tier does not use the 20 s timeout."""
    client = HardTierClient("https://api.anthropic.com/v1", "sk-test", "claude-test")
    client.generate_text("Reply with one word.", "Say OK")
    body = hard[-1]["body"]
    assert hard[-1]["timeout"] == 90.0 != get_settings().LLM_TIMEOUT_S
    assert body["max_tokens"] == 5000 and body["reasoning_effort"] == "low"
    assert "temperature" not in body and "response_format" not in body


def test_hard_tier_reads_a_picture_as_a_shrunk_data_uri(hard: list[dict]) -> None:
    """The picture goes as an image_url part with a base64 data URI, at most 1024 px a side."""
    client = HardTierClient("https://api.anthropic.com/v1", "sk-test", "claude-test")
    result = client.read_image("Describe it.", _png(2400, 1200), "image/png", OcrResult)
    assert result.text == "Supply > Demand"
    content = hard[-1]["body"]["messages"][1]["content"]
    image = next(part for part in content if part["type"] == "image_url")
    head, data = image["image_url"]["url"].split(",", 1)
    assert head == "data:image/jpeg;base64"
    with Image.open(io.BytesIO(base64.b64decode(data))) as im:
        assert max(im.size) == 1024


def test_the_image_reader_ends_with_the_hard_tier_and_charges_it(hard: list[dict]) -> None:
    """get_llm(vision=True): the free readers first (none can read pictures with the stub),
    then Claude; its tokens count against HARD_LLM_TOKEN_CAP."""
    reader = llm_module.get_llm(vision=True)
    assert reader.clients[-1].name == "hard-tier"
    reader.read_image("Describe it.", _png(300, 200), "image/png", OcrResult)
    assert len(hard) == 1 and llm_module.get_hard_tokens_used() == 60
    assert reader.call_log[-1]["provider"] == "anthropic claude-test"


def test_the_call_log_names_step_tier_provider_and_fallback(
    hard: list[dict], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each AI call is logged with its step, tier and answering provider; a hard call that a
    free provider answered is marked as a fallback (CHT-11: visible in "Why this answer?")."""
    client = llm_module.get_llm(tier="hard")
    with ai_step("lesson_unit:teach"):
        client.generate_text("sys", "user")
    first = client.call_log[-1]
    assert first == {**first, "step": "lesson_unit:teach", "tier": "hard", "fallback": False}
    assert first["provider"] == "anthropic claude-test"

    def down(url: str, json: dict, headers: dict, timeout: float) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=httpx.Request("POST", url))

    monkeypatch.setattr(openai_compat.httpx, "post", down)
    FallbackClient.reset()
    second = llm_module.get_llm(tier="hard")
    with ai_step("lesson_plan"):
        assert second.generate_text("sys", "user").startswith("[stub AI]")
    entry = second.call_log[-1]
    assert (entry["step"], entry["provider"], entry["fallback"]) == ("lesson_plan", "stub", True)


def test_an_answer_cut_at_the_cap_fails_at_once_and_thinking_is_off(
    hard: list[dict], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A plan cut at HARD_LLM_MAX_TOKENS is an error at once (the trace paid twice for the same
    cut JSON); thinking is sent as HARD_LLM_THINKING and dropped for a model that refuses it."""
    monkeypatch.setattr(get_settings(), "HARD_LLM_THINKING", "between_tools")
    HardTierClient._no_thinking_field.clear()
    bodies: list[dict] = []

    def post(url: str, json: dict, headers: dict, timeout: float) -> httpx.Response:
        bodies.append(json)
        if "thinking" in json:
            return httpx.Response(
                400,
                json={"error": {"message": "thinking: this mode is not supported"}},
                request=httpx.Request("POST", url),
            )
        cut = {"message": {"content": '{"units": ['}, "finish_reason": "length"}
        return httpx.Response(
            200,
            json={"choices": [cut], "usage": {"prompt_tokens": 9, "completion_tokens": 9}},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(openai_compat.httpx, "post", post)
    client = HardTierClient("https://api.anthropic.com/v1", "sk-test", "claude-test")
    with pytest.raises(llm_module.LLMError) as error:
        client.generate_json("Plan it.", "data", OcrResult)
    assert "HARD_LLM_MAX_TOKENS" in str(error.value)
    assert [("thinking" in b) for b in bodies] == [True, False]  # one try, no JSON retry
    assert "thinking" not in HardTierClient("u", "k", "claude-test")._extra
    HardTierClient._no_thinking_field.clear()
