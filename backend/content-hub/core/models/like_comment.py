from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base
from .mixins.timestamp_mixin import TimestampMixin

if TYPE_CHECKING:
    from .comment import Comment
    from .user import User


class LikeComment(Base, TimestampMixin):
    __table_args__ = (
        Index("ix_like_comment_comment_id_created_at", "comment_id", "created_at"),
        Index("ix_like_comment_user_id_created_at", "user_id", "created_at"),
    )

    comment_id: Mapped[int] = mapped_column(
        ForeignKey("comment.id", ondelete="CASCADE"),
        primary_key=True,
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    )
    comment: Mapped["Comment"] = relationship("Comment", back_populates="like_comments")
    user: Mapped["User"] = relationship("User", back_populates="like_comments")

    def __repr__(self) -> str:
        return (
            f"<LikeComment(comment_id={self.comment_id}, user_id={self.user_id}, "
            f"created_at='{self.created_at}')>"
        )
