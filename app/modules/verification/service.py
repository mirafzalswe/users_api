"""Verification code generation, delivery and confirmation."""
import logging
import secrets
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import formataddr

import aiosmtplib
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.modules.users.models import User
from app.modules.verification.models import VerificationCode

logger = logging.getLogger("app.verification")


class NotificationSender:
    """Interface for delivering verification codes."""

    async def send_code(self, user: User, code: str) -> None:  # pragma: no cover
        raise NotImplementedError


class ConsoleNotificationSender(NotificationSender):
    """Dev sender that just logs the code."""

    async def send_code(self, user: User, code: str) -> None:
        logger.info("Verification code for %s: %s", user.email, code)
        print(f"[DEV] Verification code for {user.email}: {code}")


class EmailNotificationSender(NotificationSender):
    """Sends the code over SMTP."""

    async def send_code(self, user: User, code: str) -> None:
        message = EmailMessage()
        message["From"] = formataddr((settings.PROJECT_NAME, settings.SMTP_FROM or settings.SMTP_USERNAME))
        message["To"] = user.email
        message["Subject"] = f"Your {settings.PROJECT_NAME} verification code: {code}"
        message.set_content(
            f"Hi,\n\n"
            f"Your verification code is: {code}\n"
            f"It expires in {settings.VERIFICATION_CODE_TTL_MINUTES} minutes.\n\n"
            f"If you didn't request this, you can ignore this email."
        )
        await aiosmtplib.send(
            message,
            hostname=settings.SMTP_HOST,
            port=settings.SMTP_PORT,
            username=settings.SMTP_USERNAME,
            password=settings.SMTP_PASSWORD,
            start_tls=settings.SMTP_USE_TLS,
        )
        logger.info("Verification email sent to %s", user.email)


def get_notification_sender() -> NotificationSender:
    """Email sender when SMTP is configured, console sender otherwise."""
    if settings.SMTP_HOST:
        return EmailNotificationSender()
    return ConsoleNotificationSender()


class VerificationService:
    """Issues and confirms verification codes."""

    def __init__(self, session: AsyncSession, sender: NotificationSender | None = None) -> None:
        self.session = session
        self.sender = sender or get_notification_sender()

    async def issue_code(self, user: User) -> VerificationCode:
        """Create, store and send a new code for the user."""
        code = f"{secrets.randbelow(1_000_000):06d}"
        expires_at = datetime.now(timezone.utc) + timedelta(
            minutes=settings.VERIFICATION_CODE_TTL_MINUTES
        )
        record = VerificationCode(user_id=user.id, code=code, expires_at=expires_at)
        self.session.add(record)
        await self.session.flush()
        await self.sender.send_code(user, code)
        return record

    async def confirm(self, user: User, code: str) -> bool:
        """Check the code and mark the user verified. False if it doesn't match."""
        if user.is_verified:
            return True

        now = datetime.now(timezone.utc)
        result = await self.session.execute(
            select(VerificationCode).where(
                VerificationCode.user_id == user.id,
                VerificationCode.code == code,
                VerificationCode.is_used.is_(False),
                VerificationCode.expires_at > now,
            )
        )
        record = result.scalar_one_or_none()
        if record is None:
            return False

        record.is_used = True
        user.is_verified = True
        await self.session.flush()
        return True
