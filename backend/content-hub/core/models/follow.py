from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, ForeignKey, Index, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base
from .mixins.timestamp_mixin import TimestampMixin

if TYPE_CHECKING:
    from .user import User


class Follow(Base, TimestampMixin):
    """Directed follow relationship between two users."""

    __table_args__ = (
        UniqueConstraint("follower_id", "following_id", name="uq_follow_follower_following"),
        CheckConstraint("follower_id <> following_id", name="ck_follow_not_self"),
        Index("ix_follow_follower_id_created_at", "follower_id", "created_at"),
        Index("ix_follow_following_id_created_at", "following_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    follower_id: Mapped[int] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), nullable=False
    )
    following_id: Mapped[int] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), nullable=False
    )

    follower: Mapped["User"] = relationship(
        "User",
        foreign_keys=[follower_id],
        back_populates="following_links",
    )
    following: Mapped["User"] = relationship(
        "User",
        foreign_keys=[following_id],
        back_populates="follower_links",
    )

    def __repr__(self) -> str:
        return (
            f"<Follow(id={self.id}, follower_id={self.follower_id}, "
            f"following_id={self.following_id})>"
        )
