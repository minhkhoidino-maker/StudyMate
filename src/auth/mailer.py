"""SMTP email delivery for password reset and security notices (ACC-05)."""

import smtplib
import ssl
from email.message import EmailMessage

from src.core.config import get_settings


def _send_email(recipient: str, subject: str, body: str) -> None:
    """Send a plain-text email over STARTTLS using configured SMTP settings (ACC-05)."""
    settings = get_settings()
    if not settings.SMTP_USER or not settings.SMTP_PASSWORD:
        raise RuntimeError("SMTP is not configured")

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
