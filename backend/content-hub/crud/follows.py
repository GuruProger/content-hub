from dataclasses import dataclass
from typing import Any, Literal, cast

from fastapi import HTTPException, status
from sqlalchemy import CursorResult, delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from core.models import Article, Follow, User
from core.models.user import AccountStatus
from core.schemas.user import WriterSummarySchema
from utils.db_errors import get_sqlstate

FollowDirection = Literal["following", "followers"]


@dataclass(frozen=True)
class FollowCounts:
    """Follow counters and viewer relationship for a user."""

    followers_count: int = 0
    following_count: int = 0
    is_following: bool = False


async def follow_user(
    session: AsyncSession,
    *,
    follower_id: int,
    following_id: int,
) -> Follow:
    """Create a follow link; reject self-follows, inactive targets and duplicates."""
    if follower_id == following_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot follow yourself",
        )
    target = await session.get(User, following_id)
    if target is None or target.status != AccountStatus.ACTIVE:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    follow = Follow(follower_id=follower_id, following_id=following_id)
    session.add(follow)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        if get_sqlstate(exc) == "23505":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Already following",
            )
        raise
    await session.refresh(follow)
    return follow


async def unfollow_user(
    session: AsyncSession,
    *,
    follower_id: int,
    following_id: int,
) -> None:
    """Delete a follow link; missing links raise 404."""
    result = await session.execute(
        delete(Follow).where(
            Follow.follower_id == follower_id,
            Follow.following_id == following_id,
        )
    )
    deleted_rows = cast(CursorResult[Any], result).rowcount
    await session.commit()
    if deleted_rows == 0:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Follow not found")


async def get_follow_counts(
    session: AsyncSession,
    user_ids: list[int],
    viewer_id: int | None = None,
) -> dict[int, FollowCounts]:
    """Return active follower/following counts and viewer relationship per user id."""
    ids = list(dict.fromkeys(user_ids))
    if not ids:
        return {}

    follower_counts_result = await session.execute(
        select(Follow.following_id, func.count(Follow.id))
        .join(User, User.id == Follow.follower_id)
        .where(Follow.following_id.in_(ids), User.status == AccountStatus.ACTIVE)
        .group_by(Follow.following_id)
    )
    follower_counts = {key: count for key, count in follower_counts_result.all()}

    following_counts_result = await session.execute(
        select(Follow.follower_id, func.count(Follow.id))
        .join(User, User.id == Follow.following_id)
        .where(Follow.follower_id.in_(ids), User.status == AccountStatus.ACTIVE)
        .group_by(Follow.follower_id)
    )
    following_counts = {key: count for key, count in following_counts_result.all()}

    following_set: set[int] = set()
    if viewer_id is not None:
        viewer_result = await session.execute(
            select(Follow.following_id).where(
                Follow.follower_id == viewer_id,
                Follow.following_id.in_(ids),
            )
        )
        following_set = {row[0] for row in viewer_result.all()}

    return {
        user_id: FollowCounts(
            followers_count=int(follower_counts.get(user_id, 0)),
            following_count=int(following_counts.get(user_id, 0)),
            is_following=user_id in following_set,
        )
        for user_id in ids
    }


async def get_relation_page(
    session: AsyncSession,
    *,
    owner_id: int,
    direction: FollowDirection,
    viewer_id: int | None = None,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[WriterSummarySchema], int]:
    """Return a page of active users in ``owner_id``'s following or followers list."""
    if direction == "following":
        link_owner = Follow.follower_id
        link_target = Follow.following_id
    else:
        link_owner = Follow.following_id
        link_target = Follow.follower_id

    base = (
        select(Follow.id)
        .join(User, User.id == link_target)
        .where(link_owner == owner_id, User.status == AccountStatus.ACTIVE)
    )
    total = int(
        (await session.execute(select(func.count()).select_from(base.subquery()))).scalar_one()
    )

    published_count = (
        select(func.count(Article.id))
        .where(Article.user_id == User.id, Article.is_published.is_(True))
        .correlate(User)
        .scalar_subquery()
    )
    stmt = (
        select(
            User.id,
            User.username,
            User.bio,
            User.created_at,
            published_count.label("published_article_count"),
        )
        .join(Follow, link_target == User.id)
        .where(link_owner == owner_id, User.status == AccountStatus.ACTIVE)
        .order_by(Follow.created_at.desc(), Follow.id.desc())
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
