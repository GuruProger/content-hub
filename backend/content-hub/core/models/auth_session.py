from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base
from .mixins.id_mixin import IDMixin
from .mixins.timestamp_mixin import UTC_NOW_SQL, TimestampMixin, utc_now

if TYPE_CHECKING:
    from .user import User


class AuthSession(IDMixin, TimestampMixin, Base):
    """Per-device authentication session bound to a rotating refresh token.

    Only the sha256 hash of the current refresh token is stored; rotation
    replaces the hash and reuse of an older token revokes the session.
    """

    user_id: Mapped[int] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), nullable=False, index=True
    )
    refresh_token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    user_agent: Mapped[str | None] = mapped_column(String(255), nullable=True)
    last_used_at: Mapped[datetime] = mapped_column(
        default=utc_now,
        server_default=text(UTC_NOW_SQL),
        nullable=False,
    )
    expires_at: Mapped[datetime] = mapped_column(nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(nullable=True)

    user: Mapped["User"] = relationship("User", back_populates="sessions")

    def __repr__(self) -> str:
        return (
            f"<AuthSession(id={self.id}, user_id={self.user_id}, "
            f"created_at='{self.created_at}', revoked_at='{self.revoked_at}')>"
        )
