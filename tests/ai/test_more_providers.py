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
    openai_compat._working_model.cache_clear()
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
    assert client.model == "meta-llama/llama-3.3-70b-instruct:free"  # paid gpt-4o left out
    assert client.generate_text("sys", "hello") == "hi"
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
    assert _provider("openrouter")().model == "google/gemma-3-4b-it:free"


def test_github_models_reads_the_catalog_and_picks_the_strongest(monkeypatch) -> None:
    """GitHub's catalog is a plain JSON array at its own URL (not {"data": [...]})."""
    openai_compat._working_model.cache_clear()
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
    assert client.model == "openai/gpt-4.1"
    assert seen[0] == "https://models.github.ai/catalog/models"
    assert seen[-1][0] == "https://models.github.ai/inference/chat/completions"


def test_sambanova_picks_a_listed_model(calls: list, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "SAMBANOVA_API_KEY", "sn-test")
    client = _provider("sambanova")()
    assert client.model == "openai/gpt-4o"  # strongest name in the list (no ":free" filter here)
    assert calls[0] == ("GET", "https://api.sambanova.ai/v1/models")
