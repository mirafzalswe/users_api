"""User management endpoints."""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import hash_password
from app.modules.auth.dependencies import get_current_user, require_admin
from app.modules.users.models import User, UserRole
from app.modules.users.repository import UserRepository
from app.modules.users.schemas import UserRead, UserUpdate

router = APIRouter(tags=["users"])


@router.get(
    "/me",
    response_model=UserRead,
    summary="Get the current user",
    description="Return the profile of the currently authenticated user.",
)
async def read_me(current_user: User = Depends(get_current_user)) -> UserRead:
    return UserRead.model_validate(current_user)


@router.get(
    "/users",
    response_model=list[UserRead],
    summary="List users (admin only)",
    description="Return a paginated list of all users. Requires administrator privileges.",
)
async def list_users(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    _: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> list[UserRead]:
    users = await UserRepository(db).list(skip=skip, limit=limit)
    return [UserRead.model_validate(u) for u in users]


@router.get(
    "/users/{user_id}",
    response_model=UserRead,
    summary="Get a user by ID (admin only)",
    description="Fetch a single user by their identifier. Requires administrator privileges.",
)
async def get_user(
    user_id: int, _: User = Depends(require_admin), db: AsyncSession = Depends(get_db)
) -> UserRead:
    user = await UserRepository(db).get_by_id(user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    return UserRead.model_validate(user)


@router.patch(
    "/users/{user_id}",
    response_model=UserRead,
    summary="Update a user (partial)",
    description="Partially update a user. A user may edit their own profile; admins may edit "
    "anyone and may change role/verification status.",
)
async def update_user(
    user_id: int,
    data: UserUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserRead:
    is_admin = current_user.role == UserRole.ADMIN
    if not is_admin and current_user.id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="You can only update your own profile."
        )

    repo = UserRepository(db)
    user = await repo.get_by_id(user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    payload = data.model_dump(exclude_unset=True)

    # Privileged fields are reserved for admins.
    if not is_admin:
        payload.pop("role", None)
        payload.pop("is_verified", None)

    if "password" in payload:
        user.hashed_password = hash_password(payload.pop("password"))

    for field, value in payload.items():
        setattr(user, field, value)

    await db.commit()
    await db.refresh(user)
    return UserRead.model_validate(user)


@router.delete(
    "/users/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a user (admin only)",
    description="Permanently delete a user by ID. Requires administrator privileges.",
)
async def delete_user(
    user_id: int, _: User = Depends(require_admin), db: AsyncSession = Depends(get_db)
) -> None:
    repo = UserRepository(db)
    user = await repo.get_by_id(user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    await repo.delete(user)
    await db.commit()
