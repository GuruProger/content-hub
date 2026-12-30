import base64
from secrets import token_urlsafe

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import and_, func, or_, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from api.auth.auth_utils import hash_password, validate_password
from core.models import Article, AuthSession, User
from core.models.mixins.timestamp_mixin import utc_now
from core.models.user import AccountStatus
from core.schemas.user import (
    AdminUserSchema,
    UserPublicSchema,
    UserUpdateSchema,
    WriterSummarySchema,
)
from crud.follows import get_follow_counts
from utils.decorators import user_error_handler
from utils.user_utils import get_user_by_id, process_avatar


def serialize_user(
    user: User,
    *,
    avatar_as_bool: bool = False,
    followers_count: int = 0,
    following_count: int = 0,
    is_following: bool = False,
) -> UserPublicSchema:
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
        followers_count=followers_count,
        following_count=following_count,
        is_following=is_following,
    )


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


async def get_writers_page(
    session: AsyncSession,
    *,
    limit: int = 20,
    offset: int = 0,
    search: str | None = None,
    viewer_id: int | None = None,
) -> tuple[list[WriterSummarySchema], int]:
    """Return active writers ordered by published story count and username."""
    filters = [User.status == AccountStatus.ACTIVE]
    normalized = search.strip() if search else ""
    if normalized:
        pattern = f"%{_escape_like(normalized)}%"
        filters.append(
            or_(
                User.username.ilike(pattern, escape="\\"),
                User.bio.ilike(pattern, escape="\\"),
            )
        )

    total_stmt = select(func.count(User.id)).where(*filters)
    total = int((await session.execute(total_stmt)).scalar_one())

    published_count = func.count(Article.id)
    stmt = (
        select(
            User.id,
            User.username,
            User.bio,
            User.created_at,
            published_count.label("published_article_count"),
        )
        .outerjoin(
            Article,
            and_(Article.user_id == User.id, Article.is_published.is_(True)),
        )
        .where(*filters)
        .group_by(
            User.id,
            User.username,
            User.bio,
            User.created_at,
        )
        .order_by(
            published_count.desc(),
            User.username.collate("C").asc(),
            User.id.asc(),
        )
        .limit(limit)
        .offset(offset)
    )
    rows = (await session.execute(stmt)).all()
    counts = await get_follow_counts(session, [row.id for row in rows], viewer_id)
    items = [
        WriterSummarySchema(
            id=row.id,
            username=row.username,
            bio=row.bio,
            created_at=row.created_at,
            published_article_count=int(row.published_article_count or 0),
            followers_count=counts[row.id].followers_count,
            is_following=counts[row.id].is_following,
        )
        for row in rows
    ]
    return items, total


async def get_admin_users_page(
    session: AsyncSession,
    *,
    limit: int = 20,
    offset: int = 0,
    search: str | None = None,
    status: AccountStatus | None = None,
) -> tuple[list[AdminUserSchema], int]:
    """Return a page of accounts for administrator moderation."""
    filters = []
    normalized = search.strip() if search else ""
    if normalized:
        pattern = f"%{_escape_like(normalized)}%"
        filters.append(
            or_(
                User.username.ilike(pattern, escape="\\"),
                User.email.ilike(pattern, escape="\\"),
            )
        )
    if status is not None:
        filters.append(User.status == status)

    total_stmt = select(func.count(User.id)).where(*filters)
    total = int((await session.execute(total_stmt)).scalar_one())
    stmt = (
        select(User)
        .where(*filters)
        .order_by(User.created_at.desc(), User.id.desc())
        .limit(limit)
        .offset(offset)
    )
    rows = (await session.execute(stmt)).scalars().all()
    items = [
        AdminUserSchema(
            id=user.id,
            username=user.username,
            email=user.email,
            is_admin=user.is_admin,
            status=user.status,
            bio=user.bio,
            created_at=user.created_at,
            rating=user.rating,
        )
        for user in rows
    ]
    return items, total


async def get_active_user_ids(session: AsyncSession) -> list[int]:
    """Return ids of active users for the public sitemap, ordered by id."""
    result = await session.execute(
        select(User.id).where(User.status == AccountStatus.ACTIVE).order_by(User.id.asc())
    )
    return list(result.scalars().all())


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
    processed_avatar = await process_avatar(avatar) if avatar else None
    user = await get_user_by_id(session, user_id, for_update=True)
    if user.status != AccountStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No access.",
        )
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
        update_data["password"] = await run_in_threadpool(hash_password, update_data["password"])
        password_changed = True

    if processed_avatar is not None:
        update_data["avatar"] = processed_avatar

    for field, value in update_data.items():
        if value is not None:
            setattr(user, field, value)

    if password_changed:
        await session.execute(
            update(User).where(User.id == user.id).values(token_version=User.token_version + 1)
        )
        await _revoke_user_sessions(session, user.id)

    await session.commit()
    await session.refresh(user)
    return user


async def _revoke_user_sessions(session: AsyncSession, user_id: int) -> None:
    """Mark all active auth sessions of a user as revoked."""
    await session.execute(
        update(AuthSession)
        .where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=utc_now())
    )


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
    await _revoke_user_sessions(session, user.id)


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


USER_STATUS_ADVISORY_LOCK_KEY = 1_129_533_012


@user_error_handler
async def update_user_status(
    session: AsyncSession,
    user_id: int,
    new_status: AccountStatus,
    actor_id: int,
) -> User:
    """Change a user's status with admin safety checks."""
    await session.execute(
        text("SELECT pg_advisory_xact_lock(:lock_key)"),
        {"lock_key": USER_STATUS_ADVISORY_LOCK_KEY},
    )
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
    if (
        new_status != AccountStatus.ACTIVE
        and user.is_admin
        and user.status == AccountStatus.ACTIVE
    ):
        other_admins = await session.execute(
            select(func.count(User.id)).where(
                User.is_admin.is_(True),
                User.status == AccountStatus.ACTIVE,
                User.id != user.id,
            )
        )
        if int(other_admins.scalar_one()) == 0:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot remove the last active administrator",
            )
    previous_status = user.status
    user.status = new_status
    if new_status != previous_status:
        await session.execute(
            update(User).where(User.id == user.id).values(token_version=User.token_version + 1)
        )
        await _revoke_user_sessions(session, user.id)
    await session.commit()
    await session.refresh(user)
    return user
