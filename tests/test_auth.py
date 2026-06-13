"""Tests for signup, login and refresh."""
from sqlalchemy import select

from app.core.security import TokenType, create_access_token, decode_token
from app.modules.verification.models import VerificationCode
from tests.conftest import API, TEST_PASSWORD


async def signup(client, email="user@example.com", password=TEST_PASSWORD, **extra):
    payload = {"email": email, "password": password, **extra}
    return await client.post(f"{API}/auth/signup", json=payload)


# signup 


async def test_signup_creates_unverified_user(client):
    resp = await signup(client, first_name="Jane", last_name="Doe")
    assert resp.status_code == 201
    body = resp.json()
    assert body["email"] == "user@example.com"
    assert body["first_name"] == "Jane"
    assert body["last_name"] == "Doe"
    assert body["is_verified"] is False
    assert body["role"] == "user"
    assert "id" in body
    assert "password" not in body and "hashed_password" not in body


async def test_signup_without_optional_names(client):
    resp = await signup(client)
    assert resp.status_code == 201
    assert resp.json()["first_name"] is None


async def test_signup_generates_verification_code(client, db_session):
    await signup(client)
    codes = (await db_session.execute(select(VerificationCode))).scalars().all()
    assert len(codes) == 1
    assert codes[0].is_used is False


async def test_signup_duplicate_email_conflicts(client):
    await signup(client)
    resp = await signup(client)
    assert resp.status_code == 409


async def test_signup_invalid_email(client):
    resp = await signup(client, email="not-an-email")
    assert resp.status_code == 422


async def test_signup_short_password(client):
    resp = await signup(client, password="short")
    assert resp.status_code == 422


async def test_signup_missing_password(client):
    resp = await client.post(f"{API}/auth/signup", json={"email": "x@example.com"})
    assert resp.status_code == 422


# ----------------------------- login -----------------------------


async def test_login_success_returns_token_pair(client):
    await signup(client)
    resp = await client.post(
        f"{API}/auth/login", json={"email": "user@example.com", "password": TEST_PASSWORD}
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["access_token"] and body["refresh_token"]
    assert body["token_type"] == "bearer"


async def test_login_access_token_carries_role(client):
    await signup(client)
    token = (
        await client.post(
            f"{API}/auth/login", json={"email": "user@example.com", "password": TEST_PASSWORD}
        )
    ).json()["access_token"]
    payload = decode_token(token)
    assert payload["role"] == "user"
    assert payload["type"] == TokenType.ACCESS.value


async def test_login_wrong_password(client):
    await signup(client)
    resp = await client.post(
        f"{API}/auth/login", json={"email": "user@example.com", "password": "wrong-password"}
    )
    assert resp.status_code == 401


async def test_login_unknown_email(client):
    resp = await client.post(
        f"{API}/auth/login", json={"email": "ghost@example.com", "password": TEST_PASSWORD}
    )
    assert resp.status_code == 401


#  refresh 


async def test_refresh_success(client):
    await signup(client)
    tokens = (
        await client.post(
            f"{API}/auth/login", json={"email": "user@example.com", "password": TEST_PASSWORD}
        )
    ).json()
    resp = await client.post(f"{API}/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert resp.status_code == 200
    assert resp.json()["access_token"]


async def test_refresh_rejects_access_token(client):
    await signup(client)
    tokens = (
        await client.post(
            f"{API}/auth/login", json={"email": "user@example.com", "password": TEST_PASSWORD}
        )
    ).json()
    resp = await client.post(f"{API}/auth/refresh", json={"refresh_token": tokens["access_token"]})
    assert resp.status_code == 401


async def test_refresh_garbage_token(client):
    resp = await client.post(f"{API}/auth/refresh", json={"refresh_token": "not.a.jwt"})
    assert resp.status_code == 401


async def test_refresh_for_deleted_user(client, db_session):
    from app.modules.users.models import User

    await signup(client)
    tokens = (
        await client.post(
            f"{API}/auth/login", json={"email": "user@example.com", "password": TEST_PASSWORD}
        )
    ).json()
    user = (
        await db_session.execute(select(User).where(User.email == "user@example.com"))
    ).scalar_one()
    await db_session.delete(user)
    await db_session.commit()

    resp = await client.post(f"{API}/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert resp.status_code == 401
