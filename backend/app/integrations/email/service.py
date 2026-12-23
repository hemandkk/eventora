import logging
import smtplib
from email.message import EmailMessage

from app.core.config import get_settings

logger = logging.getLogger("eventora.email")


def send_email(*, to_email: str, subject: str, body: str) -> str:
    """Send through SMTP when configured, otherwise log. Returns "sent" or "logged"."""
    settings = get_settings()
    if not settings.smtp_host:
        # Bodies contain private links, so they are only logged outside production.
        shown = body if settings.is_development else "[hidden]"
        logger.info("To=%s Subject=%s Body=%s Env=%s", to_email, subject, shown, settings.app_env)
        return "logged"
    message = EmailMessage()
    message["From"] = settings.smtp_from
    message["To"] = to_email
    message["Subject"] = subject
    message.set_content(body)
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as client:
        if settings.smtp_starttls:
            client.starttls()
        if settings.smtp_username:
            client.login(settings.smtp_username, settings.smtp_password)
        client.send_message(message)
    return "sent"
