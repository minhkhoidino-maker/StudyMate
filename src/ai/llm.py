"""The only entry point to AI services (AGENTS.md section 6).

Providers live next to this file (gemini.py, openai_compat.py, stub.py); fallback.py chains
several of them when LLM_PROVIDER lists more than one (ADR 0007).

Usage:
    from src.ai.llm import get_llm, load_prompt, LLMError
    llm = get_llm()
    decision = llm.generate_json(load_prompt("route"), user_text, RouteDecision)

Every method raises LLMError (code LLM_UNAVAILABLE or LLM_BAD_OUTPUT) instead of provider
errors, so callers have exactly one failure type to turn into a fallback path.
"""

import json
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from src.core.config import get_settings

T = TypeVar("T", bound=BaseModel)
PROMPTS_DIR = Path(__file__).parent / "prompts"
# v1.13 (SET-05): clients built by get_llm() inside collect_clients(), so usage can be summed
_collected: ContextVar[list["LLMClient"] | None] = ContextVar("llm_collected", default=None)
# Process-wide hard-tier token counter and budget cap (ADR 0016); the lock makes the counter
# safe when several requests run at once.
_hard_tokens_used: int = 0
_hard_lock = threading.Lock()


def get_hard_tokens_used() -> int:
    """Return total tokens consumed by the hard tier so far (ADR 0016)."""
    with _hard_lock:
        return _hard_tokens_used


def reset_hard_budget() -> None:
    """Reset the in-memory hard-tier token counter (tests)."""
    global _hard_tokens_used
    with _hard_lock:
        _hard_tokens_used = 0


def hard_cap_reached() -> bool:
    """True when HARD_LLM_TOKEN_CAP is set and the hard tier has used it up (checked per call)."""
    cap = get_settings().HARD_LLM_TOKEN_CAP
    return cap > 0 and get_hard_tokens_used() >= cap


def _charge_hard(tokens: int) -> None:
    """Add one call's tokens to the hard-tier counter."""
    global _hard_tokens_used
    with _hard_lock:
        _hard_tokens_used += tokens


class LLMError(Exception):
    """AI call failed after retries. `code` is LLM_UNAVAILABLE or LLM_BAD_OUTPUT."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


class LLMClient:
    """Provider-independent interface. Providers implement the three `_raw_*` methods."""

    name = "base"

    def __init__(self) -> None:
        self.calls = 0  # counted into RequestLog.llm_calls
        self.tokens_in = 0  # v1.12: prompt tokens the provider reported (SET-05)
        self.tokens_out = 0  # v1.12: answer tokens
        self.usage: dict[str, list[int]] = {}  # provider name → [tokens_in, tokens_out]
        self.tier: str = "cheap"  # "cheap" | "hard" (ADR 0016)
        self.tier_fallback: bool = False  # True when hard tier fell back to cheap
        # v1.14 (CHT-01, ADR 0014): set by POST /chat/stream. The next generate_text call streams
        # its answer here piece by piece; an empty piece first means "started writing".
        self.on_text: Callable[[str], None] | None = None

    def add_usage(self, tokens_in: int | None, tokens_out: int | None, name: str = "") -> None:
        """Count the tokens one answer used, as the provider reported them (SET-05)."""
        tin, tout = int(tokens_in or 0), int(tokens_out or 0)
        self.tokens_in += tin
        self.tokens_out += tout
        provider = name or self.name
        row = self.usage.setdefault(provider, [0, 0])
        row[0] += tin
        row[1] += tout
        if self.tier == "hard" and provider.startswith("hard-"):
            _charge_hard(tin + tout)

    @property
    def main_provider(self) -> str | None:
        """The provider that used the most tokens in this request, for RequestLog (SET-05)."""
        if not self.usage:
            return None
        return max(self.usage, key=lambda name: sum(self.usage[name]))

    # --- provider hooks -------------------------------------------------------------------
    def _raw_text(self, system: str, user: str, json_mode: bool) -> str:
        raise NotImplementedError

    def _raw_embed(self, texts: list[str]) -> list[list[float]] | None:
        return None

    def _raw_stream(self, system: str, user: str) -> Iterator[str]:
        """Pieces of a free-text answer as the provider writes them (ADR 0014). Providers that
        cannot stream use this default: the whole answer as one piece."""
        yield self._raw_text(system, user, json_mode=False)

    def _raw_image(self, system: str, image: bytes, mime_type: str) -> str:
        raise LLMError("LLM_UNAVAILABLE", f"provider '{self.name}' cannot read images")

    # --- public API -----------------------------------------------------------------------
    def generate_text(self, system: str, user: str) -> str:
        """Free text answer (explanations, summaries).

        With `on_text` set, the answer is streamed there while it is written (CHT-01). Only the
        first answer of a request streams: a rewrite after the checks arrives whole, in the
        final response, so the student never sees two drafts mixed."""
        self.calls += 1
        sink, self.on_text = self.on_text, None
        if sink is None:
            return self._raw_text(system, user, json_mode=False).strip()
        sink("")
        parts = []
        for piece in self._raw_stream(system, user):
            if piece:
                parts.append(piece)
                sink(piece)
        text = "".join(parts).strip()
        if not text:
            raise LLMError("LLM_BAD_OUTPUT", f"{self.name} returned an empty answer")
        return text

    def generate_json(self, system: str, user: str, schema: type[T]) -> T:
        """Structured answer validated against a schemas.py model; one retry on bad output."""
        instructions = (
            f"{system}\n\nReturn ONLY one JSON object that matches this JSON schema:\n"
            f"{json.dumps(schema.model_json_schema(), ensure_ascii=False)}"
        )
        last_error = ""
        for _ in range(get_settings().LLM_MAX_RETRIES + 1):
            self.calls += 1
            raw = self._raw_text(instructions, user, json_mode=True)
            try:
                return schema.model_validate_json(_strip_fences(raw))
            except ValidationError as exc:
                last_error = str(exc)[:300]
        raise LLMError("LLM_BAD_OUTPUT", f"AI output did not match {schema.__name__}: {last_error}")

    def read_image(self, system: str, image: bytes, mime_type: str, schema: type[T]) -> T:
        """Structured reading of one image (LIB-13 handwriting); same validation and retry as
        generate_json. The image is the user's own upload and is sent only for this call."""
        instructions = (
            f"{system}\n\nReturn ONLY one JSON object that matches this JSON schema:\n"
            f"{json.dumps(schema.model_json_schema(), ensure_ascii=False)}"
        )
        last_error = ""
        for _ in range(get_settings().LLM_MAX_RETRIES + 1):
            self.calls += 1
            raw = self._raw_image(instructions, image, mime_type)
            try:
                return schema.model_validate_json(_strip_fences(raw))
            except ValidationError as exc:
                last_error = str(exc)[:300]
        raise LLMError("LLM_BAD_OUTPUT", f"AI output did not match {schema.__name__}: {last_error}")

    def embed(self, texts: list[str]) -> list[list[float]] | None:
        """Embedding vectors, or None when the provider has none (search falls back to keywords)."""
        if not texts:
            return []
        return self._raw_embed(texts)


def _strip_fences(raw: str) -> str:
    text = raw.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else ""
        text = text.rsplit("```", 1)[0]
    return text.strip()


def load_prompt(name: str) -> str:
    """Read src/ai/prompts/<name>.md."""
    return (PROMPTS_DIR / f"{name}.md").read_text(encoding="utf-8")


PROVIDERS = (
    "stub",
    "gemini",
    "groq",
    "mistral",
    "openrouter",
    "cloudflare",
    "github",
    "openai",
)


@lru_cache
def _provider(name: str) -> type[LLMClient]:
    if name == "gemini":
        from src.ai.gemini import GeminiClient

        return GeminiClient
    if name == "stub":
        from src.ai.stub import StubClient

        return StubClient
    if name in ("groq", "mistral", "openrouter", "cloudflare", "github", "openai"):
        from src.ai import openai_compat

        return {
            "groq": openai_compat.GroqClient,
            "mistral": openai_compat.MistralClient,
            "openrouter": openai_compat.OpenRouterClient,
            "cloudflare": openai_compat.CloudflareClient,
            "github": openai_compat.GitHubModelsClient,
            "openai": openai_compat.OpenAICompatClient,
        }[name]
    raise ValueError(f"Unknown LLM_PROVIDER '{name}'. Use one or more of: {', '.join(PROVIDERS)}.")


def provider_names() -> list[str]:
    """LLM_PROVIDER as a list: "groq,mistral,gemini" → ["groq", "mistral", "gemini"]."""
    return [n.strip().lower() for n in get_settings().LLM_PROVIDER.split(",") if n.strip()]


def get_llm(
    user_key: tuple[str, str, str, int] | None = None,
    tier: str = "cheap",
) -> LLMClient:
    """Return a fresh client for the configured provider(s) (fresh = per-request call counter).

    `tier` routes "hard" steps (ADR 0016) to the configured HARD_LLM_* model (e.g. Claude
    Sonnet) when within HARD_LLM_TOKEN_CAP, falling back to the cheap chain otherwise.
    `user_key` = (provider, api_key, model, user_id): the student's own key (IDEA-005).
    """
    names = provider_names() or ["stub"]
    selected_tier = "hard" if tier == "hard" else "cheap"
    if selected_tier == "hard" and user_key is None:
        client = _build_hard(names)
    else:
        client = _build(names, user_key)
    client.tier = selected_tier
    collected = _collected.get()
    if collected is not None:
        collected.append(client)
    return client


def _build_hard(names: list[str]) -> LLMClient:
    """Build a hard-tier client with automatic fallback to `names` (ADR 0016)."""
    s = get_settings()
    cap_hit = hard_cap_reached()
    if s.HARD_LLM_API_KEY and not cap_hit:
        from src.ai.fallback import FallbackClient
        from src.ai.openai_compat import USER_KEY_URLS, HardTierClient

        base_url = s.HARD_LLM_BASE_URL or USER_KEY_URLS.get(
            s.HARD_LLM_PROVIDER.lower(), "https://api.anthropic.com/v1"
        )
        try:
            hard = HardTierClient(base_url, s.HARD_LLM_API_KEY, s.HARD_LLM_MODEL)
            return FallbackClient(names, first=[hard], hard_name=hard.name)
        except LLMError:
            pass
    client = _build(names, None)
    if cap_hit or names != ["stub"]:
        client.tier_fallback = True
    return client


def _build(names: list[str], user_key: tuple[str, str, str, int] | None) -> LLMClient:
    first: list[LLMClient] = []
    if user_key:
        from src.ai.openai_compat import UserKeyClient

        provider, api_key, model, user_id = user_key
        try:
            first.append(UserKeyClient(provider, api_key, model, user_id))
        except LLMError:
            pass  # an unusable stored key: the team's providers answer
    if len(names) == 1 and not first:
        return _provider(names[0])()
    from src.ai.fallback import FallbackClient

    return FallbackClient(names, first=first)


@contextmanager
def collect_clients() -> Iterator[list[LLMClient]]:
    """Every client get_llm() builds inside this block is added to the list (SET-05), so the
    caller can add up the calls and tokens of one HTTP request."""
    clients: list[LLMClient] = []
    token = _collected.set(clients)
    try:
        yield clients
    finally:
        _collected.reset(token)


# --- IDEA-005: checks for a student's own key ------------------------------------------------
ANTHROPIC_MODELS = ["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"]


def list_user_models(provider: str, api_key: str) -> list[str]:
    """Model ids the student's key can use (IDEA-005). Raises LLMError when the key is refused."""
    from src.ai.openai_compat import list_models

    return list_models(provider, api_key)


def ping_user_key(provider: str, api_key: str, model: str, user_id: int = 0) -> None:
    """One tiny call with the student's key and model (IDEA-005). Raises LLMError on failure."""
    from src.ai.openai_compat import UserKeyClient

    UserKeyClient(provider, api_key, model, user_id).generate_text(
        "Reply with the single word OK.", "ping"
    )
