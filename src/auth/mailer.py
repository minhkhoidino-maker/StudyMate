import smtplib
import ssl
from email.message import EmailMessage

from src.core.config import get_settings


def send_temporary_password(recipient: str, password: str):
    settings = get_settings()

    if not settings.SMTP_USER or not settings.SMTP_PASSWORD:
        raise RuntimeError("SMTP is not configured")

    msg = EmailMessage()
    msg["Subject"] = "StudyMate - Temporary Password"
    msg["From"] = settings.SMTP_FROM or settings.SMTP_USER
    msg["To"] = recipient

    msg.set_content(
        "Your StudyMate temporary password is:\n\n"
        f"{password}\n\n"
        "Please sign in and change your password in Settings."
    )

    with smtplib.SMTP(
        settings.SMTP_HOST,
        settings.SMTP_PORT,
        timeout=12
    ) as smtp:
        smtp.starttls(context=ssl.create_default_context())
        smtp.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
        smtp.send_message(msg)

def send_reset_password_link(recipient: str, reset_link: str):
    settings = get_settings()

    if not settings.SMTP_USER or not settings.SMTP_PASSWORD:
        raise RuntimeError("SMTP is not configured")

    msg = EmailMessage()
    msg["Subject"] = "StudyMate - Reset Password"
    msg["From"] = settings.SMTP_FROM or settings.SMTP_USER
    msg["To"] = recipient

    msg.set_content(
        "You requested to reset your StudyMate password.\n\n"
        "Click the link below to create a new password:\n\n"
        f"{reset_link}\n\n"
        "This link will expire in 30 minutes.\n\n"
        "If you did not request a password reset, "
        "please ignore this email."
    )

    with smtplib.SMTP(
        settings.SMTP_HOST,
        settings.SMTP_PORT,
        timeout=12
    ) as smtp:
        smtp.starttls(context=ssl.create_default_context())
        smtp.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
        smtp.send_message(msg)
