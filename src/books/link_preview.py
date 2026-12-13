"""Fetch OpenGraph / HTML page preview metadata safely for Book Whiteboard link cards."""

import ipaddress
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser

_CACHE_TTL_S = 1800.0
_ERROR_CACHE_TTL_S = 45.0
_CACHE_MAX = 256
_MAX_BYTES = 524_288
_CHUNK_BYTES = 32_768
_TIMEOUT_S = 5.0
_CACHE: dict[str, tuple[float, dict[str, str]]] = {}


_SKIP_TAGS = {"script", "style", "noscript", "nav", "header", "footer"}


class _MetaParser(HTMLParser):
    """Extract <title>, <meta> description/og/twitter tags, icon href, and first paragraph."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.in_title = False
        self.in_p = False
        self.skip_depth = 0
        self.title_chunks: list[str] = []
        self.p_chunks: list[str] = []
        self.first_p = ""
        self.meta: dict[str, str] = {}
        self.icon = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        low = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        if low in _SKIP_TAGS:
            self.skip_depth += 1
        elif low == "title":
            self.in_title = True
        elif low == "p" and not self.first_p and self.skip_depth == 0:
            self.in_p = True
            self.p_chunks = []
        elif low == "meta":
            key = (attr_map.get("property") or attr_map.get("name") or "").strip().lower()
            val = attr_map.get("content", "").strip()
            if key and val and key not in self.meta:
                self.meta[key] = val
        elif low == "link":
            rel = attr_map.get("rel", "").lower()
            href = attr_map.get("href", "").strip()
            if href and "icon" in rel and not self.icon:
                self.icon = href

    def handle_endtag(self, tag: str) -> None:
        low = tag.lower()
        if low in _SKIP_TAGS and self.skip_depth > 0:
            self.skip_depth -= 1
        elif low == "title":
            self.in_title = False
        elif low == "p" and self.in_p:
            self.in_p = False
            candidate = " ".join("".join(self.p_chunks).split())
            if len(candidate) >= 30 and not self.first_p:
                self.first_p = candidate[:280]

    def handle_data(self, data: str) -> None:
        if self.in_title and len("".join(self.title_chunks)) < 300:
            self.title_chunks.append(data)
        elif self.in_p and self.skip_depth == 0 and len("".join(self.p_chunks)) < 400:
            self.p_chunks.append(data)


def _is_public_host(hostname: str) -> bool:
    """Block loopback, private, link-local, multicast, and reserved addresses (SSRF guard)."""
    host = hostname.strip().lower()
    if not host or host in {"localhost", "127.0.0.1", "::1"} or host.endswith(".local"):
        return False
    try:
        infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
    except OSError:
        return False
    if not infos:
        return False
    for info in infos:
        addr_str = info[4][0].split("%")[0]
        try:
            ip = ipaddress.ip_address(addr_str)
        except ValueError:
            return False
        if not ip.is_global:
            return False
    return True


def _empty(url: str) -> dict[str, str]:
    parsed = urllib.parse.urlparse(url)
    domain = (parsed.netloc or "").split("@")[-1].split(":")[0]
    favicon = (
        f"https://www.google.com/s2/favicons?domain={urllib.parse.quote(domain)}&sz=64"
        if domain
        else ""
    )
    return {
        "url": url,
        "domain": domain,
        "title": "",
        "description": "",
        "image": "",
        "site_name": domain,
        "favicon": favicon,
    }


def _read_head_or_excerpt(resp) -> bytes:
    """Read HTML chunks up to _MAX_BYTES, stopping shortly after </head> when present."""
    buf = bytearray()
    head_end = -1
    while len(buf) < _MAX_BYTES:
        part = resp.read(min(_CHUNK_BYTES, _MAX_BYTES - len(buf)))
        if not part:
            break
        buf.extend(part)
        if head_end < 0:
            head_end = buf.lower().find(b"</head>")
        if head_end >= 0 and len(buf) >= head_end + 4096:
            break
    return bytes(buf)


def fetch_link_preview(url: str) -> dict[str, str]:
    """Fetch public OpenGraph metadata for a URL with caching and SSRF protection."""
    raw = (url or "").strip()
    parsed = urllib.parse.urlparse(raw)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc or parsed.username:
        return _empty(raw)

    now = time.monotonic()
    cached = _CACHE.get(raw)
    if cached and now < cached[0]:
        return cached[1]

    out = _empty(raw)
    hostname = parsed.hostname or ""
    if not _is_public_host(hostname):
        return out

    req = urllib.request.Request(
        raw,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.1",
            "Accept-Language": "vi,en-US;q=0.9,en;q=0.8",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=_TIMEOUT_S) as resp:  # noqa: S310
            final_url = resp.geturl() or raw
            final_host = urllib.parse.urlparse(final_url).hostname or ""
            if final_host != hostname and not _is_public_host(final_host):
                return out
            ctype = (resp.headers.get("Content-Type") or "").lower()
            if "html" not in ctype and "xhtml" not in ctype:
                return out
            chunk = _read_head_or_excerpt(resp)
            charset = resp.headers.get_content_charset() or "utf-8"
            html = chunk.decode(charset, errors="replace")
    except (urllib.error.URLError, ValueError, TimeoutError, OSError):
        _store_cache(raw, now + _ERROR_CACHE_TTL_S, out)
        return out

    parser = _MetaParser()
    try:
        parser.feed(html)
    except Exception:
        pass

    meta = parser.meta
    doc_title = " ".join("".join(parser.title_chunks).split())
    title = meta.get("og:title") or meta.get("twitter:title") or doc_title or ""
    desc = (
        meta.get("og:description")
        or meta.get("description")
        or meta.get("twitter:description")
        or parser.first_p
        or ""
    )
    img = meta.get("og:image") or meta.get("twitter:image") or ""
    site = meta.get("og:site_name") or out["domain"]
    if img:
        img = urllib.parse.urljoin(final_url, img)
        img_scheme = urllib.parse.urlparse(img).scheme
        if img_scheme not in {"http", "https"}:
            img = ""
    if parser.icon:
        icon_abs = urllib.parse.urljoin(final_url, parser.icon)
        if urllib.parse.urlparse(icon_abs).scheme in {"http", "https"}:
            out["favicon"] = icon_abs

    out.update(
        {
            "title": " ".join(title.split())[:180],
            "description": " ".join(desc.split())[:280],
            "image": img[:500],
            "site_name": " ".join(site.split())[:80],
        }
    )
    _store_cache(raw, now + _CACHE_TTL_S, out)
    return out


def _store_cache(url: str, expires_at: float, value: dict[str, str]) -> None:
    if len(_CACHE) >= _CACHE_MAX:
        oldest = min(_CACHE.items(), key=lambda kv: kv[1][0])[0]
        _CACHE.pop(oldest, None)
    _CACHE[url] = (expires_at, value)
