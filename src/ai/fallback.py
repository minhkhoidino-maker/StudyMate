"""Try several AI providers in order (ADR 0007). Set e.g. LLM_PROVIDER=groq,mistral,gemini.

- Text and JSON: the first provider that answers wins. A provider that fails (quota 429, server
  error, timeout, wrong key) rests for LLM_COOLDOWN_S seconds, so later requests start with the
  next one instead of waiting on the same error again.
- Images: only providers that can read images are tried: Gemini, then the hard tier (Claude)
  when get_llm(vision=True) adds it at the end (LIB-15, 2026-11-28).
- Embeddings: always the first provider that has them, never a fallback. Vectors from two
  providers cannot be compared, so mixing them would break search; on failure, search uses keywords.
- A provider without a key in .env is left out when the client is built; when none has a key,
  the offline stub answers (labelled "[stub AI]"), so the app keeps working.
"""

import logging
import time
from collections.abc import Iterator

from src.ai.llm import LLMClient, LLMError, _provider, hard_cap_reached
from src.core.config import get_settings

log = logging.getLogger("studymate.ai")


def _has(client: LLMClient, hook: str) -> bool:
    """True when the provider implements `hook` itself instead of the base class default."""
    return getattr(type(client), hook) is not getattr(LLMClient, hook)


def _take_pick_calls(client: LLMClient) -> int:
    """Test calls a provider made while choosing its model (ADR 0007), counted once (R4)."""
    count = getattr(client, "pick_calls", 0)
    if count:
        client.pick_calls = 0  # type: ignore[attr-defined]
    return count


class FallbackClient(LLMClient):
    name = "fallback"
    _resting_until: dict[str, float] = {}  # provider name → monotonic time; shared by requests

    def __init__(
        self,
        names: list[str],
        first: list[LLMClient] | None = None,
        hard_name: str | None = None,  # ADR 0016: the name of the hard-tier client
        last: list[LLMClient] | None = None,  # LIB-15: tried after the team's providers
    ) -> None:
        super().__init__()
        self._hard_name = hard_name
        self.clients: list[LLMClient] = list(first or [])  # IDEA-005: the student's own key
        own = len(self.clients)
        missing = []
        for name in names:
            try:
                self.clients.append(_provider(name)())
            except LLMError as exc:  # usually a missing key: skip it, keep the others
                missing.append(str(exc))
        for reason in missing:
            log.warning("AI provider left out: %s", reason)
        if len(self.clients) == own:  # no team key: answer offline instead of failing every request
            log.warning("No AI provider has a key; using the offline stub")
            self.clients.append(_provider("stub")())
        self.clients += list(last or [])
        self.answered_by = ""  # name of the provider that gave the last answer

    def answered_name(self) -> str:
        """The provider that gave the last answer (CHT-11)."""
        return self.answered_by or self.name

    @classmethod
    def reset(cls) -> None:
        """Forget which providers are resting (tests)."""
        cls._resting_until = {}

    def _ordered(self, clients: list[LLMClient]) -> list[LLMClient]:
        """Ready providers first, resting ones last (still tried when nothing else is left)."""
        if self._hard_name and hard_cap_reached():  # the cap is checked on every call (ADR 0016)
            skipped = [c for c in clients if c.name == self._hard_name]
            if skipped:
                self.tier_fallback = True
                clients = [c for c in clients if c.name != self._hard_name]
        now = time.monotonic()
        ready = [c for c in clients if self._resting_until.get(c.name, 0.0) <= now]
        return ready + [c for c in clients if c not in ready]

    def _collect_usage(self, client: LLMClient) -> None:
        """Move the tokens a provider reported into this request's totals (SET-05)."""
        for name, (tokens_in, tokens_out) in client.usage.items():
            self.add_usage(tokens_in, tokens_out, name)
        client.usage, client.tokens_in, client.tokens_out = {}, 0, 0

    def _failed(self, client: LLMClient, exc: LLMError, errors: list[str]) -> None:
        """Book a provider's failure: its tokens, its test calls, and a rest when it is down."""
        self._collect_usage(client)
        self.calls += _take_pick_calls(client)
        errors.append(f"{client.name}: {exc}")
        if exc.code == "LLM_UNAVAILABLE":
            rest = get_settings().LLM_COOLDOWN_S
            self._resting_until[client.name] = time.monotonic() + rest
        log.warning("AI provider %s failed (%s); trying the next one", client.name, exc)

    def _answered(self, client: LLMClient) -> None:
        self._collect_usage(client)
        self.calls += _take_pick_calls(client)
        self._resting_until.pop(client.name, None)
        self.answered_by = client.name
        # Flag when a hard-tier request fell back to cheap.
        if self._hard_name and self.tier == "hard" and client.name != self._hard_name:
            self.tier_fallback = True

    def _first_answer(self, clients: list[LLMClient], hook: str, *args):
        errors: list[str] = []
        for attempt, client in enumerate(self._ordered(clients)):
            if attempt:
                self.calls += 1  # each extra provider tried is one more LLM call
            try:
                result = getattr(client, hook)(*args)
            except LLMError as exc:
                self._failed(client, exc, errors)
                continue
            self._answered(client)
            return result
        raise LLMError("LLM_UNAVAILABLE", "All AI providers failed. " + " | ".join(errors))

    def _raw_stream(self, system: str, user: str) -> Iterator[str]:
        """Stream from the first provider that answers (ADR 0014). The next provider is tried
        only while nothing was sent yet; a failure in the middle of an answer is raised, and the
        chat then shows its usual fallback text instead of half an answer."""
        errors: list[str] = []
        for attempt, client in enumerate(self._ordered(self.clients)):
            if attempt:
                self.calls += 1
            started = False
            try:
                for piece in client._raw_stream(system, user):
                    started = True
                    yield piece
            except LLMError as exc:
                self._failed(client, exc, errors)
                if started:
                    raise
                continue
            self._answered(client)
            return
        raise LLMError("LLM_UNAVAILABLE", "All AI providers failed. " + " | ".join(errors))

    def _raw_text(self, system: str, user: str, json_mode: bool) -> str:
        return self._first_answer(self.clients, "_raw_text", system, user, json_mode)

    def _raw_image(self, system: str, image: bytes, mime_type: str) -> str:
        readers = [c for c in self.clients if _has(c, "_raw_image")]
        if not readers:
            return super()._raw_image(system, image, mime_type)
        return self._first_answer(readers, "_raw_image", system, image, mime_type)

    def _raw_embed(self, texts: list[str]) -> list[list[float]] | None:
        embedder = next((c for c in self.clients if _has(c, "_raw_embed")), None)
        return embedder._raw_embed(texts) if embedder else None
