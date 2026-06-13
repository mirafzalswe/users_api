"""Authentication and verification endpoints."""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.modules.auth.schemas import (
    LoginRequest,
    MessageResponse,
    RefreshRequest,
    TokenPair,
    VerifyRequest,
)
from app.modules.auth.service import AuthError, AuthService
from app.modules.users.schemas import UserCreate, UserRead

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/signup",
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user",
    description="Create a new account with a unique email. The user starts as unverified and "
    "receives a verification code (printed to the console in dev).",
)
async def signup(data: UserCreate, db: AsyncSession = Depends(get_db)) -> UserRead:
    try:
        user = await AuthService(db).signup(data)
    except AuthError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    return UserRead.model_validate(user)


@router.post(
    "/login",
    response_model=TokenPair,
    summary="Log in and obtain tokens",
    description="Authenticate with email and password and receive an access/refresh token pair.",
)
async def login(data: LoginRequest, db: AsyncSession = Depends(get_db)) -> TokenPair:
    try:
        return await AuthService(db).login(data.email, data.password)
    except AuthError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc))


@router.post(
    "/refresh",
    response_model=TokenPair,
    summary="Refresh the access token",
    description="Exchange a valid refresh token for a new access/refresh token pair.",
)
async def refresh(data: RefreshRequest, db: AsyncSession = Depends(get_db)) -> TokenPair:
    try:
        return await AuthService(db).refresh(data.refresh_token)
    except AuthError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc))


@router.post(
    "/verify",
    response_model=MessageResponse,
    summary="Confirm email/phone verification",
    description="Submit the verification code to mark the account as verified.",
)
async def verify(data: VerifyRequest, db: AsyncSession = Depends(get_db)) -> MessageResponse:
    try:
        ok = await AuthService(db).verify(data.email, data.code)
    except AuthError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    if not ok:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired verification code."
        )
    return MessageResponse(message="Account verified successfully.")
