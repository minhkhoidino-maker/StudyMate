"""Providers that speak the OpenAI chat-completions API: Groq, Mistral, and any other
OpenAI-compatible endpoint (OpenRouter, OmniRoute, Ollama...). One class, configured per provider.

Plain HTTP through httpx, so no extra SDK is needed. Text and JSON only: no embeddings (vectors
from different providers cannot be mixed in one index). Images only through the hard tier
(HardTierClient, LIB-15); the free OpenAI-compatible models stay text-only.
"""

import json
import time
from collections.abc import Iterator

import httpx

from src.ai.llm import LLMClient, LLMError
from src.core.config import get_settings

GROQ_URL = "https://api.groq.com/openai/v1"
MISTRAL_URL = "https://api.mistral.ai/v1"
ANTHROPIC_URL = "https://api.anthropic.com/v1"
JSON_REMINDER = "Reply with only the JSON object described above: no other text, no code fence."


class OpenAICompatClient(LLMClient):
    """Subclasses set `name` and `_config()`; everything else is shared."""

    name = "openai"
    json_mode = True  # sends response_format for JSON; off where the service rejects it
    send_temperature = True  # off where the model rejects `temperature` (newer Claude models)
    picks_model = False  # True: an empty model is chosen by _pick_model on the first call

    def __init__(self) -> None:
        super().__init__()
        base_url, api_key, model = self._config()
        if not api_key and self.name != "openai":  # a local Ollama needs no key
            raise LLMError("LLM_UNAVAILABLE", f"{self.name.upper()}_API_KEY is not set in .env")
        if not base_url or not (model or self.picks_model):
            prefix = self.name.upper()
            raise LLMError(
                "LLM_UNAVAILABLE", f"{prefix}_BASE_URL or {prefix}_MODEL missing in .env"
            )
        self.model = model
        self.pick_calls = 0  # test calls made to choose the model, read by FallbackClient
        self._url = base_url.rstrip("/") + "/chat/completions"
        self._headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self._timeout = get_settings().LLM_TIMEOUT_S

    def _config(self) -> tuple[str, str, str]:
        """(base_url, api_key, model) for the generic OPENAI_* settings."""
        s = get_settings()
        return s.OPENAI_BASE_URL, s.OPENAI_API_KEY, s.OPENAI_MODEL

    def _pick_model(self, tried: list[int]) -> str:
        """The model to use when none is configured (picks_model providers, ADR 0007)."""
        raise LLMError("LLM_UNAVAILABLE", f"{self.name.upper()}_MODEL missing in .env")

    def _ensure_model(self) -> None:
        """Choose the model on first use, not when the client is built: a FallbackClient builds
        every provider for each chat message, and most messages never reach this one (ADR 0007).
        The test calls count as LLM calls (R4: RequestLog.llm_calls)."""
        if self.model:
            return
        tried = [0]
        try:
            self.model = self._pick_model(tried)
        finally:
            self.calls += tried[0]
            self.pick_calls += tried[0]

    def _raw_text(self, system: str, user: str, json_mode: bool) -> str:
        self._ensure_model()
        body: dict = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        if self.send_temperature:
            body["temperature"] = 0.2
        if json_mode and self.json_mode:
            body["response_format"] = {"type": "json_object"}
        for attempt in range(RELAY_RETRIES + 1):
            try:
                reply = httpx.post(
                    self._url, json=body, headers=self._headers, timeout=self._timeout
                )
            except httpx.HTTPError as exc:  # network errors and timeouts
                raise LLMError(
                    "LLM_UNAVAILABLE", f"{self.name} unreachable: {type(exc).__name__}"
                ) from exc
            if not _relay_failed(reply) or attempt == RELAY_RETRIES:
                break
            self.calls += 1  # each retry is one more call (R4: RequestLog.llm_calls)
        if reply.status_code != 200:
            raise LLMError("LLM_UNAVAILABLE", _http_error(self.name, reply))
        try:
            data = reply.json()
            text = data["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise LLMError("LLM_BAD_OUTPUT", f"{self.name} returned an unexpected reply") from exc
        usage = data.get("usage") or {}
        self.add_usage(usage.get("prompt_tokens"), usage.get("completion_tokens"))  # SET-05
        if not text:
            raise LLMError("LLM_BAD_OUTPUT", f"{self.name} returned an empty answer")
        return text

    def _raw_stream(self, system: str, user: str) -> Iterator[str]:
        """The answer as Server-Sent Events (`"stream": true`), tokens from the last event
        (ADR 0014). A service that refuses to stream (400) answers the normal way instead."""
        self._ensure_model()
        body: dict = {
            "model": self.model,
            "stream": True,
            "stream_options": {"include_usage": True},
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        if self.send_temperature:
            body["temperature"] = 0.2
        whole = False
        try:
            with httpx.stream(
                "POST", self._url, json=body, headers=self._headers, timeout=self._timeout
            ) as reply:
                if reply.status_code == 400:
                    whole = True
                elif reply.status_code != 200:
                    reply.read()
                    raise LLMError("LLM_UNAVAILABLE", _http_error(self.name, reply))
                else:
                    yield from self._events(reply)
        except httpx.HTTPError as exc:
            raise LLMError(
                "LLM_UNAVAILABLE", f"{self.name} unreachable: {type(exc).__name__}"
            ) from exc
        if whole:
            yield self._raw_text(system, user, json_mode=False)

    def _events(self, reply: httpx.Response) -> Iterator[str]:
        """Text pieces of an OpenAI-style event stream; counts the tokens it reports."""
        for line in reply.iter_lines():
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            try:
                event = json.loads(data)
            except ValueError:
                continue
            usage = event.get("usage") or {}
            if usage:  # SET-05: the last event carries the totals
                self.add_usage(usage.get("prompt_tokens"), usage.get("completion_tokens"))
            for choice in event.get("choices") or []:
                piece = (choice.get("delta") or {}).get("content")
                if piece:
                    yield piece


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


OPENROUTER_URL = "https://openrouter.ai/api/v1"
FREE_TRIES = 5  # models tried in rank order before a provider is left out
GITHUB_MODELS_URL = "https://models.github.ai/inference"
GITHUB_CATALOG_URL = "https://models.github.ai/catalog/models"
# Used when the catalog cannot be read (on 2026-11-23 it answered a plain "OK"); each id answered
# a real call that day. The picker still tests them, so a retired id is simply skipped
GITHUB_FALLBACK_MODELS = [
    "openai/gpt-5-mini",
    "openai/gpt-4.1",
    "openai/gpt-4o",
    "deepseek/DeepSeek-V3-0324",
    "openai/gpt-4.1-mini",
    "meta/Llama-3.3-70B-Instruct",
]
CLOUDFLARE_URL = "https://api.cloudflare.com/client/v4/accounts/{account}/ai/v1"


_PICKED: dict[tuple[str, str, bool], str] = {}  # (provider, key, free_only) -> model that answered
_PICK_FAILED: dict[tuple[str, str], float] = {}  # (provider, key) -> monotonic time to retry


def reset_picks() -> None:
    """Forget the chosen and the resting team models (tests)."""
    _PICKED.clear()
    _PICK_FAILED.clear()


def _model_for(provider: str, api_key: str, tried: list[int], free_only: bool = False) -> str:
    """`_working_model`, remembered per key; a failed pick rests for LLM_COOLDOWN_S seconds, so
    a provider that is down costs no extra calls on every chat message meanwhile (ADR 0007).
    `tried[0]` grows by the test calls made now (none when the model is already known)."""
    known = _PICKED.get((provider, api_key, free_only))
    if known:
        return known
    until = _PICK_FAILED.get((provider, api_key), 0.0)
    if time.monotonic() < until:
        raise LLMError(
            "LLM_UNAVAILABLE", f"{provider}: no working model (resting after a failed pick)"
        )
    try:
        model = _working_model(provider, api_key, free_only, tried)
    except LLMError:
        _PICK_FAILED[(provider, api_key)] = time.monotonic() + get_settings().LLM_COOLDOWN_S
        raise
    _PICKED[(provider, api_key, free_only)] = model
    return model


def _working_model(provider: str, api_key: str, free_only: bool, tried: list[int]) -> str:
    """The strongest model of a team provider that answers right now: the provider's model list
    ranked by name (ai/model_rank), then tried in that order with one tiny call, because popular
    free models are often busy (429) (ADR 0007). `free_only` keeps OpenRouter's ":free" models.
    Each test call adds 1 to `tried[0]`. Raises LLMError when the list cannot be read or none of
    the first FREE_TRIES answers."""
    from src.ai.model_rank import rank_models

    try:
        names = list_models(provider, api_key)
    except LLMError:
        if provider != "github":
            raise
        names = GITHUB_FALLBACK_MODELS
    if free_only:
        names = [m for m in names if m.endswith(":free")]
    ranked = rank_models(names)
    if not ranked:
        raise LLMError("LLM_UNAVAILABLE", f"{provider} lists no chat model for this key")
    errors = []
    for option in ranked[:FREE_TRIES]:
        tried[0] += 1
        try:
            UserKeyClient(provider, api_key, option.id).generate_text(
                "Reply with the single word OK.", "ping"
            )
            return option.id
        except LLMError as error:
            errors.append(f"{option.id}: {error}")
    raise LLMError("LLM_UNAVAILABLE", f"No {provider} model answered. " + " | ".join(errors))


class AnthropicClient(OpenAICompatClient):
    """Claude (default Haiku) as an everyday provider in LLM_PROVIDER, for every feature, not
    only the hard teaching steps (ADR 0016 update 2026-11-29). Reuses HARD_LLM_API_KEY when
    ANTHROPIC_API_KEY is empty. Claude rejects `temperature` and ignores response_format."""

    name = "anthropic"
    send_temperature = False
    json_mode = False

    def _config(self) -> tuple[str, str, str]:
        s = get_settings()
        return ANTHROPIC_URL, s.ANTHROPIC_API_KEY or s.HARD_LLM_API_KEY, s.ANTHROPIC_MODEL

    def _raw_text(self, system: str, user: str, json_mode: bool) -> str:
        # Without response_format, Haiku followed a card's last line ("Plain sentences, no
        # Markdown") over the JSON instruction at the top and answered in prose, so every
        # explain_why call failed validation (2026-11-29). The reminder goes last.
        if json_mode:
            user = f"{user}\n\n{JSON_REMINDER}"
        return super()._raw_text(system, user, json_mode)


class OpenRouterClient(OpenAICompatClient):
    """OpenRouter as a team provider; OPENROUTER_MODEL empty = the best free model, chosen the
    first time OpenRouter is actually asked (ADR 0007)."""

    name = "openrouter"
    picks_model = True

    def _config(self) -> tuple[str, str, str]:
        s = get_settings()
        return OPENROUTER_URL, s.OPENROUTER_API_KEY, s.OPENROUTER_MODEL

    def _pick_model(self, tried: list[int]) -> str:
        return _model_for("openrouter", get_settings().OPENROUTER_API_KEY, tried, free_only=True)


class CloudflareClient(OpenAICompatClient):
    """Cloudflare Workers AI through its OpenAI-compatible endpoint (needs the account id)."""

    name = "cloudflare"
    json_mode = (
        False  # not every Workers AI model accepts response_format; the prompt asks for JSON
    )

    def _config(self) -> tuple[str, str, str]:
        s = get_settings()
        if not s.CLOUDFLARE_ACCOUNT_ID:
            return "", s.CLOUDFLARE_API_TOKEN, s.CLOUDFLARE_MODEL
        url = CLOUDFLARE_URL.format(account=s.CLOUDFLARE_ACCOUNT_ID)
        return url, s.CLOUDFLARE_API_TOKEN, s.CLOUDFLARE_MODEL


class GitHubModelsClient(OpenAICompatClient):
    """GitHub Models (free with a GitHub account): a fine-grained token with "Models: read".
    GITHUB_MODELS_MODEL empty = the strongest catalog model that answers, chosen the first time
    GitHub is actually asked (ADR 0007)."""

    name = "github"
    picks_model = True

    def _config(self) -> tuple[str, str, str]:
        s = get_settings()
        return GITHUB_MODELS_URL, s.GITHUB_MODELS_TOKEN, s.GITHUB_MODELS_MODEL

    def _pick_model(self, tried: list[int]) -> str:
        return _model_for("github", get_settings().GITHUB_MODELS_TOKEN, tried)


# OpenRouter's free models answer 400 "Request path cannot be relayed" for about half of the
# requests, at random (seen 2026-11-25): the same request then works, so it is sent again
RELAY_RETRIES = 2


def _relay_failed(reply: httpx.Response) -> bool:
    """True for OpenRouter's random 400 'cannot be relayed' reply (ADR 0007)."""
    return reply.status_code == 400 and "cannot be relayed" in _http_error("", reply)


def _http_error(name: str, reply: httpx.Response) -> str:
    """Status plus the provider's own short message (never the key or the prompt)."""
    try:
        body = reply.json()
    except ValueError:
        body = {}
    if isinstance(body, list):  # Gemini's OpenAI-compatible endpoint wraps the error in a list
        body = body[0] if body and isinstance(body[0], dict) else {}
    detail = body.get("error", {}) if isinstance(body, dict) else ""
    detail = detail.get("message", "") if isinstance(detail, dict) else str(detail)
    detail = " ".join(str(detail).split())[:200]
    hint = " (quota or rate limit reached)" if reply.status_code == 429 else ""
    return f"{name} error {reply.status_code}{hint}: {detail}".rstrip(": ")


# IDEA-005: a student's own key. Every listed service has an OpenAI-compatible endpoint
USER_KEY_URLS = {
    "openai": "https://api.openai.com/v1",
    "openrouter": "https://openrouter.ai/api/v1",
    "anthropic": ANTHROPIC_URL,
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
    "groq": GROQ_URL,
    "mistral": MISTRAL_URL,
    "deepseek": "https://api.deepseek.com/v1",
    # team providers only (not offered in Settings): used to test their models
    "github": "https://models.github.ai/inference",
}
MODELS_TIMEOUT_S = 15.0


class UserKeyClient(OpenAICompatClient):
    """The student's own key (IDEA-005). `name` carries the user id, so a failing key rests only
    for that student in FallbackClient, never for the others."""

    def __init__(self, provider: str, api_key: str, model: str, user_id: int = 0) -> None:
        self.name = f"user{user_id}-{provider}"
        self._settings = (USER_KEY_URLS[provider], api_key, model)
        if provider == "anthropic":  # Claude rejects `temperature` and ignores response_format
            self.send_temperature = False
            self.json_mode = False
        super().__init__()

    def _config(self) -> tuple[str, str, str]:
        return self._settings


class HardTierClient(OpenAICompatClient):
    """Hard tier client (e.g. Claude Sonnet) configured from HARD_LLM_* settings.

    Its own timeout (HARD_LLM_TIMEOUT_S: a lesson plan takes Claude 25-90 s, and the shared
    20 s timeout cut every plan off, 2026-11-28 trace), an answer cap (HARD_LLM_MAX_TOKENS), an
    effort level (HARD_LLM_EFFORT, sent as `reasoning_effort`) and a thinking mode
    (HARD_LLM_THINKING: a thinking plan used the whole 6000-token cap and was cut mid-JSON).
    An answer cut at the cap is an error at once, not a second identical call. It also reads
    pictures (LIB-13, LIB-15) as an OpenAI-compatible `image_url` part with a base64 data URI."""

    name = "hard-tier"
    send_temperature = False  # newer Claude models answer 400 "`temperature` is deprecated"
    json_mode = False  # the prompt asks for JSON and generate_json validates it
    _no_thinking_field: set[str] = set()  # models that refused `thinking` (shared by requests)

    def __init__(self, base_url: str, api_key: str, model: str) -> None:
        self._settings = (base_url, api_key, model)
        super().__init__()
        s = get_settings()
        self._timeout = s.HARD_LLM_TIMEOUT_S
        self._extra: dict = {"max_tokens": s.HARD_LLM_MAX_TOKENS}
        if s.HARD_LLM_EFFORT.strip():
            self._extra["reasoning_effort"] = s.HARD_LLM_EFFORT.strip()
        if s.HARD_LLM_THINKING.strip() and model not in self._no_thinking_field:
            self._extra["thinking"] = {"type": s.HARD_LLM_THINKING.strip()}

    def _config(self) -> tuple[str, str, str]:
        return self._settings

    def _raw_text(self, system: str, user: str, json_mode: bool) -> str:
        return self._post(
            [{"role": "system", "content": system}, {"role": "user", "content": user}]
        )

    def _raw_stream(self, system: str, user: str) -> Iterator[str]:
        # One whole answer: the hard tier's turns are checked before the student sees them.
        yield self._raw_text(system, user, json_mode=False)

    def _raw_image(self, system: str, image: bytes, mime_type: str) -> str:
        import base64

        from src.ai.llm import shrink_image

        data, mime = shrink_image(image, mime_type)
        uri = f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}"
        content = [
            {"type": "text", "text": "Read this picture as the instructions say."},
            {"type": "image_url", "image_url": {"url": uri}},
        ]
        return self._post(
            [{"role": "system", "content": system}, {"role": "user", "content": content}]
        )

    def _post(self, messages: list[dict]) -> str:
        """One chat-completions call; errors become LLMError, tokens are counted (SET-05)."""
        body = {"model": self.model, "messages": messages, **self._extra}
        reply = self._send(body)
        if reply.status_code == 400 and "thinking" in body and "thinking" in _http_error("", reply):
            # A model without this thinking mode: drop the field for good and ask again.
            self._no_thinking_field.add(self.model)
            self._extra.pop("thinking", None)
            body = {key: value for key, value in body.items() if key != "thinking"}
            self.calls += 1
            reply = self._send(body)
        if reply.status_code != 200:
            raise LLMError("LLM_UNAVAILABLE", _http_error(self.name, reply))
        try:
            data = reply.json()
            choice = data["choices"][0]
            text = choice["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise LLMError("LLM_BAD_OUTPUT", f"{self.name} returned an unexpected reply") from exc
        usage = data.get("usage") or {}
        self.add_usage(usage.get("prompt_tokens"), usage.get("completion_tokens"))
        if choice.get("finish_reason") == "length":
            raise LLMError("LLM_BAD_OUTPUT", f"{self.name} answer cut at HARD_LLM_MAX_TOKENS")
        if not text:
            raise LLMError("LLM_BAD_OUTPUT", f"{self.name} returned an empty answer")
        return text

    def _send(self, body: dict) -> httpx.Response:
        try:
            return httpx.post(self._url, json=body, headers=self._headers, timeout=self._timeout)
        except httpx.HTTPError as exc:
            raise LLMError(
                "LLM_UNAVAILABLE", f"{self.name} unreachable: {type(exc).__name__}"
            ) from exc


def list_models(provider: str, api_key: str) -> list[str]:
    """Model ids the key can use, from the service's /models list (IDEA-005). Raises LLMError
    with the service's short message when the key is refused or the service is down."""
    url = GITHUB_CATALOG_URL if provider == "github" else USER_KEY_URLS[provider] + "/models"
    headers = {"Authorization": f"Bearer {api_key}"}
    if provider == "anthropic":  # its /models wants these headers instead of a Bearer token
        headers = {"x-api-key": api_key, "anthropic-version": "2023-06-01"}
    try:
        reply = httpx.get(url, headers=headers, timeout=MODELS_TIMEOUT_S)
    except httpx.HTTPError as exc:
        raise LLMError("LLM_UNAVAILABLE", f"{provider} unreachable: {type(exc).__name__}") from exc
    if reply.status_code != 200:
        raise LLMError("LLM_UNAVAILABLE", _http_error(provider, reply))
    try:
        body = reply.json()
        data = body if isinstance(body, list) else body.get("data", [])  # GitHub: a plain list
        ids = [str(m["id"]) for m in data if isinstance(m, dict) and m.get("id")]
    except (ValueError, AttributeError, TypeError) as exc:
        raise LLMError("LLM_BAD_OUTPUT", f"{provider} returned an unexpected model list") from exc
    return [i.removeprefix("models/") for i in ids]  # Gemini lists "models/gemini-..."
