"""Celery application and periodic schedule (beat)."""
from celery import Celery

from app.core.config import settings

celery_app = Celery(
    "users_api",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=["app.tasks.cleanup"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
)

# Run the cleanup task on a fixed interval (configurable via env).
celery_app.conf.beat_schedule = {
    "cleanup-unverified-users": {
        "task": "app.tasks.cleanup.delete_unverified_users",
        "schedule": float(settings.CLEANUP_INTERVAL_SECONDS),
    }
}
