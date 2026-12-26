"""CSRF origin check and security headers, as plain ASGI middleware (ACC-02, R7)."""

from urllib.parse import urlsplit

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse

from src.core.config import get_settings

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
API_PREFIX = "/api/v1"
COOKIE_NAME = "sm_session"  # same value as src.auth.deps.SESSION_COOKIE (no import: no cycle)
HSTS = "max-age=31536000; includeSubDomains"
PERMISSIONS = "geolocation=(), payment=(), usb=()"


def _origin_of(value: str) -> tuple[str, str] | None:
    """(scheme, host[:port]) of an Origin or Referer value; None when it is not a web origin."""
    try:
        parts = urlsplit(value)
        _ = parts.port  # raises on a bad port
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username:
        return None
    return parts.scheme, parts.netloc.lower()


def origin_allowed(value: str, host: str | None) -> bool:
    """True when the origin is in FRONTEND_ORIGIN or the API's own origin (same host:port)."""
    got = _origin_of(value)
    if got is None:
        return False  # "null" (sandboxed iframes), junk, user-info tricks
    for allowed in get_settings().frontend_origins:
        frontend = _origin_of(allowed)
        if frontend is not None and got == frontend:
            return True
    return bool(host) and got[1] == host.lower()


def csrf_blocked(method: str, headers: Headers) -> bool:
    """Decide whether an unsafe request looks forged by another site (ACC-02, R7).

    A browser sends Origin on every unsafe request, so the Origin (else the Referer) must be the
    frontend or the API itself. With neither header the request is not from a browser page, which
    cannot be forged cross-site: it passes, except in production when it carries the session
    cookie, and when the browser itself says (Sec-Fetch-Site) that it is cross-site."""
    if method in SAFE_METHODS:
        return False
    host = headers.get("host")
    origin = headers.get("origin")
    if origin is not None:
        return not origin_allowed(origin, host)
    referer = headers.get("referer")
    if referer:
        return not origin_allowed(referer, host)
    if headers.get("sec-fetch-site", "same-origin") not in ("same-origin", "none"):
        return True
    return get_settings().APP_ENV == "prod" and COOKIE_NAME in headers.get("cookie", "")


def is_https(headers: Headers, scheme: str) -> bool:
    """True when the browser talked HTTPS to us, directly or through a proxy."""
    forwarded = headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
    return scheme == "https" or forwarded == "https"


class CsrfMiddleware:
    """Reject state-changing requests that come from a foreign site (403 CSRF_REJECTED)."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] == "http" and csrf_blocked(scope["method"], Headers(scope=scope)):
            body = {
                "error": {
                    "code": "CSRF_REJECTED",
                    "message": "This request did not come from StudyMate",
                    "details": None,
                }
            }
            await JSONResponse(body, status_code=403)(scope, receive, send)
            return
        await self.app(scope, receive, send)


class SecurityHeadersMiddleware:
    """Add the standard hardening headers to every response."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request_headers = Headers(scope=scope)
        path = scope["path"]
        https = is_https(request_headers, scope.get("scheme", "http"))
        prod = get_settings().APP_ENV == "prod"

        async def send_with_headers(message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["X-Content-Type-Options"] = "nosniff"
                is_download = path.startswith(API_PREFIX) and path.endswith("/download")
                if not is_download:
                    headers["X-Frame-Options"] = "SAMEORIGIN"
                headers["Referrer-Policy"] = "same-origin"
                headers["Permissions-Policy"] = PERMISSIONS
                if path.startswith(API_PREFIX):
                    if is_download:
                        ancestors = " ".join(["'self'", *get_settings().frontend_origins])
                        csp = f"frame-ancestors {ancestors}"  # PDF/photo shown in our viewer
                    else:
                        csp = "default-src 'none'; frame-ancestors 'self'"
                        headers.setdefault("Cache-Control", "no-store")
                    headers["Content-Security-Policy"] = csp
                if https or prod:
                    headers["Strict-Transport-Security"] = HSTS
            await send(message)

        await self.app(scope, receive, send_with_headers)
