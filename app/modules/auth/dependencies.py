"""Auth and authorization dependencies."""
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import JWTError, TokenType, decode_token
from app.core.database import get_db
from app.modules.users.models import User, UserRole
from app.modules.users.repository import UserRepository

# Bearer token pasted into Swagger's "Authorize" dialog after /auth/login.
bearer_scheme = HTTPBearer(auto_error=True)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Return the user behind a valid Bearer access token."""
    credentials_exc = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = decode_token(credentials.credentials)
    except JWTError:
        raise credentials_exc

    if payload.get("type") != TokenType.ACCESS.value:
        raise credentials_exc

    subject = payload.get("sub")
    try:
        user_id = int(subject)
    except (TypeError, ValueError):
        raise credentials_exc

    user = await UserRepository(db).get_by_id(user_id)
    if user is None:
        raise credentials_exc
    return user


async def get_current_verified_user(user: User = Depends(get_current_user)) -> User:
    """Require a verified user."""
    if not user.is_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Email verification required."
        )
    return user


async def require_admin(user: User = Depends(get_current_user)) -> User:
    """Require the admin role."""
    if user.role != UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Administrator privileges required."
        )
    return user
