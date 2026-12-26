"""The <source> wrapper that keeps retrieved file text as data (AGENTS.md section 6, R7)."""

import re

_SOURCE_MARK = re.compile(r"<(/?)source", re.IGNORECASE)


def _escape_attr(value: object) -> str:
    return (
        str(value)
        .replace("&", "&amp;")
        .replace('"', "&quot;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def source_tag(body: str, **attrs: object) -> str:
    """One `<source ...>` block: attribute values are escaped, and `<source` / `</source` inside
    the body are neutralised, so file names and file text cannot close or forge the wrapper."""
    shown = "".join(f' {name}="{_escape_attr(value)}"' for name, value in attrs.items())
    safe_body = _SOURCE_MARK.sub(r"&lt;\1source", body)
    return f"<source{shown}>\n{safe_body}\n</source>"
