from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.auth_config import (
    get_current_auth_user,
    get_current_auth_user_optional,
)
from core.models import User, db_helper
from core.models.user import AccountStatus
from core.schemas.follow import FollowOutSchema
from core.schemas.pagination import Page
from core.schemas.user import WriterSummarySchema
from crud import follows as follows_crud
from crud.notifications import notify_followed

router = APIRouter(tags=["Follows"])


async def _require_visible_user(session: AsyncSession, user_id: int) -> User:
    user = await session.get(User, user_id)
    if user is None or user.status == AccountStatus.DELETED:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return user


@router.post(
    "/{user_id:int}",
    response_model=FollowOutSchema,
    status_code=status.HTTP_201_CREATED,
)
async def follow_user_endpoint(
    user_id: int,
    session: AsyncSession = Depends(db_helper.session_getter),
    current_user: User = Depends(get_current_auth_user),
) -> FollowOutSchema:
    """Follow an active user."""
    follow = await follows_crud.follow_user(
        session,
        follower_id=current_user.id,
        following_id=user_id,
    )
    await notify_followed(session, actor_id=current_user.id, following_id=user_id)
    return FollowOutSchema.model_validate(follow)


@router.delete("/{user_id:int}", status_code=status.HTTP_204_NO_CONTENT)
async def unfollow_user_endpoint(
    user_id: int,
    session: AsyncSession = Depends(db_helper.session_getter),
    current_user: User = Depends(get_current_auth_user),
) -> None:
    """Unfollow a user."""
    await follows_crud.unfollow_user(
        session,
        follower_id=current_user.id,
        following_id=user_id,
    )
    return None


@router.get("/following/", response_model=Page[WriterSummarySchema])
async def list_my_following_endpoint(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=1_000_000),
    session: AsyncSession = Depends(db_helper.session_getter),
    current_user: User = Depends(get_current_auth_user),
) -> Page[WriterSummarySchema]:
    """Return the current user's followed writers, newest follow first."""
    items, total = await follows_crud.get_relation_page(
        session,
        owner_id=current_user.id,
        direction="following",
        viewer_id=current_user.id,
        limit=limit,
        offset=offset,
    )
    return Page[WriterSummarySchema](items=items, total=total, limit=limit, offset=offset)


@router.get("/followers/", response_model=Page[WriterSummarySchema])
async def list_my_followers_endpoint(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=1_000_000),
    session: AsyncSession = Depends(db_helper.session_getter),
    current_user: User = Depends(get_current_auth_user),
) -> Page[WriterSummarySchema]:
    """Return the current user's followers, newest follow first."""
    items, total = await follows_crud.get_relation_page(
        session,
        owner_id=current_user.id,
        direction="followers",
        viewer_id=current_user.id,
        limit=limit,
        offset=offset,
    )
    return Page[WriterSummarySchema](items=items, total=total, limit=limit, offset=offset)


@router.get("/user/{user_id:int}/following/", response_model=Page[WriterSummarySchema])
async def list_user_following_endpoint(
    user_id: int,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=1_000_000),
    session: AsyncSession = Depends(db_helper.session_getter),
    current_user: User | None = Depends(get_current_auth_user_optional),
) -> Page[WriterSummarySchema]:
    """Return writers followed by the given user."""
    await _require_visible_user(session, user_id)
    items, total = await follows_crud.get_relation_page(
        session,
        owner_id=user_id,
        direction="following",
        viewer_id=current_user.id if current_user else None,
        limit=limit,
        offset=offset,
    )
    return Page[WriterSummarySchema](items=items, total=total, limit=limit, offset=offset)


@router.get("/user/{user_id:int}/followers/", response_model=Page[WriterSummarySchema])
async def list_user_followers_endpoint(
    user_id: int,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=1_000_000),
    session: AsyncSession = Depends(db_helper.session_getter),
    current_user: User | None = Depends(get_current_auth_user_optional),
) -> Page[WriterSummarySchema]:
    """Return followers of the given user."""
    await _require_visible_user(session, user_id)
    items, total = await follows_crud.get_relation_page(
        session,
        owner_id=user_id,
        direction="followers",
        viewer_id=current_user.id if current_user else None,
        limit=limit,
        offset=offset,
    )
    return Page[WriterSummarySchema](items=items, total=total, limit=limit, offset=offset)
