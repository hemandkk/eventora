from celery import Celery

from app.core.config import get_settings

settings = get_settings()
celery_app = Celery(
    "eventora",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
)
celery_app.conf.task_always_eager = settings.app_env == "test"
