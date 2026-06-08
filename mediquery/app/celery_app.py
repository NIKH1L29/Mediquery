from celery import Celery

from .config import get_settings

settings = get_settings()

celery_app = Celery(
    "mediquery",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
)

# Ensure task modules are imported so Celery registers them.
from . import tasks  # noqa: E402,F401

