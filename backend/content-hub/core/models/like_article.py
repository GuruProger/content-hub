from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base
from .mixins.timestamp_mixin import TimestampMixin

if TYPE_CHECKING:
    from .article import Article
    from .user import User


class LikeArticle(Base, TimestampMixin):
    """
    SQLAlchemy model representing a 'like' left by a user on an article.

    This model implements a many-to-many relationship between users and articles,
    where each like is uniquely identified by the combination of `user_id` and `article_id`.

    Attributes:
        article_id (int): Foreign key referencing the liked article.
        user_id (int): Foreign key referencing the user who liked the article.
        created_at (datetime): Timestamp of when the like was created (auto-generated).

    Relationships:
        article (Article): The article that was liked.
        user (User): The user who gave the like.

    Notes:
        - Composite primary key on (article_id, user_id) ensures a user can like
          an article only once.
        - Inherits from:
            - Base: SQLAlchemy declarative base.
            - TimestampMixin: Adds a `created_at` timestamp.

    Examples:
        new_like = Like(user_id=1, article_id=42)
    """

    __table_args__ = (
        Index("ix_like_article_article_id_created_at", "article_id", "created_at"),
        Index("ix_like_article_user_id_created_at", "user_id", "created_at"),
    )

    article_id: Mapped[int] = mapped_column(
        ForeignKey("article.id", ondelete="CASCADE"),
        primary_key=True,
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    )
    article: Mapped["Article"] = relationship("Article", back_populates="like_articles")
    user: Mapped["User"] = relationship("User", back_populates="like_articles")

    def __repr__(self) -> str:
        return (
            f"<LikeArticle(article_id={self.article_id}, user_id={self.user_id}, "
            f"created_at='{self.created_at}')>"
        )
