"""Moved to `src/books/parsing.py` (v2 WP05, ADR 0020). This name stays until the Library is
removed (WP20): it is the same module, so imports and test patches reach the moved code."""

import sys

from src.books import parsing

sys.modules[__name__] = parsing
