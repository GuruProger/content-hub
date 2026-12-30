from datetime import datetime

from pydantic import BaseModel

from core.models.notification import NotificationType
from core.schemas.common import AuthorBriefSchema


class NotificationOutSchema(BaseModel):
    """Notification payload rendered in the user's inbox."""

    id: int
    type: NotificationType
    actor: AuthorBriefSchema
    article_id: int | None = None
    article_title: str | None = None
    comment_id: int | None = None
    comment_excerpt: str | None = None
    created_at: datetime
    read_at: datetime | None = None


class UnreadCountSchema(BaseModel):
    count: int


class ReadAllResultSchema(BaseModel):
    updated: int


class NotificationCreateSchema(BaseModel):
    """API payload for creating a notification (admin/tooling)."""

    user_id: int
    actor_id: int
    type: NotificationType
    article_id: int | None = None
    comment_id: int | None = None
