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


class UserBaseSchema(BaseModel):
    """Base schema for User, containing common fields."""

    username: Username
    email: Email
    bio: str | None = Field(None, max_length=BIO_MAX_LENGTH)


class UserCreateSchema(UserBaseSchema):
    """Schema for creating a new user."""

    avatar: bytes | None = Field(default=None)
    password: Password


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
    """Public user response schema (no email)."""

    id: int
    username: str
    bio: str | None = None
    created_at: datetime
    rating: int
    is_admin: bool
    avatar: str | bool | None
    status: AccountStatus

    class Config:
        from_attributes = True
