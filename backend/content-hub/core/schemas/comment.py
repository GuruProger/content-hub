from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from core.schemas.common import AuthorBriefSchema
from core.schemas.validation import (
    COMMENT_CONTENT_MAX_LENGTH,
    COMMENT_CONTENT_MIN_LENGTH,
)


class CommentCreate(BaseModel):
    model_config = ConfigDict(strict=True)
    content: str = Field(
        ...,
        min_length=COMMENT_CONTENT_MIN_LENGTH,
        max_length=COMMENT_CONTENT_MAX_LENGTH,
    )
    article_id: int
    user_id: int
    parent_id: int | None = None


class CommentUpdate(BaseModel):
    content: str = Field(
        ...,
        min_length=COMMENT_CONTENT_MIN_LENGTH,
        max_length=COMMENT_CONTENT_MAX_LENGTH,
    )


class CommentOut(BaseModel):
    id: int
    content: str
    article_id: int
    article_title: str = ""
    user_id: int
    author: AuthorBriefSchema
    parent_id: int | None = None
    reply_count: int = 0
    replies: list["CommentOut"] = Field(default_factory=list)
    created_at: datetime
    like_count: int = 0
    is_liked: bool = False

    class Config:
        from_attributes = True


CommentOut.model_rebuild()
