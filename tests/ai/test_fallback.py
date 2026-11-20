"""Provider fallback (ADR 0007): order, resting after failures, images, embeddings, HTTP errors.

No network: providers are fakes, and httpx.post is replaced for the OpenAI-compatible client.
"""

import httpx
import pytest

from src.ai import fallback, llm, openai_compat
from src.ai.llm import LLMClient, LLMError
from src.core.config import Settings
from src.models.schemas import QuickAdd

CALLS: list[str] = []


class Fake(LLMClient):
    """A provider that answers, or fails with a given error code."""

    name = "fake"
    error: str | None = None
    reply = "ok"

    def _raw_text(self, system, user, json_mode):
        CALLS.append(self.name)
        if self.error:
            raise LLMError(self.error, f"{self.name} error 429 (quota or rate limit reached)")
        return self.reply


class Groq(Fake):
    name = "groq"


class Mistral(Fake):
    name = "mistral"


class Gemini(Fake):
    name = "gemini"

    def _raw_image(self, system, image, mime_type):
        CALLS.append("gemini-image")
        return '{"text": "read"}'

    def _raw_embed(self, texts):
        if self.error:
            raise LLMError(self.error, "gemini embedding failed")
        return [[1.0, 0.0] for _ in texts]


class NoKey(Fake):
    name = "nokey"

    def __init__(self):
        raise LLMError("LLM_UNAVAILABLE", "NOKEY_API_KEY is not set in .env")


FAKES = {c.name: c for c in (Groq, Mistral, Gemini, NoKey)}


@pytest.fixture(autouse=True)
def fakes(monkeypatch):
    """Fake providers, healthy by default, and nobody resting."""
    monkeypatch.setattr(fallback, "_provider", lambda name: FAKES[name])
    for cls in FAKES.values():
        monkeypatch.setattr(cls, "error", None)
    CALLS.clear()
    fallback.FallbackClient.reset()
    yield
    fallback.FallbackClient.reset()


def test_first_provider_answers_and_the_rest_are_not_called():
    client = fallback.FallbackClient(["groq", "mistral"])
    assert client.generate_text("sys", "hi") == "ok"
    assert CALLS == ["groq"]
    assert client.answered_by == "groq"
    assert client.calls == 1


def test_quota_error_moves_to_the_next_provider(monkeypatch):
    monkeypatch.setattr(Groq, "error", "LLM_UNAVAILABLE")
    client = fallback.FallbackClient(["groq", "mistral", "gemini"])
    assert client.generate_text("sys", "hi") == "ok"
    assert CALLS == ["groq", "mistral"]
    assert client.answered_by == "mistral"
    assert client.calls == 2  # the failed try counts as an LLM call too


def test_failed_provider_rests_so_the_next_request_starts_elsewhere(monkeypatch):
    monkeypatch.setattr(Groq, "error", "LLM_UNAVAILABLE")
    fallback.FallbackClient(["groq", "mistral"]).generate_text("sys", "hi")
    CALLS.clear()
    monkeypatch.setattr(Groq, "error", None)  # groq is fine again, but still resting
    assert fallback.FallbackClient(["groq", "mistral"]).generate_text("sys", "hi") == "ok"
    assert CALLS == ["mistral"]


def test_resting_provider_is_still_tried_when_nothing_else_works(monkeypatch):
    monkeypatch.setattr(Groq, "error", "LLM_UNAVAILABLE")
    fallback.FallbackClient(["groq", "mistral"]).generate_text("sys", "hi")
    CALLS.clear()
    monkeypatch.setattr(Groq, "error", None)
    monkeypatch.setattr(Mistral, "error", "LLM_UNAVAILABLE")
    assert fallback.FallbackClient(["groq", "mistral"]).generate_text("sys", "hi") == "ok"
    assert CALLS == ["mistral", "groq"]


def test_all_providers_failing_raises_one_error_naming_each(monkeypatch):
    monkeypatch.setattr(Groq, "error", "LLM_UNAVAILABLE")
    monkeypatch.setattr(Mistral, "error", "LLM_UNAVAILABLE")
    with pytest.raises(LLMError) as exc:
        fallback.FallbackClient(["groq", "mistral"]).generate_text("sys", "hi")
    assert exc.value.code == "LLM_UNAVAILABLE"
    assert "groq" in str(exc.value) and "mistral" in str(exc.value)


def test_provider_without_key_is_skipped():
    client = fallback.FallbackClient(["nokey", "mistral"])
    assert [c.name for c in client.clients] == ["mistral"]
    assert client.generate_text("sys", "hi") == "ok"


def test_no_key_anywhere_answers_offline_with_the_stub(monkeypatch):
    from src.ai.stub import StubClient

    monkeypatch.setitem(FAKES, "stub", StubClient)
    client = fallback.FallbackClient(["nokey"])
    assert [c.name for c in client.clients] == ["stub"]
    assert client.generate_text("sys", "hi").startswith("[stub AI]")


def test_json_is_validated_whichever_provider_answers(monkeypatch):
    monkeypatch.setattr(Groq, "error", "LLM_UNAVAILABLE")
    monkeypatch.setattr(Mistral, "reply", '{"text": "5"}')
    reply = fallback.FallbackClient(["groq", "mistral"]).generate_json("sys", "2+3", QuickAdd)
    assert reply.text == "5"


def test_images_go_only_to_providers_that_can_read_them():
    client = fallback.FallbackClient(["groq", "mistral", "gemini"])
    assert client.read_image("sys", b"png", "image/png", QuickAdd).text == "read"
    assert CALLS == ["gemini-image"]


def test_images_without_any_reader_fail_cleanly():
    with pytest.raises(LLMError, match="cannot read images"):
        fallback.FallbackClient(["groq", "mistral"]).read_image("s", b"x", "image/png", QuickAdd)


def test_embeddings_never_fall_back_to_another_provider(monkeypatch):
    client = fallback.FallbackClient(["groq", "gemini"])
    assert client.embed(["a"]) == [[1.0, 0.0]]  # groq has no embeddings: gemini is used
    monkeypatch.setattr(Gemini, "error", "LLM_UNAVAILABLE")
    with pytest.raises(LLMError):  # caller falls back to keyword search
        client.embed(["a"])
    assert fallback.FallbackClient(["groq", "mistral"]).embed(["a"]) is None


def test_get_llm_reads_a_comma_separated_list(monkeypatch):
    monkeypatch.setattr(llm, "get_settings", lambda: Settings(LLM_PROVIDER=" Groq, mistral "))
    assert llm.provider_names() == ["groq", "mistral"]
    assert isinstance(llm.get_llm(), fallback.FallbackClient)
    monkeypatch.setattr(llm, "get_settings", lambda: Settings(LLM_PROVIDER="stub"))
    assert llm.get_llm().name == "stub"


# --- OpenAI-compatible HTTP client ----------------------------------------------------------


@pytest.fixture
def groq_settings(monkeypatch):
    settings = Settings(GROQ_API_KEY="test-key", GROQ_MODEL="test-model", LLM_TIMEOUT_S=5)
    monkeypatch.setattr(openai_compat, "get_settings", lambda: settings)


def _reply(status: int, body: dict) -> httpx.Response:
    return httpx.Response(status, json=body, request=httpx.Request("POST", "https://x"))


def test_openai_compat_sends_json_mode_and_reads_the_answer(monkeypatch, groq_settings):
    sent = {}

    def post(url, json, headers, timeout):
        sent.update(url=url, body=json, auth=headers["Authorization"], timeout=timeout)
        return _reply(200, {"choices": [{"message": {"content": '{"text": "hi"}'}}]})

    monkeypatch.setattr(openai_compat.httpx, "post", post)
    reply = openai_compat.GroqClient().generate_json("sys", "hello", QuickAdd)
    assert reply.text == "hi"
    assert sent["url"] == "https://api.groq.com/openai/v1/chat/completions"
    assert sent["body"]["model"] == "test-model"
    assert sent["body"]["response_format"] == {"type": "json_object"}
    assert sent["auth"] == "Bearer test-key"
    assert sent["timeout"] == 5


def test_openai_compat_quota_error_is_unavailable_without_leaking_the_key(
    monkeypatch, groq_settings
):
    monkeypatch.setattr(
        openai_compat.httpx,
        "post",
        lambda *a, **k: _reply(429, {"error": {"message": "Rate limit reached"}}),
    )
    with pytest.raises(LLMError) as exc:
        openai_compat.GroqClient().generate_text("sys", "hi")
    assert exc.value.code == "LLM_UNAVAILABLE"
    assert "429" in str(exc.value) and "quota" in str(exc.value)
    assert "test-key" not in str(exc.value)


def test_openai_compat_timeout_is_unavailable(monkeypatch, groq_settings):
    def post(*args, **kwargs):
        raise httpx.ReadTimeout("slow")

    monkeypatch.setattr(openai_compat.httpx, "post", post)
    with pytest.raises(LLMError, match="unreachable: ReadTimeout"):
        openai_compat.GroqClient().generate_text("sys", "hi")


def test_openai_compat_needs_a_key(monkeypatch):
    monkeypatch.setattr(openai_compat, "get_settings", lambda: Settings(GROQ_API_KEY=""))
    with pytest.raises(LLMError, match="GROQ_API_KEY"):
        openai_compat.GroqClient()
