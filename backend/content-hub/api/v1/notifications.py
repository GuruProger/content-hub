from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.auth_config import get_current_auth_user
from core.models import User, db_helper
from core.schemas.notification import (
    NotificationOutSchema,
    ReadAllResultSchema,
    UnreadCountSchema,
)
from core.schemas.pagination import Page
from crud import notifications as notifications_crud

router = APIRouter(tags=["Notifications"])


@router.get("/", response_model=Page[NotificationOutSchema])
async def list_notifications_endpoint(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=1_000_000),
    unread: bool = Query(default=False, description="Return unread notifications only"),
    session: AsyncSession = Depends(db_helper.session_getter),
    current_user: User = Depends(get_current_auth_user),
) -> Page[NotificationOutSchema]:
    """Return the authenticated user's notifications, newest first."""
    items, total = await notifications_crud.list_notifications(
        session,
        user_id=current_user.id,
        limit=limit,
        offset=offset,
        unread_only=unread,
    )
    return Page[NotificationOutSchema](items=items, total=total, limit=limit, offset=offset)


@router.get("/unread-count", response_model=UnreadCountSchema)
async def unread_count_endpoint(
    session: AsyncSession = Depends(db_helper.session_getter),
    current_user: User = Depends(get_current_auth_user),
) -> UnreadCountSchema:
    count = await notifications_crud.count_unread(session, user_id=current_user.id)
    return UnreadCountSchema(count=count)


@router.post("/read-all", response_model=ReadAllResultSchema)
async def read_all_endpoint(
    session: AsyncSession = Depends(db_helper.session_getter),
    current_user: User = Depends(get_current_auth_user),
) -> ReadAllResultSchema:
    updated = await notifications_crud.mark_all_read(session, user_id=current_user.id)
    return ReadAllResultSchema(updated=updated)


@router.patch("/{notification_id:int}/read", response_model=NotificationOutSchema)
async def mark_read_endpoint(
    notification_id: int,
    session: AsyncSession = Depends(db_helper.session_getter),
    current_user: User = Depends(get_current_auth_user),
) -> NotificationOutSchema:
    return await notifications_crud.mark_read(
        session,
        notification_id=notification_id,
        user_id=current_user.id,
    )
