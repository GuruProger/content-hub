from datetime import datetime

from pydantic import BaseModel, ConfigDict, field_validator


class BookmarkBase(BaseModel):
    article_id: int
    user_id: int


class BookmarkCreate(BookmarkBase):
    model_config = ConfigDict(strict=True)


class BookmarkOut(BookmarkBase):
    created_at: datetime

    @field_validator("created_at", mode="before")
    @classmethod
    def remove_timezone(cls, value):
        if value.tzinfo is not None:
            return value.replace(tzinfo=None)
        return value

    model_config = ConfigDict(from_attributes=True)
