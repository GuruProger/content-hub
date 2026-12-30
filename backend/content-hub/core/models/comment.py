from typing import TYPE_CHECKING, List

from sqlalchemy import ForeignKey, Index, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base
from .mixins.timestamp_mixin import TimestampMixin

if TYPE_CHECKING:
    from .article import Article
    from .like_comment import LikeComment
    from .user import User


class Comment(Base, TimestampMixin):
    __table_args__ = (
        Index("ix_comment_article_id_created_at", "article_id", "created_at"),
        Index("ix_comment_user_id_created_at", "user_id", "created_at"),
        Index("ix_comment_parent_id_created_at", "parent_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    article_id: Mapped[int] = mapped_column(
        ForeignKey("article.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"), nullable=False)
    parent_id: Mapped[int | None] = mapped_column(
        ForeignKey("comment.id", ondelete="CASCADE"), nullable=True
    )

    article: Mapped["Article"] = relationship("Article", back_populates="comments")
    user: Mapped["User"] = relationship("User", back_populates="comments")
    like_comments: Mapped[List["LikeComment"]] = relationship(
        "LikeComment",
        back_populates="comment",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    @property
    def author(self) -> "User":
        return self.user

    def __repr__(self) -> str:
        return (
            f"<Comment(id={self.id}, article_id={self.article_id}, "
            f"user_id={self.user_id}, created_at='{self.created_at}')>"
        )
