from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base
from .mixins.timestamp_mixin import TimestampMixin

if TYPE_CHECKING:
    from .article import Article
    from .user import User


class Bookmark(Base, TimestampMixin):
    """Saved article (bookmark) belonging to a single user.

    Composite primary key ``(article_id, user_id)`` guarantees a user can
    bookmark an article at most once. Both foreign keys cascade on delete so
    removing an article or a user removes its bookmarks as well.
    """

    __table_args__ = (
        Index("ix_bookmark_user_id_created_at", "user_id", "created_at"),
        Index("ix_bookmark_article_id", "article_id"),
    )

    article_id: Mapped[int] = mapped_column(
        ForeignKey("article.id", ondelete="CASCADE"),
        primary_key=True,
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"),
        primary_key=True,
    )
    article: Mapped["Article"] = relationship("Article", back_populates="bookmarks")
    user: Mapped["User"] = relationship("User", back_populates="bookmarks")

    def __repr__(self) -> str:
        return (
            f"<Bookmark(article_id={self.article_id}, user_id={self.user_id}, "
            f"created_at='{self.created_at}')>"
        )
