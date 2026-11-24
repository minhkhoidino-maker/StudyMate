"""Web search for the chat (IDEA-001 Phase 5, ADR 0011).

One call to the Tavily search API through plain httpx. Only the topic of the student's message
is sent: the "search the web" words, e-mail addresses and phone numbers are removed first, and
nothing else about the student (files, name, tasks) ever goes into a query. Results are untrusted
web text: a result whose snippet looks like instructions to an AI is dropped (LIB-03 scan), and
the rest go to the model only as data inside <web_result> tags.
"""

import re

import httpx

from src.core.config import get_settings
from src.models.schemas import WebSource
from src.safeguards.injection import is_flagged

SNIPPET_CHARS = 600
QUERY_CHARS = 200

# Words that ask for a web search, removed from the query ("tìm trên mạng giúp mình về đệ quy")
_ASK_WEB = re.compile(
    r"\b(hãy\s+|bạn\s+|làm ơn\s+)?(tìm\s+hiểu|tìm\s+kiếm|tìm|tra\s+cứu|tra|kiếm|search(\s+for)?|"
    r"look\s+up|google|find)\b|"
    r"\b(trên|lên)\s+(mạng|internet|google|web)\b|\b(on|from)\s+(the\s+)?(web|internet|google)\b|"
    r"\b(online|the\s+web|internet|web\s+search)\b|"
    r"\b(giúp|giùm|cho)\s+(mình|tôi|em)\b|\b(please|for\s+me)\b|"
    r"^\s*(về|about)\b",
    re.IGNORECASE,
)
# Sentence-final particles ("… đi", "… nhé"): removed only at the end, so "đi bộ" keeps its "đi"
_PARTICLE = r"(xem|thử|đi|nha|nhé|nhá|với)"
_PARTICLES = re.compile(rf"(^|\s){_PARTICLE}(\s+{_PARTICLE})*\s*[.!?]*\s*$", re.IGNORECASE)
_EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
_PHONE = re.compile(r"(?<!\d)(\+?\d[\d .-]{7,}\d)(?!\d)")


class WebSearchError(Exception):
    """The search service failed, timed out or refused the key (IDEA-001 Phase 5)."""


def web_query(text: str) -> str:
    """The topic to search for: the message without the search words and private data
    (IDEA-001 Phase 5). '' when nothing is left."""
    query = _EMAIL.sub(" ", text)
    query = _PHONE.sub(" ", query)
    query = _ASK_WEB.sub(" ", query)
    query = re.sub(r"^[\s:,]*(về|about|for)\b", " ", query.strip(), flags=re.IGNORECASE)
    query = _PARTICLES.sub("", " ".join(query.split()))
    query = " ".join(query.split()).strip(" ,.:;?!\"'")
    return query[:QUERY_CHARS]


def search_web(query: str) -> list[WebSource]:
    """Search the web for query; at most WEB_SEARCH_RESULTS safe results (IDEA-001 Phase 5).

    Raises WebSearchError when the service fails. Call only when TAVILY_API_KEY is set.
    """
    settings = get_settings()
    try:
        res = httpx.post(
            settings.WEB_SEARCH_URL,
            json={
                "query": query,
                "max_results": settings.WEB_SEARCH_RESULTS,
                "search_depth": "basic",
            },
            headers={"Authorization": f"Bearer {settings.TAVILY_API_KEY}"},
            timeout=settings.WEB_SEARCH_TIMEOUT_S,
        )
    except httpx.HTTPError as error:
        raise WebSearchError(type(error).__name__) from error
    if res.status_code != 200:
        raise WebSearchError(f"HTTP {res.status_code}")
    try:
        raw = res.json().get("results", [])
    except ValueError as error:
        raise WebSearchError("bad JSON") from error
    results: list[WebSource] = []
    for item in raw:
        url = str(item.get("url", ""))
        snippet = " ".join(str(item.get("content", "")).split())[:SNIPPET_CHARS]
        title = " ".join(str(item.get("title", "")).split())[:200] or url
        if not url.startswith(("https://", "http://")) or is_flagged(f"{title} {snippet}"):
            continue  # not a web page, or text that tries to instruct the AI
        results.append(WebSource(title=title, url=url, snippet=snippet))
    return results[: settings.WEB_SEARCH_RESULTS]


def web_block(results: list[WebSource]) -> str:
    """Results as tagged data for the prompt; quotes in titles cannot break the tag."""
    return "\n".join(
        f'<web_result id="W{i}" title="{r.title.replace(chr(34), chr(39))}" url="{r.url}">\n'
        f"{r.snippet}\n</web_result>"
        for i, r in enumerate(results, 1)
    )
