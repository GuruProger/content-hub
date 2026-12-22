import base64

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.auth_utils import hash_password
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

    Returns:
        User: The updated user object with avatar presence flag.

    Note:
        Password updates trigger automatic hashing before storage.
        Avatar updates completely replace any existing avatar.
    """
    user = await get_user_by_id(session, user_id)
    update_data = user_update.model_dump(exclude_unset=True)
    password_changed = False

    if "password" in update_data and update_data["password"]:
        update_data["password"] = hash_password(update_data["password"])
        password_changed = True

    if avatar:
        update_data["avatar"] = await process_avatar(avatar)

    for field, value in update_data.items():
        if value is not None:
            setattr(user, field, value)

    if password_changed:
        user.token_version += 1

    await session.commit()
    await session.refresh(user)
    return user


@user_error_handler
async def delete_user(session: AsyncSession, user_id: int) -> None:
    """Soft-delete a user, anonymizing their unique identity fields."""
    user = await get_user_by_id(session, user_id)
    if user.status == AccountStatus.DELETED:
        return
    user.status = AccountStatus.DELETED
    user.username = f"deleted_{user.id}"
    user.email = f"deleted_{user.id}@deleted.invalid"
    user.token_version += 1
    await session.commit()


@user_error_handler
async def update_user_status(
    session: AsyncSession,
    user_id: int,
    new_status: AccountStatus,
    actor_id: int,
) -> User:
    """Change a user's status with admin safety checks."""
    user = await get_user_by_id(session, user_id)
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
        user.token_version += 1
    await session.commit()
    await session.refresh(user)
    return user
