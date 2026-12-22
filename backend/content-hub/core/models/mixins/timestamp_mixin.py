from datetime import datetime, timezone

from sqlalchemy import DateTime, text
from sqlalchemy.orm import Mapped, declared_attr, mapped_column

UTC_NOW_SQL = "timezone('UTC', now())"


def utc_now() -> datetime:
    """Return current naive UTC datetime (database stores timestamp without tz)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class TimestampMixin:
    """
    Mixin that adds created_at and optionally updated_at timestamp columns.

    created_at: Automatically set when object is created
    updated_at: Optionally updated when object is modified (only if include_updated_at = True)

    Child classes can enable updated_at tracking by setting include_updated_at = True
    """

    include_updated_at = False

    created_at: Mapped[datetime] = mapped_column(
        default=utc_now,
        server_default=text(UTC_NOW_SQL),
        nullable=False,
    )

    @declared_attr
    def updated_at(cls) -> Mapped[datetime]:
        # To include, specify include_updated_at = True in the child class
        if hasattr(cls, "include_updated_at") and cls.include_updated_at:
            return mapped_column(
                DateTime,
                default=utc_now,
                server_default=text(UTC_NOW_SQL),
                onupdate=utc_now,
                nullable=False,
            )
        return None  # pyright: ignore[reportReturnType]
