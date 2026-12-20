import logging

from app.core.config import get_settings

logger = logging.getLogger("eventora.email")


def send_email(*, to_email: str, subject: str, body: str) -> None:
    settings = get_settings()
    logger.info(
        "email.dispatch",
        extra={"request_id": None},
    )
    logger.info("To=%s Subject=%s Body=%s Env=%s", to_email, subject, body, settings.app_env)
