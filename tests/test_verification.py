"""Tests for the email/SMS verification flow."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.modules.users.models import User
from app.modules.verification.models import VerificationCode
from app.modules.verification.service import (
    ConsoleNotificationSender,
    EmailNotificationSender,
    get_notification_sender,
)
from tests.conftest import API, TEST_PASSWORD


async def _signup_and_get_code(client, db_session, email="user@example.com"):
    await client.post(
        f"{API}/auth/signup", json={"email": email, "password": TEST_PASSWORD}
    )
    code = (
        await db_session.execute(
            select(VerificationCode).order_by(VerificationCode.id.desc())
        )
    ).scalars().first()
    return code


async def test_verify_success_marks_user_verified(client, db_session):
    code = await _signup_and_get_code(client, db_session)
    resp = await client.post(
        f"{API}/auth/verify", json={"email": "user@example.com", "code": code.code}
    )
    assert resp.status_code == 200
    user = (
        await db_session.execute(select(User).where(User.email == "user@example.com"))
    ).scalar_one()
    assert user.is_verified is True


async def test_verify_marks_code_used(client, db_session):
    code = await _signup_and_get_code(client, db_session)
    await client.post(f"{API}/auth/verify", json={"email": "user@example.com", "code": code.code})
    await db_session.refresh(code)
    assert code.is_used is True


async def test_verify_invalid_code(client, db_session):
    await _signup_and_get_code(client, db_session)
    resp = await client.post(
        f"{API}/auth/verify", json={"email": "user@example.com", "code": "000000"}
    )
    assert resp.status_code == 400


async def test_verify_unknown_email(client):
    resp = await client.post(
        f"{API}/auth/verify", json={"email": "ghost@example.com", "code": "123456"}
    )
    assert resp.status_code == 404


async def test_verify_reused_code_fails(client, db_session):
    code = await _signup_and_get_code(client, db_session)
    first = await client.post(
        f"{API}/auth/verify", json={"email": "user@example.com", "code": code.code}
    )
    assert first.status_code == 200
    # Re-create an unverified state to prove the code itself is now spent.
    user = (
        await db_session.execute(select(User).where(User.email == "user@example.com"))
    ).scalar_one()
    user.is_verified = False
    await db_session.commit()

    second = await client.post(
        f"{API}/auth/verify", json={"email": "user@example.com", "code": code.code}
    )
    assert second.status_code == 400  # code already used


async def test_verify_expired_code_fails(client, db_session):
    code = await _signup_and_get_code(client, db_session)
    # Force expiry into the past.
    code.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    await db_session.commit()

    resp = await client.post(
        f"{API}/auth/verify", json={"email": "user@example.com", "code": code.code}
    )
    assert resp.status_code == 400


def test_sender_is_console_without_smtp(monkeypatch):
    from app.modules.verification import service

    monkeypatch.setattr(service.settings, "SMTP_HOST", None)
    assert isinstance(get_notification_sender(), ConsoleNotificationSender)


def test_sender_is_email_with_smtp(monkeypatch):
    from app.modules.verification import service

    monkeypatch.setattr(service.settings, "SMTP_HOST", "smtp.gmail.com")
    assert isinstance(get_notification_sender(), EmailNotificationSender)


async def test_verify_wrong_then_correct(client, db_session):
    code = await _signup_and_get_code(client, db_session)
    bad = await client.post(
        f"{API}/auth/verify", json={"email": "user@example.com", "code": "999999"}
    )
    assert bad.status_code == 400
    good = await client.post(
        f"{API}/auth/verify", json={"email": "user@example.com", "code": code.code}
    )
    assert good.status_code == 200
