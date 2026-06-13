"""FastAPI application entry point."""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core.config import settings
from app.modules.auth.router import router as auth_router
from app.modules.users.router import router as users_router

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Schema is managed by Alembic; here we just seed the admin if configured.
    await _bootstrap_admin()
    yield


async def _bootstrap_admin() -> None:
    """Create the admin from env vars if it doesn't exist yet."""
    if not (settings.FIRST_ADMIN_EMAIL and settings.FIRST_ADMIN_PASSWORD):
        return

    from app.core.database import AsyncSessionLocal
    from app.core.security import hash_password
    from app.modules.users.models import User, UserRole
    from app.modules.users.repository import UserRepository

    async with AsyncSessionLocal() as session:
        repo = UserRepository(session)
        if await repo.get_by_email(settings.FIRST_ADMIN_EMAIL):
            return
        admin = User(
            email=settings.FIRST_ADMIN_EMAIL,
            hashed_password=hash_password(settings.FIRST_ADMIN_PASSWORD),
            role=UserRole.ADMIN,
            is_verified=True,
        )
        await repo.add(admin)
        await session.commit()
        logging.getLogger("app").info("Bootstrap admin created: %s", settings.FIRST_ADMIN_EMAIL)


app = FastAPI(
    title=settings.PROJECT_NAME,
    description="User management API: registration, JWT auth, verification and roles.",
    version="1.0.0",
    lifespan=lifespan,
)

app.include_router(auth_router, prefix=settings.API_V1_PREFIX)
app.include_router(users_router, prefix=settings.API_V1_PREFIX)


@app.get("/health", tags=["system"], summary="Health check")
async def health() -> dict[str, str]:
    return {"status": "ok"}
