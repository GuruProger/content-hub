from typing import Sequence

from fastapi import HTTPException, status
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from core.models import Article, Comment, Notification, NotificationType, User
from core.models.mixins.timestamp_mixin import utc_now
from core.models.user import AccountStatus
from core.schemas.common import AuthorBriefSchema
from core.schemas.notification import NotificationOutSchema

COMMENT_EXCERPT_LENGTH = 160


def _excerpt(text: str | None) -> str | None:
    if text is None:
        return None
    normalized = " ".join(text.split())
    if len(normalized) <= COMMENT_EXCERPT_LENGTH:
        return normalized
    return normalized[: COMMENT_EXCERPT_LENGTH - 1].rstrip() + "…"


def _serialize(notification: Notification) -> NotificationOutSchema:
    return NotificationOutSchema(
        id=notification.id,
        type=notification.type,
        actor=AuthorBriefSchema(
            id=notification.actor.id,
            username=notification.actor.username,
        ),
        article_id=notification.article_id,
        article_title=notification.article.title if notification.article else None,
        comment_id=notification.comment_id,
        comment_excerpt=_excerpt(notification.comment.content) if notification.comment else None,
        created_at=notification.created_at,
        read_at=notification.read_at,
    )


async def _recipient_is_active(session: AsyncSession, user_id: int) -> bool:
    recipient = await session.get(User, user_id)
    return recipient is not None and recipient.status == AccountStatus.ACTIVE


async def create_notification(
    session: AsyncSession,
    *,
    recipient_id: int,
    actor_id: int,
    type: NotificationType,
    article_id: int | None = None,
    comment_id: int | None = None,
) -> Notification | None:
    """Create a deduplicated notification, skipping self-actions and inactive recipients."""
    if recipient_id == actor_id:
        return None
    if not await _recipient_is_active(session, recipient_id):
        return None

    existing_stmt = select(Notification.id).where(
        Notification.user_id == recipient_id,
        Notification.actor_id == actor_id,
        Notification.type == type,
        Notification.article_id == article_id
        if article_id is not None
        else Notification.article_id.is_(None),
        Notification.comment_id == comment_id
        if comment_id is not None
        else Notification.comment_id.is_(None),
    )
    if (await session.execute(existing_stmt)).first() is not None:
        return None

    notification = Notification(
        user_id=recipient_id,
        actor_id=actor_id,
        type=type,
        article_id=article_id,
        comment_id=comment_id,
    )
    session.add(notification)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        return None
    await session.refresh(notification)
    return notification


async def notify_comment_created(
    session: AsyncSession,
    *,
    comment_id: int,
    article_id: int,
    actor_id: int,
    parent_comment_id: int | None = None,
) -> Notification | None:
    """Notify an article or parent-comment author about a new comment/reply."""
    if parent_comment_id is not None:
        parent = await session.get(Comment, parent_comment_id)
        if parent is None:
            return None
        reply_notification = await create_notification(
            session,
            recipient_id=parent.user_id,
            actor_id=actor_id,
            type=NotificationType.REPLY,
            article_id=article_id,
            comment_id=comment_id,
        )
        article = await session.get(Article, article_id)
        article_notification = None
        if article is not None and article.user_id != parent.user_id:
            article_notification = await create_notification(
                session,
                recipient_id=article.user_id,
                actor_id=actor_id,
                type=NotificationType.COMMENT,
                article_id=article_id,
                comment_id=comment_id,
            )
        return reply_notification or article_notification
    article = await session.get(Article, article_id)
    if article is None:
        return None
    return await create_notification(
        session,
        recipient_id=article.user_id,
        actor_id=actor_id,
        type=NotificationType.COMMENT,
        article_id=article_id,
        comment_id=comment_id,
    )


async def notify_article_liked(
    session: AsyncSession,
    *,
    article_id: int,
    actor_id: int,
) -> Notification | None:
    article = await session.get(Article, article_id)
    if article is None:
        return None
    return await create_notification(
        session,
        recipient_id=article.user_id,
        actor_id=actor_id,
        type=NotificationType.LIKE_ARTICLE,
        article_id=article_id,
    )


async def notify_comment_liked(
    session: AsyncSession,
    *,
    comment_id: int,
    actor_id: int,
) -> Notification | None:
    comment = await session.get(Comment, comment_id)
    if comment is None:
        return None
    return await create_notification(
        session,
        recipient_id=comment.user_id,
        actor_id=actor_id,
        type=NotificationType.LIKE_COMMENT,
        article_id=comment.article_id,
        comment_id=comment_id,
    )


async def notify_followed(
    session: AsyncSession,
    *,
    actor_id: int,
    following_id: int,
) -> Notification | None:
    return await create_notification(
        session,
        recipient_id=following_id,
        actor_id=actor_id,
        type=NotificationType.FOLLOW,
    )


def _visible_notifications_query(user_id: int, *, unread_only: bool = False):
    stmt = (
        select(Notification)
        .join(User, Notification.actor_id == User.id)
        .where(
            Notification.user_id == user_id,
            User.status == AccountStatus.ACTIVE,
        )
    )
    if unread_only:
        stmt = stmt.where(Notification.read_at.is_(None))
    return stmt


async def list_notifications(
    session: AsyncSession,
    *,
    user_id: int,
    limit: int = 20,
    offset: int = 0,
    unread_only: bool = False,
) -> tuple[list[NotificationOutSchema], int]:
    base = _visible_notifications_query(user_id, unread_only=unread_only)
    total = int(
        (await session.execute(select(func.count()).select_from(base.subquery()))).scalar_one()
    )
    stmt = (
        base.options(
            selectinload(Notification.actor),
            selectinload(Notification.article),
            selectinload(Notification.comment),
        )
        .order_by(Notification.created_at.desc(), Notification.id.desc())
        .limit(limit)
        .offset(offset)
    )
    notifications: Sequence[Notification] = (await session.execute(stmt)).scalars().all()
    return [_serialize(notification) for notification in notifications], total


async def count_unread(session: AsyncSession, *, user_id: int) -> int:
    stmt = (
        select(func.count(Notification.id))
        .join(User, Notification.actor_id == User.id)
        .where(
            Notification.user_id == user_id,
            Notification.read_at.is_(None),
            User.status == AccountStatus.ACTIVE,
        )
    )
    return int((await session.execute(stmt)).scalar_one())


async def mark_read(
    session: AsyncSession,
    *,
    notification_id: int,
    user_id: int,
) -> NotificationOutSchema:
    notification = (
        await session.execute(
            select(Notification)
            .where(Notification.id == notification_id, Notification.user_id == user_id)
            .options(
                selectinload(Notification.actor),
                selectinload(Notification.article),
                selectinload(Notification.comment),
            )
        )
    ).scalar_one_or_none()
    if notification is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notification not found",
        )
    if notification.read_at is None:
        notification.read_at = utc_now()
        await session.commit()
        await session.refresh(notification)
    return _serialize(notification)


async def mark_all_read(session: AsyncSession, *, user_id: int) -> int:
    result = await session.execute(
        update(Notification)
        .where(Notification.user_id == user_id, Notification.read_at.is_(None))
        .values(read_at=utc_now())
    )
    await session.commit()
    return int(getattr(result, "rowcount", 0) or 0)
