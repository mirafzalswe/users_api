"""Pydantic schemas for the auth module."""
from pydantic import BaseModel, EmailStr, Field


class LoginRequest(BaseModel):
    """Credentials for the login endpoint."""

    email: EmailStr
    password: str


class TokenPair(BaseModel):
    """Access + refresh token pair returned on login/refresh."""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class RefreshRequest(BaseModel):
    """Payload for refreshing an access token."""

    refresh_token: str


class VerifyRequest(BaseModel):
    """Payload for confirming a verification code."""

    email: EmailStr
    code: str = Field(min_length=1, max_length=64)


class MessageResponse(BaseModel):
    """Generic message response."""

    message: str
