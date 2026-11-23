"""Providers that speak the OpenAI chat-completions API: Groq, Mistral, and any other
OpenAI-compatible endpoint (OpenRouter, OmniRoute, Ollama...). One class, configured per provider.

Plain HTTP through httpx, so no extra SDK is needed. Text and JSON only: no embeddings (vectors
from different providers cannot be mixed in one index) and no images (Gemini keeps those).
"""

import httpx

from src.ai.llm import LLMClient, LLMError
from src.core.config import get_settings

GROQ_URL = "https://api.groq.com/openai/v1"
MISTRAL_URL = "https://api.mistral.ai/v1"


class OpenAICompatClient(LLMClient):
    """Subclasses set `name` and `_config()`; everything else is shared."""

    name = "openai"

    def __init__(self) -> None:
        super().__init__()
        base_url, api_key, model = self._config()
        if not api_key and self.name != "openai":  # a local Ollama needs no key
            raise LLMError("LLM_UNAVAILABLE", f"{self.name.upper()}_API_KEY is not set in .env")
        if not base_url or not model:
            prefix = self.name.upper()
            raise LLMError(
                "LLM_UNAVAILABLE", f"{prefix}_BASE_URL or {prefix}_MODEL missing in .env"
            )
        self.model = model
        self._url = base_url.rstrip("/") + "/chat/completions"
        self._headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self._timeout = get_settings().LLM_TIMEOUT_S

    def _config(self) -> tuple[str, str, str]:
        """(base_url, api_key, model) for the generic OPENAI_* settings."""
        s = get_settings()
        return s.OPENAI_BASE_URL, s.OPENAI_API_KEY, s.OPENAI_MODEL

    def _raw_text(self, system: str, user: str, json_mode: bool) -> str:
        body: dict = {
            "model": self.model,
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        try:
            reply = httpx.post(self._url, json=body, headers=self._headers, timeout=self._timeout)
        except httpx.HTTPError as exc:  # network errors and timeouts
            raise LLMError(
                "LLM_UNAVAILABLE", f"{self.name} unreachable: {type(exc).__name__}"
            ) from exc
        if reply.status_code != 200:
            raise LLMError("LLM_UNAVAILABLE", _http_error(self.name, reply))
        try:
            text = reply.json()["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise LLMError("LLM_BAD_OUTPUT", f"{self.name} returned an unexpected reply") from exc
        if not text:
            raise LLMError("LLM_BAD_OUTPUT", f"{self.name} returned an empty answer")
        return text


class GroqClient(OpenAICompatClient):
    name = "groq"

    def _config(self) -> tuple[str, str, str]:
        s = get_settings()
        return GROQ_URL, s.GROQ_API_KEY, s.GROQ_MODEL


class MistralClient(OpenAICompatClient):
    name = "mistral"

    def _config(self) -> tuple[str, str, str]:
        s = get_settings()
        return MISTRAL_URL, s.MISTRAL_API_KEY, s.MISTRAL_MODEL


def _http_error(name: str, reply: httpx.Response) -> str:
    """Status plus the provider's own short message (never the key or the prompt)."""
    try:
        detail = reply.json().get("error", {})
        detail = detail.get("message", "") if isinstance(detail, dict) else str(detail)
    except ValueError:
        detail = ""
    detail = " ".join(str(detail).split())[:200]
    hint = " (quota or rate limit reached)" if reply.status_code == 429 else ""
    return f"{name} error {reply.status_code}{hint}: {detail}".rstrip(": ")
