from datetime import datetime
from enum import Enum

from sqlalchemy import DateTime, ForeignKey, Index
from sqlalchemy import Enum as SQLEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base
from .mixins.timestamp_mixin import TimestampMixin


class NotificationType(Enum):
    COMMENT = "comment"
    REPLY = "reply"
    LIKE_ARTICLE = "like_article"
    LIKE_COMMENT = "like_comment"
    FOLLOW = "follow"


class Notification(Base, TimestampMixin):
    """In-app notification for a user triggered by another user's action."""

    __table_args__ = (
        Index("ix_notification_user_id_created_at", "user_id", "created_at"),
        Index("ix_notification_user_id_read_at", "user_id", "read_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"), nullable=False)
    actor_id: Mapped[int] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), nullable=False
    )
    type: Mapped[NotificationType] = mapped_column(
        SQLEnum(
            NotificationType,
            name="notification_type",
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
    )
    article_id: Mapped[int | None] = mapped_column(
        ForeignKey("article.id", ondelete="CASCADE"), nullable=True
    )
    comment_id: Mapped[int | None] = mapped_column(
        ForeignKey("comment.id", ondelete="CASCADE"), nullable=True
    )
    read_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    actor = relationship("User", foreign_keys=[actor_id])
    article = relationship("Article", foreign_keys=[article_id])
    comment = relationship("Comment", foreign_keys=[comment_id])

    def __repr__(self) -> str:
        return (
            f"<Notification(id={self.id}, user_id={self.user_id}, "
            f"actor_id={self.actor_id}, type='{self.type.value}')>"
        )
