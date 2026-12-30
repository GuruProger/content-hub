from fastapi import HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.models import User
from utils.image_utils import (
    ALLOWED_IMAGE_CONTENT_TYPES,
    ALLOWED_IMAGE_FORMATS,
    process_image,
)

ALLOWED_AVATAR_CONTENT_TYPES = ALLOWED_IMAGE_CONTENT_TYPES
ALLOWED_AVATAR_FORMATS = ALLOWED_IMAGE_FORMATS


async def get_user_by_id(
    session: AsyncSession,
    user_id: int,
    *,
    for_update: bool = False,
) -> User:
    if for_update:
        result = await session.execute(select(User).where(User.id == user_id).with_for_update())
        user = result.scalar_one_or_none()
    else:
        user = await session.get(User, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    return user


async def process_avatar(
    avatar: UploadFile | None,
    max_size_mb: int = 5,
    max_dimensions: tuple[int, int] = (2000, 2000),
) -> bytes | None:
    """Validate and re-encode an uploaded avatar image."""
    return await process_image(
        avatar,
        field="avatar",
        label="Avatar",
        max_size_mb=max_size_mb,
        max_dimensions=max_dimensions,
    )
