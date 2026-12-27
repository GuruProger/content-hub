from datetime import datetime

from pydantic import BaseModel, ConfigDict

from core.schemas.validation import Email, Password, Username


class UserCreateInput(BaseModel):
    model_config = ConfigDict(strict=True)
    username: Username
    password: Password
    email: Email


class UserLoginInput(BaseModel):
    model_config = ConfigDict(strict=True)
    username: Username
    password: Password


class Token(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "Bearer"
    expires_in: int


class RefreshTokenRequest(BaseModel):
    refresh_token: str


class AuthSessionOut(BaseModel):
    id: int
    user_agent: str | None
    created_at: datetime
    last_used_at: datetime
    expires_at: datetime
    is_current: bool
