"""Authentication business logic: signup, login, refresh, verify."""
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import (
    JWTError,
    TokenType,
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.modules.auth.schemas import TokenPair
from app.modules.users.models import User
from app.modules.users.repository import UserRepository
from app.modules.users.schemas import UserCreate
from app.modules.verification.service import VerificationService


class AuthError(Exception):
    """Raised for authentication failures; mapped to HTTP errors in the router."""


class AuthService:
    """Coordinates the user repository, verification and token issuing."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.users = UserRepository(session)
        self.verification = VerificationService(session)

    async def signup(self, data: UserCreate) -> User:
        """Register a new (unverified) user and issue a verification code."""
        if await self.users.get_by_email(data.email):
            raise AuthError("A user with this email already exists.")

        user = User(
            email=data.email,
            hashed_password=hash_password(data.password),
            first_name=data.first_name,
            last_name=data.last_name,
        )
        user = await self.users.add(user)
        await self.verification.issue_code(user)
        await self.session.commit()
        await self.session.refresh(user)
        return user

    async def login(self, email: str, password: str) -> TokenPair:
        """Authenticate credentials and return a token pair."""
        user = await self.users.get_by_email(email)
        if user is None or not verify_password(password, user.hashed_password):
            raise AuthError("Invalid email or password.")
        return self._issue_tokens(user)

    async def refresh(self, refresh_token: str) -> TokenPair:
        """Issue a new token pair from a valid refresh token."""
        try:
            payload = decode_token(refresh_token)
        except JWTError as exc:
            raise AuthError("Invalid or expired refresh token.") from exc

        if payload.get("type") != TokenType.REFRESH.value:
            raise AuthError("Provided token is not a refresh token.")

        user = await self.users.get_by_id(int(payload["sub"]))
        if user is None:
            raise AuthError("User no longer exists.")
        return self._issue_tokens(user)

    async def verify(self, email: str, code: str) -> bool:
        """Confirm a verification code for the given email."""
        user = await self.users.get_by_email(email)
        if user is None:
            raise AuthError("User not found.")
        ok = await self.verification.confirm(user, code)
        await self.session.commit()
        return ok

    def _issue_tokens(self, user: User) -> TokenPair:
        subject = str(user.id)
        return TokenPair(
            access_token=create_access_token(subject, user.role.value),
            refresh_token=create_refresh_token(subject, user.role.value),
        )
