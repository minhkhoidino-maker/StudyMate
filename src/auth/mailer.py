"""Email delivery for password reset and security notices (ACC-05).

Prefers HTTPS transports (port 443: Resend, Brevo, or an HTTPS mail webhook such as Google Apps
Script) so delivery works on cloud free tiers (e.g. Render Free) that block outbound SMTP port 587,
and falls back to standard STARTTLS SMTP when configured.
"""

import smtplib
import ssl
from email.message import EmailMessage
from email.utils import parseaddr
from urllib.parse import urlsplit

import httpx

from src.core.config import get_settings

HTTP_MAIL_TIMEOUT_S = 15.0
_CONSUMER_MAIL_DOMAINS = {"gmail.com", "googlemail.com", "yahoo.com", "outlook.com", "hotmail.com"}


def _webhook_ready() -> bool:
    """The webhook gets reset links, so it needs HTTPS and a secret of its own. SECRET_KEY is never
    used instead: it encrypts the students' AI keys and must not leave this server."""
    s = get_settings()
    url = s.MAIL_WEBHOOK_URL.strip().lower()
    return url.startswith("https://") and bool(s.MAIL_WEBHOOK_SECRET.strip())


def mail_configured() -> bool:
    """True when at least one email delivery transport (HTTPS API/webhook or SMTP) is configured."""
    s = get_settings()
    return bool(
        s.RESEND_API_KEY.strip()
        or s.BREVO_API_KEY.strip()
        or _webhook_ready()
        or (s.SMTP_USER.strip() and s.SMTP_PASSWORD.strip())
    )


def failure_reason(exc: Exception) -> str:
    """Why a delivery failed, for the log. Only our own messages are written out: the text of a
    library error may hold an address or a link."""
    return str(exc) if type(exc) is RuntimeError else type(exc).__name__


def _sender_parts() -> tuple[str, str, str]:
    """Return (raw_from, display_name, email_address) from SMTP_FROM / SMTP_USER."""
    s = get_settings()
    raw = (s.SMTP_FROM or s.SMTP_USER or "StudyMate <noreply@studymatee.id.vn>").strip()
    name, addr = parseaddr(raw)
    if not addr:
        addr = s.SMTP_USER.strip() or "noreply@studymatee.id.vn"
    return raw, (name or "StudyMate"), addr


def _resend_from_header() -> str:
    """Use configured sender unless it is a consumer webmail (Resend requires a verified domain)."""
    raw_from, name, addr = _sender_parts()
    domain = addr.rsplit("@", 1)[-1].lower() if "@" in addr else ""
    if domain and domain not in _CONSUMER_MAIL_DOMAINS:
        return raw_from if "<" in raw_from else f"{name} <{addr}>"
    host = (urlsplit(get_settings().primary_frontend_origin).hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    fallback_domain = host if host and host != "localhost" and "." in host else "studymatee.id.vn"
    return f"{name} <noreply@{fallback_domain}>"


def _send_via_resend(api_key: str, recipient: str, subject: str, body: str) -> None:
    from_header = _resend_from_header()
    res = httpx.post(
        "https://api.resend.com/emails",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={"from": from_header, "to": [recipient], "subject": subject, "text": body},
        timeout=HTTP_MAIL_TIMEOUT_S,
    )
    if res.status_code >= 400:
        raise RuntimeError(f"Resend API failed ({res.status_code})")


def _send_via_brevo(api_key: str, recipient: str, subject: str, body: str) -> None:
    _, name, addr = _sender_parts()
    res = httpx.post(
        "https://api.brevo.com/v3/smtp/email",
        headers={
            "api-key": api_key,
            "Accept": "application/json",
            "Content-Type": "application/json",
        },
        json={
            "sender": {"name": name, "email": addr},
            "to": [{"email": recipient}],
            "subject": subject,
            "textContent": body,
        },
        timeout=HTTP_MAIL_TIMEOUT_S,
    )
    if res.status_code >= 400:
        raise RuntimeError(f"Brevo API failed ({res.status_code})")


def _send_via_webhook(url: str, recipient: str, subject: str, body: str) -> None:
    s = get_settings()
    _, name, _ = _sender_parts()
    res = httpx.post(
        url,
        json={
            "secret": s.MAIL_WEBHOOK_SECRET.strip(),
            "to": recipient,
            "subject": subject,
            "text": body,
            "from_name": name,
        },
        follow_redirects=True,
        timeout=HTTP_MAIL_TIMEOUT_S,
    )
    if res.status_code >= 400:
        raise RuntimeError(f"Mail webhook failed ({res.status_code})")
    try:
        payload = res.json()
    except ValueError:
        payload = None
    if isinstance(payload, dict) and payload.get("ok") is False:
        raise RuntimeError("Mail webhook rejected the request")


def _send_email(recipient: str, subject: str, body: str) -> None:
    """Deliver a plain-text email via HTTPS transport (443) first, else STARTTLS SMTP (ACC-05)."""
    settings = get_settings()
    if settings.RESEND_API_KEY.strip():
        _send_via_resend(settings.RESEND_API_KEY.strip(), recipient, subject, body)
        return
    if settings.BREVO_API_KEY.strip():
        _send_via_brevo(settings.BREVO_API_KEY.strip(), recipient, subject, body)
        return
    if _webhook_ready():
        _send_via_webhook(settings.MAIL_WEBHOOK_URL.strip(), recipient, subject, body)
        return

    if not settings.SMTP_USER or not settings.SMTP_PASSWORD:
        raise RuntimeError("Email delivery is not configured")

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = settings.SMTP_FROM or settings.SMTP_USER
    msg["To"] = recipient
    msg.set_content(body)

    with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=12) as smtp:
        smtp.starttls(context=ssl.create_default_context())
        smtp.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
        smtp.send_message(msg)


def send_reset_password_link(recipient: str, reset_link: str) -> None:
    """Send a single-use password reset link email (ACC-05)."""
    _send_email(
        recipient=recipient,
        subject="StudyMate - Reset Password",
        body=(
            "You requested to reset your StudyMate password.\n\n"
            "Click the link below to create a new password:\n\n"
            f"{reset_link}\n\n"
            "This link will expire in 30 minutes.\n\n"
            "If you did not request a password reset, please ignore this email."
        ),
    )


def send_password_changed_notice(recipient: str) -> None:
    """Send a security notification email after a password is changed or reset (ACC-05)."""
    _send_email(
        recipient=recipient,
        subject="StudyMate - Password Changed",
        body=(
            "Your StudyMate account password has just been changed.\n\n"
            "All existing sessions have been signed out for your security.\n\n"
            "If you did not make this change, please reset your password immediately."
        ),
    )
