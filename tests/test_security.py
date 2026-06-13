"""Tests for password hashing and JWT token handling."""
from datetime import datetime, timedelta, timezone

from jose import jwt

from app.core.config import settings
from app.core.security import (
    TokenType,
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from tests.conftest import API, auth, make_user


def test_password_hash_roundtrip():
    h = hash_password("password123")
    assert h != "password123"
    assert verify_password("password123", h) is True
    assert verify_password("wrong", h) is False


def test_access_and_refresh_tokens_differ_by_type():
    access = decode_token(create_access_token("1", "user"))
    refresh = decode_token(create_refresh_token("1", "admin"))
    assert access["type"] == TokenType.ACCESS.value
    assert refresh["type"] == TokenType.REFRESH.value
    assert access["sub"] == "1"
    assert refresh["role"] == "admin"


async def test_tampered_token_rejected(client, db_session):
    await make_user(db_session, "me@example.com")
    from tests.conftest import access_token

    token = await access_token(client, "me@example.com")
    tampered = token[:-2] + ("aa" if not token.endswith("aa") else "bb")
    resp = await client.get(f"{API}/me", headers=auth(tampered))
    assert resp.status_code == 401


async def test_expired_access_token_rejected(client, db_session):
    user = await make_user(db_session, "me@example.com")
    # Hand-craft an already-expired access token.
    now = datetime.now(timezone.utc)
    expired = jwt.encode(
        {
            "sub": str(user.id),
            "role": "user",
            "type": TokenType.ACCESS.value,
            "iat": now - timedelta(hours=2),
            "exp": now - timedelta(hours=1),
        },
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )
    resp = await client.get(f"{API}/me", headers=auth(expired))
    assert resp.status_code == 401


async def test_token_signed_with_wrong_secret_rejected(client, db_session):
    user = await make_user(db_session, "me@example.com")
    forged = jwt.encode(
        {
            "sub": str(user.id),
            "role": "admin",
            "type": TokenType.ACCESS.value,
            "exp": datetime.now(timezone.utc) + timedelta(hours=1),
        },
        "totally-wrong-secret",
        algorithm=settings.JWT_ALGORITHM,
    )
    resp = await client.get(f"{API}/me", headers=auth(forged))
    assert resp.status_code == 401
