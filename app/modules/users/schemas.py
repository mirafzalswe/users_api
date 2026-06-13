"""Pydantic schemas for the users module."""
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.modules.users.models import UserRole


class UserBase(BaseModel):
    """Shared user attributes."""

    email: EmailStr
    first_name: str | None = Field(default=None, max_length=100)
    last_name: str | None = Field(default=None, max_length=100)


class UserCreate(UserBase):
    """Payload for creating a user during signup."""

    password: str = Field(min_length=8, max_length=128)


class UserUpdate(BaseModel):
    """Partial update payload for a user (PATCH)."""

    first_name: str | None = Field(default=None, max_length=100)
    last_name: str | None = Field(default=None, max_length=100)
    password: str | None = Field(default=None, min_length=8, max_length=128)
    # Admin-only fields, enforced in the router.
    role: UserRole | None = None
    is_verified: bool | None = None


class UserRead(UserBase):
    """Public representation of a user."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    role: UserRole
    is_verified: bool
    created_at: datetime
    updated_at: datetime
