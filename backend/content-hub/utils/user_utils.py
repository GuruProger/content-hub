from io import BytesIO

from fastapi import HTTPException, UploadFile, status
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from core.models import User

ALLOWED_AVATAR_CONTENT_TYPES = {
    "image/jpeg",
    "image/jpg",
    "image/png",
    "image/webp",
    "image/gif",
}
ALLOWED_AVATAR_FORMATS = {"JPEG", "PNG", "WEBP", "GIF"}


async def get_user_by_id(
    session: AsyncSession,
    user_id: int,
    *,
    for_update: bool = False,
) -> User:
    if for_update:
        result = await session.execute(
            select(User).where(User.id == user_id).with_for_update()
        )
        user = result.scalar_one_or_none()
    else:
        user = await session.get(User, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    return user


def _save_avatar(
    output: Image.Image,
    target_format: str,
) -> bytes:
    buffer = BytesIO()
    if target_format == "JPEG":
        output.save(buffer, format="JPEG", quality=85, optimize=True)
    else:
        output.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()


def _process_avatar_sync(
    upload_file: UploadFile,
    max_size_mb: int,
    max_dimensions: tuple[int, int],
) -> bytes:
    """Validate and re-encode an avatar image synchronously (threadpool)."""
    file = upload_file.file
    file.seek(0, 2)
    file_size = file.tell()
    file.seek(0)

    max_size_bytes = max_size_mb * 1024 * 1024
    if file_size > max_size_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail={
                "loc": "avatar",
                "msg": f"File size exceeds maximum allowed {max_size_mb}MB",
            },
        )

    image_data = file.read()

    try:
        with Image.open(BytesIO(image_data)) as img:
            image_format = (img.format or "").upper()
            if image_format not in ALLOWED_AVATAR_FORMATS:
                raise HTTPException(
                    status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                    detail={
                        "loc": "avatar",
                        "msg": "Unsupported image format",
                    },
                )

            width, height = img.size
            max_width, max_height = max_dimensions
            if width > max_width or height > max_height:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={
                        "loc": "avatar",
                        "msg": (
                            "Image dimensions exceed maximum allowed "
                            f"{max_width}x{max_height}"
                        ),
                    },
                )

            img.load()
            img = ImageOps.exif_transpose(img)
            has_alpha = img.mode in ("RGBA", "LA") or (
                img.mode == "P" and "transparency" in img.info
            )
            if has_alpha:
                output = img.convert("RGBA")
                target_format = "PNG"
            else:
                output = img.convert("RGB")
                target_format = "JPEG" if image_format == "JPEG" else "PNG"

        encoded = _save_avatar(output, target_format)
        if len(encoded) > max_size_bytes:
            if has_alpha:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Avatar file is too large",
                )
            encoded = _save_avatar(output, "JPEG")
            if len(encoded) > max_size_bytes:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Avatar file is too large",
                )
        return encoded

    except HTTPException:
        raise
    except Image.DecompressionBombError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"loc": "avatar", "msg": "Image dimensions are too large"},
        )
    except (UnidentifiedImageError, OSError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail={"loc": "avatar", "msg": "Uploaded file is not a valid image"},
        )


async def process_avatar(
    avatar: UploadFile | None,
    max_size_mb: int = 5,
    max_dimensions: tuple[int, int] = (2000, 2000),
) -> bytes | None:
    if not avatar:
        return None

    try:
        content_type = (avatar.content_type or "").lower()
        if not content_type.startswith("image/"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"loc": "avatar", "msg": "File must be an image"},
            )
        if content_type not in ALLOWED_AVATAR_CONTENT_TYPES:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail={"loc": "avatar", "msg": "Unsupported image format"},
            )

        return await run_in_threadpool(
            _process_avatar_sync, avatar, max_size_mb, max_dimensions
        )
    finally:
        await avatar.close()
