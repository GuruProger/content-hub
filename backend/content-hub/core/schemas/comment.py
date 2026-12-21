from datetime import datetime

from pydantic import BaseModel, ConfigDict

from core.schemas.common import AuthorBriefSchema


class CommentCreate(BaseModel):
    model_config = ConfigDict(strict=True)
    content: str
    article_id: int
    user_id: int


class CommentUpdate(BaseModel):
    content: str


class CommentOut(BaseModel):
    id: int
    content: str
    article_id: int
    user_id: int
    author: AuthorBriefSchema
    created_at: datetime
    like_count: int = 0
    is_liked: bool = False

    class Config:
        from_attributes = True
