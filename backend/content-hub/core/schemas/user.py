from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from core.models.user import AccountStatus
from core.schemas.validation import (
    BIO_MAX_LENGTH,
    Email,
    Password,
    Username,
)


class UserUpdateSchema(BaseModel):
    """Schema for updating user information. All fields are optional."""

    username: Username | None = Field(None)
    email: Email | None = Field(None)
    bio: str | None = Field(None, max_length=BIO_MAX_LENGTH)
    avatar: bytes | None = Field(default=None)
    password: Password | None = Field(None)


class UserStatusUpdateSchema(BaseModel):
    """Schema for changing a user's account status."""

    status: Literal["active", "banned"]


class UserStatusResponseSchema(BaseModel):
    """Minimal user representation returned after status changes."""

    id: int
    username: str
    status: AccountStatus


class UserPublicSchema(BaseModel):
    """Public user response schema (no email, admin flag or account status)."""

    id: int
    username: str
    bio: str | None = None
    created_at: datetime
    rating: int
    avatar: str | bool | None
    followers_count: int = 0
    following_count: int = 0
    is_following: bool = False

    class Config:
        from_attributes = True


class WriterSummarySchema(BaseModel):
    """Public writer directory entry with published story count."""

    id: int
    username: str
    bio: str | None = None
    created_at: datetime
    published_article_count: int = 0
    followers_count: int = 0
    is_following: bool = False


class AdminUserSchema(BaseModel):
    """Administrator view of a user account."""

    id: int
    username: str
    email: str
    is_admin: bool
    status: AccountStatus
    bio: str | None = None
    created_at: datetime
    rating: int

    class Config:
        from_attributes = True


class FollowOutSchema(BaseModel):
    """Follow relationship returned after follow/unfollow or in follow lists."""

    follower_id: int
    following_id: int
    created_at: datetime
