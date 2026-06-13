"""Periodic cleanup of users who never completed verification."""
import asyncio
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.modules.users.models import User
from app.tasks.celery_app import celery_app

logger = logging.getLogger("app.tasks.cleanup")


async def delete_unverified(session: AsyncSession) -> int:
    """Delete unverified users past the retention window. Returns the count (no commit)."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=settings.UNVERIFIED_RETENTION_DAYS)
    # Batch job, so skip session sync and let the DB do the filtering.
    result = await session.execute(
        delete(User)
        .where(User.is_verified.is_(False), User.created_at < cutoff)
        .execution_options(synchronize_session=False)
    )
    return result.rowcount or 0


async def _run_cleanup() -> int:
    async with AsyncSessionLocal() as session:
        deleted = await delete_unverified(session)
        await session.commit()
        return deleted


@celery_app.task(name="app.tasks.cleanup.delete_unverified_users")
def delete_unverified_users() -> int:
    """Celery task: remove unverified users older than the retention window."""
    deleted = asyncio.run(_run_cleanup())
    logger.info("Cleanup removed %d unverified user(s).", deleted)
    return deleted
