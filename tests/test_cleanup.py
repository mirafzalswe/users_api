"""Tests for the automatic cleanup of unverified users."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.core.config import settings
from app.modules.users.models import User
from app.modules.verification.models import VerificationCode
from app.tasks.cleanup import delete_unverified
from tests.conftest import make_user


def _old() -> datetime:
    return datetime.now(timezone.utc) - timedelta(days=settings.UNVERIFIED_RETENTION_DAYS + 1)


def _recent() -> datetime:
    return datetime.now(timezone.utc) - timedelta(hours=1)


async def test_deletes_old_unverified(db_session):
    await make_user(db_session, "stale@example.com", is_verified=False, created_at=_old())
    deleted = await delete_unverified(db_session)
    await db_session.commit()
    assert deleted == 1
    remaining = (await db_session.execute(select(User))).scalars().all()
    assert remaining == []


async def test_keeps_recent_unverified(db_session):
    await make_user(db_session, "fresh@example.com", is_verified=False, created_at=_recent())
    deleted = await delete_unverified(db_session)
    await db_session.commit()
    assert deleted == 0


async def test_keeps_verified_even_if_old(db_session):
    await make_user(db_session, "old-verified@example.com", is_verified=True, created_at=_old())
    deleted = await delete_unverified(db_session)
    await db_session.commit()
    assert deleted == 0


async def test_mixed_population(db_session):
    await make_user(db_session, "stale@example.com", is_verified=False, created_at=_old())
    await make_user(db_session, "fresh@example.com", is_verified=False, created_at=_recent())
    await make_user(db_session, "verified@example.com", is_verified=True, created_at=_old())
    deleted = await delete_unverified(db_session)
    await db_session.commit()
    assert deleted == 1
    emails = {
        u.email for u in (await db_session.execute(select(User))).scalars().all()
    }
    assert emails == {"fresh@example.com", "verified@example.com"}


async def test_cascade_removes_verification_codes(db_session):
    user = await make_user(db_session, "stale@example.com", is_verified=False, created_at=_old())
    db_session.add(
        VerificationCode(
            user_id=user.id,
            code="123456",
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=30),
        )
    )
    await db_session.commit()

    await delete_unverified(db_session)
    await db_session.commit()

    codes = (await db_session.execute(select(VerificationCode))).scalars().all()
    assert codes == []  # removed via ON DELETE CASCADE
