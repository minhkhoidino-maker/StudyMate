"""OpenRouter and Cloudflare as team providers (ADR 0007 update). No network: httpx is faked."""

import pytest

from src.ai import openai_compat
from src.ai.fallback import FallbackClient
from src.ai.llm import LLMError, _provider
from src.core.config import get_settings


class _Res:
    def __init__(self, status: int, body: dict) -> None:
        self.status_code = status
        self._body = body

    def json(self) -> dict:
        return self._body


@pytest.fixture
def calls(monkeypatch: pytest.MonkeyPatch) -> list:
    """Fake OpenRouter / Cloudflare: lists models and answers "hi"; records every request."""
    seen: list = []
    openai_compat.reset_picks()
    FallbackClient.reset()
    models = [
        "openai/gpt-4o",
        "meta-llama/llama-3.3-70b-instruct:free",
        "google/gemma-3-4b-it:free",
    ]

    def get(url: str, headers: dict, timeout: float) -> _Res:
        seen.append(("GET", url))
        return _Res(200, {"data": [{"id": m} for m in models]})

    def post(url: str, json: dict, headers: dict, timeout: float) -> _Res:
        seen.append(("POST", url, json))
        return _Res(200, {"choices": [{"message": {"content": "hi"}}]})

    monkeypatch.setattr(openai_compat.httpx, "get", get)
    monkeypatch.setattr(openai_compat.httpx, "post", post)
    return seen


def test_openrouter_picks_the_strongest_free_model(calls: list, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "OPENROUTER_API_KEY", "sk-or-test")
    client = _provider("openrouter")()
    assert client.model == "" and not calls  # chosen on first use, not when built
    assert client.generate_text("sys", "hello") == "hi"
    assert client.model == "meta-llama/llama-3.3-70b-instruct:free"  # paid gpt-4o left out
    assert calls[-1][1] == "https://openrouter.ai/api/v1/chat/completions"


def test_openrouter_uses_the_model_from_env(calls: list, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "OPENROUTER_API_KEY", "sk-or-test")
    monkeypatch.setattr(get_settings(), "OPENROUTER_MODEL", "qwen/qwen3-235b-a22b:free")
    assert _provider("openrouter")().model == "qwen/qwen3-235b-a22b:free"
    assert not [c for c in calls if c[0] == "GET"]  # no model list needed


def test_cloudflare_calls_the_account_url_without_json_mode(calls: list, monkeypatch) -> None:
    s = get_settings()
    monkeypatch.setattr(s, "CLOUDFLARE_API_TOKEN", "cf-test")
    monkeypatch.setattr(s, "CLOUDFLARE_ACCOUNT_ID", "abc123")
    client = _provider("cloudflare")()
    client._raw_text("sys", "give json", json_mode=True)
    method, url, body = calls[-1]
    assert url == "https://api.cloudflare.com/client/v4/accounts/abc123/ai/v1/chat/completions"
    assert body["model"] == "@cf/meta/llama-3.3-70b-instruct-fp8-fast"
    assert "response_format" not in body


def test_cloudflare_without_account_id_is_left_out(calls: list, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "CLOUDFLARE_API_TOKEN", "cf-test")
    with pytest.raises(LLMError):
        _provider("cloudflare")()
    chain = FallbackClient(["cloudflare", "stub"])
    assert [c.name for c in chain.clients] == ["stub"]


def test_a_busy_free_model_is_skipped(calls: list, monkeypatch) -> None:
    """Popular free models often answer 429; the next free one that answers is used."""
    monkeypatch.setattr(get_settings(), "OPENROUTER_API_KEY", "sk-or-test")

    def post(url: str, json: dict, headers: dict, timeout: float) -> _Res:
        calls.append(("POST", url, json))
        if json["model"].startswith("meta-llama"):
            return _Res(429, {"error": {"message": "Provider returned error"}})
        return _Res(200, {"choices": [{"message": {"content": "OK"}}]})

    monkeypatch.setattr(openai_compat.httpx, "post", post)
    client = _provider("openrouter")()
    client.generate_text("sys", "hello")
    assert client.model == "google/gemma-3-4b-it:free"
    assert client.calls == 3  # the answer + two test calls (the busy model, then gemma)


def test_github_models_reads_the_catalog_and_picks_the_strongest(monkeypatch) -> None:
    """GitHub's catalog is a plain JSON array at its own URL (not {"data": [...]})."""
    openai_compat.reset_picks()
    seen: list = []

    def get(url: str, headers: dict, timeout: float) -> _Res:
        seen.append(url)
        return _Res(200, [{"id": "openai/gpt-4.1-mini"}, {"id": "openai/gpt-4.1"}])  # type: ignore[arg-type]

    def post(url: str, json: dict, headers: dict, timeout: float) -> _Res:
        seen.append((url, json["model"]))
        return _Res(200, {"choices": [{"message": {"content": "OK"}}]})

    monkeypatch.setattr(openai_compat.httpx, "get", get)
    monkeypatch.setattr(openai_compat.httpx, "post", post)
    monkeypatch.setattr(get_settings(), "GITHUB_MODELS_TOKEN", "github_pat_test")
    client = _provider("github")()
    client.generate_text("sys", "hello")
    assert client.model == "openai/gpt-4.1"
    assert seen[0] == "https://models.github.ai/catalog/models"
    assert seen[-1][0] == "https://models.github.ai/inference/chat/completions"


def test_fix_json_escapes_preserves_latex_and_valid_escapes() -> None:
    from src.ai.llm import _fix_json_escapes
    from src.models.schemas import QuizGameBatch

    raw_bad = (
        r'{"questions": [{"type": "multiple_choice", '
        r'"text": "Line 1\nCompute $\text{weight} \times \frac{1}{2} + \det(A) \beta$:", '
        r'"options": ["A", "B", "C", "D"], "correct_answer": "A", '
        r'"explanation": "\\text{already escaped}\t and real tab"}]}'
    )
    fixed = _fix_json_escapes(raw_bad)
    parsed = QuizGameBatch.model_validate_json(fixed)
    q = parsed.questions[0]
    assert q.text == "Line 1\nCompute $\\text{weight} \\times \\frac{1}{2} + \\det(A) \\beta$:"
    assert q.explanation == "\\text{already escaped}\t and real tab"


def test_github_uses_known_models_when_the_catalog_is_unreadable(monkeypatch) -> None:
    """On 2026-11-23 the catalog URL answered a plain "OK" instead of JSON."""
    openai_compat.reset_picks()

    class _Text(_Res):
        def json(self) -> dict:
            raise ValueError("not JSON")

    monkeypatch.setattr(openai_compat.httpx, "get", lambda *a, **k: _Text(200, {}))
    monkeypatch.setattr(
        openai_compat.httpx,
        "post",
        lambda *a, **k: _Res(200, {"choices": [{"message": {"content": "OK"}}]}),
    )
    monkeypatch.setattr(get_settings(), "GITHUB_MODELS_TOKEN", "github_pat_test")
    client = _provider("github")()
    client.generate_text("sys", "hello")
    assert client.model == "openai/gpt-5-mini"


def test_a_failed_pick_rests_instead_of_retrying_every_message(monkeypatch) -> None:
    openai_compat.reset_picks()
    posts: list = []
    monkeypatch.setattr(
        openai_compat.httpx, "get", lambda *a, **k: _Res(200, {"data": [{"id": "x/model-a:free"}]})
    )

    def post(*a, **k) -> _Res:
        posts.append(1)
        return _Res(503, {"error": {"message": "down"}})

    monkeypatch.setattr(openai_compat.httpx, "post", post)
    monkeypatch.setattr(get_settings(), "OPENROUTER_API_KEY", "sk-or-test")
    for _ in range(3):  # three chat messages in a row
        with pytest.raises(LLMError):
            _provider("openrouter")().generate_text("sys", "hello")
    assert len(posts) == 1  # one test call, then the provider rests


def test_building_the_chain_calls_no_provider(calls: list, monkeypatch) -> None:
    """A FallbackClient is built for every chat message; OpenRouter is asked only when the
    providers before it fail, so building it must not list or test models (ADR 0007)."""
    monkeypatch.setattr(get_settings(), "OPENROUTER_API_KEY", "sk-or-test")
    chain = FallbackClient(["stub", "openrouter"])
    chain.generate_text("sys", "hello")
    assert [c.name for c in chain.clients] == ["stub", "openrouter"]
    assert calls == []  # the stub answered; OpenRouter was never contacted


def test_test_calls_are_counted_as_llm_calls(calls: list, monkeypatch) -> None:
    """R4: RequestLog.llm_calls includes the test call that chose the free model."""
    monkeypatch.setattr(get_settings(), "OPENROUTER_API_KEY", "sk-or-test")
    chain = FallbackClient(["openrouter"])
    assert chain.generate_text("sys", "hello") == "hi"
    assert chain.calls == 2  # one test call + the answer
    assert chain.generate_text("sys", "again") == "hi"
    assert chain.calls == 3  # the model is known now: no new test call


def test_openrouter_cannot_be_relayed_is_sent_again(calls: list, monkeypatch) -> None:
    """OpenRouter's random 400 'Request path cannot be relayed': the same request then works."""
    monkeypatch.setattr(get_settings(), "OPENROUTER_API_KEY", "sk-or-test")
    monkeypatch.setattr(get_settings(), "OPENROUTER_MODEL", "qwen/qwen3-235b-a22b:free")
    replies = [
        _Res(400, {"error": {"message": "Request path cannot be relayed"}}),
        _Res(200, {"choices": [{"message": {"content": "hi"}}]}),
    ]
    monkeypatch.setattr(openai_compat.httpx, "post", lambda *a, **k: replies.pop(0))
    client = _provider("openrouter")()
    assert client.generate_text("sys", "hello") == "hi"
    assert client.calls == 2  # the retry is counted (R4)


def test_other_400_errors_are_not_retried(calls: list, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "OPENROUTER_API_KEY", "sk-or-test")
    monkeypatch.setattr(get_settings(), "OPENROUTER_MODEL", "qwen/qwen3-235b-a22b:free")
    sent: list = []

    def post(*a, **k) -> _Res:
        sent.append(1)
        return _Res(400, {"error": {"message": "invalid model"}})

    monkeypatch.setattr(openai_compat.httpx, "post", post)
    with pytest.raises(LLMError):
        _provider("openrouter")().generate_text("sys", "hello")
    assert len(sent) == 1


def test_groq_short_429_tpm_auto_waits_and_retries(monkeypatch) -> None:
    """A short Groq TPM 429 ('Please try again in 1.2s') waits briefly and succeeds on 1 click."""
    monkeypatch.setattr(get_settings(), "GROQ_API_KEY", "gsk-test")
    monkeypatch.setattr(get_settings(), "GROQ_MODEL", "openai/gpt-oss-120b")
    slept: list[float] = []
    monkeypatch.setattr(openai_compat.time, "sleep", lambda s: slept.append(s))
    bodies: list[dict] = []
    replies = [
        _Res(429, {"error": {"message": "Rate limit reached on TPM. Please try again in 1.2s."}}),
        _Res(200, {"choices": [{"message": {"content": "ok"}}]}),
    ]

    def post(url, json, headers, timeout):
        bodies.append(json)
        return replies.pop(0)

    monkeypatch.setattr(openai_compat.httpx, "post", post)
    client = _provider("groq")()
    assert client.generate_text("sys", "hello") == "ok"
    assert len(slept) == 1 and 1.2 <= slept[0] <= 2.0
    assert bodies[0].get("reasoning_effort") == "low"
    assert client.calls == 2


def test_groq_json_validate_failed_retries_without_response_format(monkeypatch) -> None:
    """When Groq returns 400 json_validate_failed, retry without response_format + reminder."""
    monkeypatch.setattr(get_settings(), "GROQ_API_KEY", "gsk-test")
    monkeypatch.setattr(get_settings(), "GROQ_MODEL", "openai/gpt-oss-120b")
    bodies: list[dict] = []
    replies = [
        _Res(400, {"error": {"message": "Failed to generate JSON (json_validate_failed)"}}),
        _Res(200, {"choices": [{"message": {"content": '{"ok": true}'}}]}),
    ]

    def post(url, json, headers, timeout):
        bodies.append(json)
        return replies.pop(0)

    monkeypatch.setattr(openai_compat.httpx, "post", post)
    client = _provider("groq")()
    assert client._raw_text("sys", "user", json_mode=True) == '{"ok": true}'
    assert "response_format" in bodies[0] and "response_format" not in bodies[1]
    assert openai_compat.JSON_REMINDER in bodies[1]["messages"][-1]["content"]
