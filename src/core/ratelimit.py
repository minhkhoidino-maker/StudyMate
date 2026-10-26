"""Small in-memory sliding-window rate limiter (R7: protects guest sign-up and the AI quota).

One process only (the MVP runs a single uvicorn worker); counters reset on restart.
"""

import time
from collections import defaultdict, deque
from threading import Lock

from src.core.errors import AppError

_hits: dict[str, deque[float]] = defaultdict(deque)
_lock = Lock()


def check(key: str, limit: int, window_s: float) -> None:
    """Raise 429 RATE_LIMITED when `key` was used `limit` times within `window_s` seconds."""
    if limit <= 0:
        return
    now = time.monotonic()
    with _lock:
        hits = _hits[key]
        while hits and now - hits[0] > window_s:
            hits.popleft()
        if len(hits) >= limit:
            retry = int(window_s - (now - hits[0])) + 1
            raise AppError(
                "RATE_LIMITED",
                "Too many requests. Try again in a moment",
                429,
                {"retry_after_s": retry},
            )
        hits.append(now)


def reset() -> None:
    """Forget all counters (tests)."""
    with _lock:
        _hits.clear()
