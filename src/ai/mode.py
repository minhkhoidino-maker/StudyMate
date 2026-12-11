"""No-AI mode (ADR 0020, decision D10): one switch on the account turns every AI call off.

How it works: `AiModeMiddleware` gives every HTTP request a small mutable state; `current_user`
(src/auth/deps.py) marks it "off" when the signed-in student has `ai_enabled = False`. FastAPI
runs sync code in threads with a copy of the context, but the copy holds the same dict, so the
mark made by the dependency is seen by `get_llm()` inside the endpoint and its background jobs
(the same trick as `src/auth/ai_usage.py`). `get_llm()` then returns a client that refuses every
call with `LLMError("LLM_UNAVAILABLE")`, so each feature takes its algorithm path, exactly as when
no key or no quota is left.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

_state: ContextVar[dict | None] = ContextVar("ai_mode", default=None)

NO_AI_MESSAGE = "AI is switched off for this account (No-AI mode)"


def ai_off() -> bool:
    """True when the current request (or `no_ai()` block) runs with AI switched off (D10)."""
    state = _state.get()
    return bool(state and state.get("off"))


def mark_user(user: object) -> None:
    """Record the signed-in student's No-AI switch for this request (called by current_user)."""
    state = _state.get()
    if state is not None:
        state["off"] = not getattr(user, "ai_enabled", True)


def ai_available(user: object | None = None) -> bool:
    """May AI be used right now? False in No-AI mode or when `user` switched AI off (D10).

    A missing key or quota is not checked here: the provider chain raises LLMError then, and the
    caller keeps its algorithm result (the same path)."""
    if ai_off():
        return False
    return user is None or bool(getattr(user, "ai_enabled", True))


@contextmanager
def no_ai(off: bool = True) -> Iterator[None]:
    """Run a block with AI off (or on): scripts, benchmarks and tests."""
    token = _state.set({"off": off})
    try:
        yield
    finally:
        _state.reset(token)


class AiModeMiddleware:
    """Pure ASGI middleware: a fresh No-AI state for every HTTP request."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        token = _state.set({"off": False})
        try:
            await self.app(scope, receive, send)
        finally:
            _state.reset(token)
