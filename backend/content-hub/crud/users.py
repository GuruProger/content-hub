import base64
from secrets import token_urlsafe

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from api.auth.auth_utils import hash_password, validate_password
from core.models import User
from core.models.user import AccountStatus
from core.schemas.user import (
    UserPublicSchema,
    UserUpdateSchema,
)
from utils.decorators import user_error_handler
from utils.user_utils import get_user_by_id, process_avatar


def serialize_user(user: User, *, avatar_as_bool: bool = False) -> UserPublicSchema:
    """Serialize a user without mutating the ORM instance."""
    avatar = user.avatar
    if isinstance(avatar, (bytes, bytearray)):
        avatar = bool(avatar) if avatar_as_bool else base64.b64encode(avatar).decode("utf-8")
    elif avatar is not None:
        avatar = bool(avatar) if avatar_as_bool else avatar

    return UserPublicSchema(
        id=user.id,
        username=user.username,
        bio=user.bio,
        created_at=user.created_at,
        rating=user.rating,
        avatar=avatar,
    )


@user_error_handler
async def get_user(session: AsyncSession, user_id: int) -> User:
    """
    Retrieves a user by their unique identifier without mutating the ORM
    instance. Avatar encoding is done by ``serialize_user`` at the response
    boundary.
    """
    return await get_user_by_id(session, user_id)


@user_error_handler
async def update_user(
    session: AsyncSession,
    user_id: int,
    user_update: UserUpdateSchema,
    avatar: UploadFile | None = None,
    current_password: str | None = None,
) -> User:
    """
    Updates an existing user's profile information with partial updates.

    This function supports flexible profile updates including:
    - Partial field updates (only changed fields)
    - Optional password change with automatic hashing
    - Optional avatar replacement
    - Atomic transaction handling

    Args:
        session: Async database session for operations.
        user_id: Unique identifier of the target user.
        user_update: Validated update data (partial fields supported).
        avatar: Optional new avatar file to replace existing (default None).
        current_password: Password used to confirm email/password changes.

    Returns:
        User: The updated user object with avatar presence flag.

    Note:
        Password updates trigger automatic hashing before storage.
        Avatar updates completely replace any existing avatar.
        Email and password changes require the current password.
    """
    user = await get_user_by_id(session, user_id)
    update_data = user_update.model_dump(exclude_unset=True)
    password_changed = False

    requires_current_password = any(
        update_data.get(field) is not None for field in ("email", "password")
    )
    if requires_current_password:
        password_valid = bool(current_password) and await run_in_threadpool(
            validate_password,
            password=current_password,
            hashed_password=user.password,
        )
        if not password_valid:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid current password",
            )

    if update_data.get("password"):
        update_data["password"] = await run_in_threadpool(
            hash_password, update_data["password"]
        )
        password_changed = True

    if avatar:
        update_data["avatar"] = await process_avatar(avatar)

    for field, value in update_data.items():
        if value is not None:
            setattr(user, field, value)

    if password_changed:
        await session.execute(
            update(User)
            .where(User.id == user.id)
            .values(token_version=User.token_version + 1)
        )

    await session.commit()
    await session.refresh(user)
    return user


async def _apply_soft_delete(
    session: AsyncSession,
    user: User,
    username: str,
) -> None:
    await session.execute(
        update(User)
        .where(User.id == user.id)
        .values(
            status=AccountStatus.DELETED,
            username=username,
            email=f"deleted_{user.id}@deleted.invalid",
            bio=None,
            avatar=None,
            rating=0,
            token_version=User.token_version + 1,
        )
    )


@user_error_handler
async def delete_user(session: AsyncSession, user_id: int) -> None:
    """Soft-delete a user, anonymizing and clearing their profile fields."""
    user = await get_user_by_id(session, user_id, for_update=True)
    if user.status == AccountStatus.DELETED:
        return

    base_username = f"deleted_{user.id}"
    username = base_username
    existing = await session.execute(
        select(User.id).where(User.username == username, User.id != user.id)
    )
    if existing.scalar_one_or_none() is not None:
        username = f"{base_username}_{token_urlsafe(8)}"

    await _apply_soft_delete(session, user, username)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        user = await get_user_by_id(session, user_id, for_update=True)
        if user.status == AccountStatus.DELETED:
            return
        fallback_username = f"{base_username}_{token_urlsafe(8)}"
        await _apply_soft_delete(session, user, fallback_username)
        await session.commit()


@user_error_handler
async def update_user_status(
    session: AsyncSession,
    user_id: int,
    new_status: AccountStatus,
    actor_id: int,
) -> User:
    """Change a user's status with admin safety checks."""
    user = await get_user_by_id(session, user_id, for_update=True)
    if user.status == AccountStatus.DELETED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot change status of deleted user",
        )
    if user.id == actor_id and new_status == AccountStatus.BANNED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot ban yourself",
        )
    previous_status = user.status
    user.status = new_status
    if new_status != previous_status:
        await session.execute(
            update(User)
            .where(User.id == user.id)
            .values(token_version=User.token_version + 1)
        )
    await session.commit()
    await session.refresh(user)
    return user
