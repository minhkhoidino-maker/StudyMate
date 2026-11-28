"""Shared helpers for evaluation runners (R8)."""

import sys
from typing import TextIO


def configure_console(stream: TextIO | None = None) -> None:
    """Reconfigure stdout (or stream) to UTF-8 with replacement for safe console output (R8)."""
    target = sys.stdout if stream is None else stream
    reconfigure = getattr(target, "reconfigure", None)
    if callable(reconfigure):
        reconfigure(encoding="utf-8", errors="replace")
