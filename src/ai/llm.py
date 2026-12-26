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

import io
import itertools
import json
import re
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from src.ai.mode import NO_AI_MESSAGE, ai_off
from src.core.config import get_settings

T = TypeVar("T", bound=BaseModel)
PROMPTS_DIR = Path(__file__).parent / "prompts"
# v1.13 (SET-05): clients built by get_llm() inside collect_clients(), so usage can be summed
_collected: ContextVar[list["LLMClient"] | None] = ContextVar("llm_collected", default=None)
# Process-wide hard-tier token counter and budget cap (ADR 0016); the lock makes the counter
# safe when several requests run at once.
_hard_tokens_used: int = 0
_hard_lock = threading.Lock()
# CHT-11/CHT-14: the teaching step an AI call belongs to ("lesson_plan", "lesson_unit:teach"),
# recorded with the provider and tier that answered, for "Why this answer?" and the trace.
_step: ContextVar[str] = ContextVar("llm_step", default="")
_call_seq = itertools.count()
MAX_IMAGE_SIDE = 1024  # pixels; a bigger picture is shrunk before it goes to the hard tier


@contextmanager
def ai_step(name: str) -> Iterator[None]:
    """Label the AI calls made inside this block with a step name (CHT-11)."""
    token = _step.set(name)
    try:
        yield
    finally:
        _step.reset(token)


def hard_key() -> str:
    """The hard tier's key: HARD_LLM_API_KEY, else the team's ANTHROPIC_API_KEY (v2, D9: one
    Claude key runs Haiku for quick jobs and Sonnet for long writing)."""
    s = get_settings()
    return s.HARD_LLM_API_KEY or s.ANTHROPIC_API_KEY


def hard_configured() -> bool:
    """True when the hard tier (e.g. Claude) has a key in .env (ADR 0016)."""
    return bool(hard_key())


def provider_label(name: str) -> str:
    """What "Why this answer?" shows for a provider: the hard tier as provider + model."""
    if name.startswith("hard-"):
        s = get_settings()
        return f"{s.HARD_LLM_PROVIDER or 'hard tier'} {s.HARD_LLM_MODEL}".strip()
    if name == "anthropic":  # the everyday Claude provider: say which model answered
        return f"anthropic {get_settings().ANTHROPIC_MODEL}"
    return name


def shrink_image(image: bytes, mime_type: str) -> tuple[bytes, str]:
    """A picture of at most MAX_IMAGE_SIDE pixels per side, as JPEG when it had to shrink
    (LIB-15 cost guard: a slide photo of 1600 px costs about four times the tokens)."""
    from PIL import Image

    try:
        with Image.open(io.BytesIO(image)) as im:
            if max(im.size) <= MAX_IMAGE_SIDE:
                return image, mime_type
            im.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE))
            out = io.BytesIO()
            im.convert("RGB").save(out, "JPEG", quality=85)
            return out.getvalue(), "image/jpeg"
    except Exception:  # noqa: BLE001 - an unreadable picture is sent as it is
        return image, mime_type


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
        self.call_log: list[dict] = []  # CHT-11: one entry per AI call (step, tier, provider)

    def answered_name(self) -> str:
        """The provider that gave the last answer (FallbackClient overrides it)."""
        return self.name

    def _log_call(self, ok: bool) -> None:
        """Record one AI call: its step, tier, the provider that answered and whether a hard
        step fell back to a free provider (CHT-11, ADR 0016)."""
        name = self.answered_name() if ok else ""
        fell_back = self.tier == "hard" and ok and not name.startswith("hard-")
        self.call_log.append(
            {
                "seq": next(_call_seq),
                "step": _step.get() or "other",
                "tier": self.tier,
                "provider": provider_label(name) if name else "none",
                "fallback": fell_back,
                "ok": ok,
            }
        )

    def add_usage(self, tokens_in: int | None, tokens_out: int | None, name: str = "") -> None:
        """Count the tokens one answer used, as the provider reported them (SET-05)."""
        tin, tout = int(tokens_in or 0), int(tokens_out or 0)
        self.tokens_in += tin
        self.tokens_out += tout
        provider = name or self.name
        row = self.usage.setdefault(provider, [0, 0])
        row[0] += tin
        row[1] += tout
        # The hard tier's own client reports its tokens once to the client around it; that
        # outer client charges them, whatever its tier (image reading uses the hard tier too).
        if provider.startswith("hard-") and self.name != provider:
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
        try:
            if sink is None:
                text = self._raw_text(system, user, json_mode=False).strip()
            else:
                sink("")
                parts = []
                for piece in self._raw_stream(system, user):
                    if piece:
                        parts.append(piece)
                        sink(piece)
                text = "".join(parts).strip()
                if not text:
                    raise LLMError("LLM_BAD_OUTPUT", f"{self.name} returned an empty answer")
        except LLMError:
            self._log_call(False)
            raise
        self._log_call(True)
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
            try:
                raw = self._raw_text(instructions, user, json_mode=True)
            except LLMError:
                self._log_call(False)
                raise
            try:
                result = schema.model_validate_json(_fix_json_escapes(_strip_fences(raw)))
            except ValidationError as exc:
                last_error = str(exc)[:300]
                continue
            self._log_call(True)
            return result
        self._log_call(False)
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
            try:
                raw = self._raw_image(instructions, image, mime_type)
            except LLMError:
                self._log_call(False)
                raise
            try:
                result = schema.model_validate_json(_fix_json_escapes(_strip_fences(raw)))
            except ValidationError as exc:
                last_error = str(exc)[:300]
                continue
            self._log_call(True)
            return result
        self._log_call(False)
        raise LLMError("LLM_BAD_OUTPUT", f"AI output did not match {schema.__name__}: {last_error}")

    def embed(self, texts: list[str]) -> list[list[float]] | None:
        """Embedding vectors, or None when the provider has none (search falls back to keywords)."""
        if not texts:
            return []
        return self._raw_embed(texts)


_LATEX_ESCAPED_PREFIXES = {
    "t": re.compile(r"^(?:ext|imes|heta|au|an|riangle|ilde|o|op)\b"),
    "f": re.compile(r"^(?:rac|orall)\b"),
    "b": re.compile(r"^(?:eta|inom|ar|egin)\b|^ig"),
    "r": re.compile(r"^(?:ight|ho|angle)\b"),
    "n": re.compile(r"^(?:abla|eq|e|otin|ewline|u)\b"),
}
_JSON_HEX4_RE = re.compile(r"^[0-9a-fA-F]{4}")


def _fix_json_escapes(raw: str) -> str:
    """Repair unescaped LaTeX backslashes (`\\text`, `\\times`, `\\frac`, `\\det`) inside JSON."""
    if "\\" not in raw:
        return raw
    out: list[str] = []
    in_str = False
    i = 0
    n = len(raw)
    while i < n:
        ch = raw[i]
        if not in_str:
            out.append(ch)
            if ch == '"':
                in_str = True
            i += 1
            continue
        if ch == '"':
            out.append(ch)
            in_str = False
            i += 1
            continue
        if ch != "\\":
            out.append(ch)
            i += 1
            continue
        if i + 1 >= n:
            out.append("\\\\")
            i += 1
            continue
        nxt = raw[i + 1]
        if nxt in ('"', "\\", "/"):
            out.append("\\" + nxt)
            i += 2
            continue
        if nxt == "u":
            if _JSON_HEX4_RE.match(raw[i + 2 : i + 6]):
                out.append("\\u")
            else:
                out.append("\\\\u")
            i += 2
            continue
        pat = _LATEX_ESCAPED_PREFIXES.get(nxt)
        if pat is not None:
            if pat.match(raw[i + 2 : i + 16]):
                out.append("\\\\" + nxt)
            else:
                out.append("\\" + nxt)
            i += 2
            continue
        # Any invalid JSON escape like `\det`, `\sum`, `\lambda`
        out.append("\\\\" + nxt)
        i += 2
    return "".join(out)


def _strip_fences(raw: str) -> str:
    """Extract JSON from an LLM answer even when wrapped in prose or ```json fences."""
    text = raw.strip()
    if "```" in text:
        parts = text.split("```")
        for idx in range(1, len(parts), 2):
            block = parts[idx].strip()
            if block.lower().startswith("json"):
                block = block[4:].strip()
            elif "\n" in block and not block.startswith(("{", "[")):
                block = block.split("\n", 1)[1].strip()
            if block.startswith(("{", "[")):
                return block
    if not text.startswith(("{", "[")):
        start_obj = text.find("{")
        start_arr = text.find("[")
        starts = [p for p in (start_obj, start_arr) if p != -1]
        if starts:
            start = min(starts)
            end_ch = "}" if text[start] == "{" else "]"
            end = text.rfind(end_ch)
            if end > start:
                return text[start : end + 1].strip()
    return text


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
    "anthropic",
)


@lru_cache
def _provider(name: str) -> type[LLMClient]:
    if name == "gemini":
        from src.ai.gemini import GeminiClient

        return GeminiClient
    if name == "stub":
        from src.ai.stub import StubClient

        return StubClient
    if name in ("groq", "mistral", "openrouter", "cloudflare", "github", "openai", "anthropic"):
        from src.ai import openai_compat

        return {
            "groq": openai_compat.GroqClient,
            "mistral": openai_compat.MistralClient,
            "openrouter": openai_compat.OpenRouterClient,
            "cloudflare": openai_compat.CloudflareClient,
            "github": openai_compat.GitHubModelsClient,
            "openai": openai_compat.OpenAICompatClient,
            "anthropic": openai_compat.AnthropicClient,
        }[name]
    raise ValueError(f"Unknown LLM_PROVIDER '{name}'. Use one or more of: {', '.join(PROVIDERS)}.")


def provider_names() -> list[str]:
    """LLM_PROVIDER as a list: "groq,mistral,gemini" → ["groq", "mistral", "gemini"]."""
    return [n.strip().lower() for n in get_settings().LLM_PROVIDER.split(",") if n.strip()]


def get_llm(
    user_key: tuple[str, str, str, int] | None = None,
    tier: str = "cheap",
    vision: bool = False,
) -> LLMClient:
    """Return a fresh client for the configured provider(s) (fresh = per-request call counter).

    `tier` routes "hard" steps (ADR 0016) to the configured HARD_LLM_* model (e.g. Claude
    Sonnet) when within HARD_LLM_TOKEN_CAP, falling back to the cheap chain otherwise.
    `vision` (LIB-13, LIB-15): an image reader that tries the free reader (Gemini) first and
    then the hard tier, which reads pictures through the OpenAI-compatible `image_url` part.
    `user_key` = (provider, api_key, model, user_id): the student's own key (IDEA-005).
    """
    names = provider_names() or ["stub"]
    selected_tier = "hard" if tier == "hard" else "cheap"
    if ai_off():  # v2, D10: No-AI mode — every call fails, every feature takes its algorithm path
        client: LLMClient = DisabledClient()
    elif vision and user_key is None and hard_configured():
        client = _build_vision(names)
    elif selected_tier == "hard" and user_key is None:
        client = _build_hard(names)
    else:
        client = _build(names, user_key)
    client.tier = selected_tier
    collected = _collected.get()
    if collected is not None:
        collected.append(client)
    return client


class DisabledClient(LLMClient):
    """The client of No-AI mode (D10): refuses every call, so callers use their fallback path."""

    name = "no-ai"

    def _raw_text(self, system: str, user: str, json_mode: bool) -> str:
        raise LLMError("LLM_UNAVAILABLE", NO_AI_MESSAGE)

    def _raw_image(self, system: str, image: bytes, mime_type: str) -> str:
        raise LLMError("LLM_UNAVAILABLE", NO_AI_MESSAGE)


def _hard_client() -> LLMClient:
    """The HARD_LLM_* client (raises LLMError when it cannot be built)."""
    from src.ai.openai_compat import USER_KEY_URLS, HardTierClient

    s = get_settings()
    base_url = s.HARD_LLM_BASE_URL or USER_KEY_URLS.get(
        s.HARD_LLM_PROVIDER.lower(), "https://api.anthropic.com/v1"
    )
    return HardTierClient(base_url, hard_key(), s.HARD_LLM_MODEL)


def _build_vision(names: list[str]) -> LLMClient:
    """Image reading: the free image reader (Gemini) first, the hard tier after it (LIB-15)."""
    from src.ai.fallback import FallbackClient

    if hard_cap_reached():
        return _build(names, None)
    try:
        hard = _hard_client()
    except LLMError:
        return _build(names, None)
    return FallbackClient(names, last=[hard], hard_name=hard.name)


def _build_hard(names: list[str]) -> LLMClient:
    """Build a hard-tier client with automatic fallback to `names` (ADR 0016)."""
    cap_hit = hard_cap_reached()
    if hard_key() and not cap_hit:
        from src.ai.fallback import FallbackClient

        try:
            hard = _hard_client()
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
