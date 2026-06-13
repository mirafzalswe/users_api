"""Pytest fixtures: in-memory SQLite DB and an async HTTP client."""
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.database import Base, get_db
from app.core.security import hash_password
from app.main import app
from app.modules.users.models import User, UserRole

# Test settings.
TEST_PASSWORD = "password123"
API = "/api/v1"


@pytest_asyncio.fixture
async def db_session():
    """Provide a fresh in-memory SQLite database per test (with FK enforcement)."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)

    # SQLite disables foreign keys by default; enable so ON DELETE CASCADE works,
    # matching PostgreSQL behaviour in production.
    @event.listens_for(engine.sync_engine, "connect")
    def _fk_pragma(dbapi_conn, _):
        dbapi_conn.execute("PRAGMA foreign_keys=ON")

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as session:
        yield session

    await engine.dispose()


@pytest_asyncio.fixture
async def client(db_session):
    """HTTP client with the DB dependency overridden to the test session."""

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()


#  helpers 


async def make_user(
    db_session,
    email: str,
    *,
    role: UserRole = UserRole.USER,
    password: str = TEST_PASSWORD,
    is_verified: bool = True,
    created_at=None,
) -> User:
    """Insert a user directly into the test database."""
    user = User(
        email=email,
        hashed_password=hash_password(password),
        role=role,
        is_verified=is_verified,
    )
    if created_at is not None:
        user.created_at = created_at
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


async def login(client, email: str, password: str = TEST_PASSWORD) -> dict:
    """Log in and return the token-pair JSON."""
    resp = await client.post(f"{API}/auth/login", json={"email": email, "password": password})
    return resp.json()


async def access_token(client, email: str, password: str = TEST_PASSWORD) -> str:
    return (await login(client, email, password))["access_token"]


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}
