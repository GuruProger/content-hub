from datetime import timedelta
from functools import lru_cache
from secrets import token_urlsafe
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer, OAuth2PasswordRequestForm
from fastapi.security.utils import get_authorization_scheme_param
from jwt.exceptions import InvalidTokenError
from pydantic import ValidationError
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool
from starlette.requests import HTTPConnection

from api.auth import auth_utils as auth_utils
from api.auth.schemas import (
    RefreshTokenRequest,
    Token,
    UserCreateInput,
    UserLoginInput,
)
from core.config import settings
from core.models.db_helper import db_helper
from core.models.user import AccountStatus, User
from core.rate_limit import client_ip, enforce_rate_limit

session_getter = db_helper.session_getter


def _get_user_id_from_payload(payload: dict[str, Any], detail: str) -> int:
    raw_user_id = payload.get("sub")
    if not isinstance(raw_user_id, (str, int)):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=detail,
        )
    try:
        return int(raw_user_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=detail,
        )


class _BearerAuth(HTTPBearer):
    """Bearer auth that reports a uniform 403 for missing or non-Bearer headers."""

    async def __call__(self, request: HTTPConnection) -> HTTPAuthorizationCredentials | None:
        authorization = request.headers.get("Authorization")
        scheme, credentials = get_authorization_scheme_param(authorization)
        if not (authorization and scheme and credentials):
            if self.auto_error:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Not authenticated",
                )
            return None
        if scheme.lower() != "bearer":
            if self.auto_error:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Not authenticated",
                )
            return None
        return HTTPAuthorizationCredentials(scheme=scheme, credentials=credentials)


security = _BearerAuth(auto_error=True)
security_optional = _BearerAuth(auto_error=False)

router = APIRouter(prefix="/jwt", tags=["JWT"])

DEV_USER_USERNAME = "dev"
DEV_USER_EMAIL = "dev-user@content-hub.local"


@lru_cache
def _get_dummy_password_hash() -> bytes:
    """Hash used to keep login timing uniform for unknown usernames."""
    return auth_utils.hash_password("content-hub-dummy-password")


def _require_active_dev_user(user: User) -> User:
    if user.status != AccountStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Disabled-auth dev user is not active",
        )
    return user


async def get_disabled_auth_user(
    session: AsyncSession = Depends(session_getter),
) -> User:
    """Resolve the dev user for DISABLE_AUTH mode, failing closed if inactive.

    A persisted ``dev`` row is returned only when ACTIVE; non-ACTIVE rows are
    never reactivated automatically and produce a 403 response.
    """
    result = await session.execute(select(User).where(User.username == DEV_USER_USERNAME))
    user = result.scalar_one_or_none()
    if user is not None:
        return _require_active_dev_user(user)

    user = User(
        username=DEV_USER_USERNAME,
        email=DEV_USER_EMAIL,
        password=await run_in_threadpool(auth_utils.hash_password, token_urlsafe(32)),
        status=AccountStatus.ACTIVE,
    )
    session.add(user)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        result = await session.execute(select(User).where(User.username == DEV_USER_USERNAME))
        user = result.scalar_one_or_none()
        if user is None:
            raise
        return _require_active_dev_user(user)
    await session.refresh(user)
    return user


async def validate_auth_user(
    user_login: UserLoginInput,
    session: AsyncSession = Depends(session_getter),
) -> User:
    result = await session.execute(
        select(User).where(User.username == user_login.username.lower())
    )
    user = result.scalar_one_or_none()

    if user is None:
        dummy_hash = await run_in_threadpool(_get_dummy_password_hash)
        await run_in_threadpool(
            auth_utils.validate_password,
            password=user_login.password,
            hashed_password=dummy_hash,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
        )
    password_valid = await run_in_threadpool(
        auth_utils.validate_password,
        password=user_login.password,
        hashed_password=user.password,
    )
    if not password_valid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
        )
    if user.status != AccountStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Inactive user",
        )
    return user


async def _decode_access_payload(token: str) -> dict:
    try:
        payload = auth_utils.decode_jwt(token=token)
    except InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token",
        )
    if payload.get("type") != "access":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token",
        )
    return payload


async def get_token_payload(credentials: HTTPAuthorizationCredentials = Depends(security)) -> dict:
    return await _decode_access_payload(credentials.credentials)


async def get_token_payload_optional(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(security_optional),
) -> dict | None:
    if credentials is None:
        # Absent Authorization header means anonymous, but a malformed or
        # non-Bearer Authorization header must be rejected rather than ignored.
        if request.headers.get("authorization") is not None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token",
            )
        return None
    return await _decode_access_payload(credentials.credentials)


async def _get_active_user_from_payload(
    payload: dict[str, Any],
    session: AsyncSession,
) -> User:
    user_id = _get_user_id_from_payload(payload, "Invalid token")

    result = await session.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token",
        )
    if user.status != AccountStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Inactive user",
        )
    if payload.get("ver") != user.token_version:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token",
        )
    return user


async def get_current_auth_user(
    payload: dict[str, Any] = Depends(get_token_payload),
    session: AsyncSession = Depends(session_getter),
) -> User:
    return await _get_active_user_from_payload(payload, session)


async def get_current_auth_user_for_delete(
    payload: dict[str, Any] = Depends(get_token_payload),
    session: AsyncSession = Depends(session_getter),
) -> User:
    """Resolve the owning user for DELETE, allowing an already revoked token
    whose user is soft-deleted so repeated deletion stays idempotent."""
    user_id = _get_user_id_from_payload(payload, "Invalid token")

    result = await session.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token",
        )

    version = payload.get("ver")
    if user.status == AccountStatus.ACTIVE and version == user.token_version:
        return user
    if (
        user.status == AccountStatus.DELETED
        and isinstance(version, int)
        and version + 1 == user.token_version
    ):
        return user
    if user.status != AccountStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Inactive user",
        )
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid token",
    )


async def get_current_auth_user_optional(
    payload: dict[str, Any] | None = Depends(get_token_payload_optional),
    session: AsyncSession = Depends(session_getter),
) -> User | None:
    if payload is None:
        return None
    return await _get_active_user_from_payload(payload, session)


async def get_current_admin_user(
    user: User | None = Depends(get_current_auth_user_optional),
) -> User:
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
        )
    if not user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required",
        )
    return user


def create_token_pair(user: User) -> Token:
    access_token = auth_utils.encode_jwt(
        {
            "sub": str(user.id),
            "username": user.username,
            "email": user.email,
            "ver": user.token_version,
        },
        expire_minutes=settings.access_token_expire_minutes,
        token_type="access",
    )
    refresh_token = auth_utils.encode_jwt(
        {"sub": str(user.id), "ver": user.token_version},
        expire_timedelta=timedelta(days=settings.refresh_token_expire_days),
        token_type="refresh",
    )
    return Token(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="Bearer",
        expires_in=settings.access_token_expire_minutes * 60,
    )


@router.post("/login/", response_model=Token)
async def auth_user_jwt(
    request: Request,
    form_data: OAuth2PasswordRequestForm = Depends(),
    session: AsyncSession = Depends(session_getter),
) -> Token:
    enforce_rate_limit(
        request,
        bucket="login",
        identity=client_ip(request),
        limit=settings.rate_limit_login_per_minute,
    )
    try:
        user_login = UserLoginInput(
            username=form_data.username,
            password=form_data.password,
        )
    except ValidationError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
        )
    user = await validate_auth_user(user_login, session)
    return create_token_pair(user)


@router.post("/refresh/", response_model=Token)
async def refresh_token_endpoint(
    token_in: RefreshTokenRequest,
    session: AsyncSession = Depends(session_getter),
) -> Token:
    try:
        payload = auth_utils.decode_jwt(token=token_in.refresh_token)
    except InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token",
        )
    if payload.get("type") != "refresh":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token",
        )
    user_id = _get_user_id_from_payload(payload, "Invalid refresh token")
    result = await session.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user or user.status != AccountStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token",
        )
    if payload.get("ver") != user.token_version:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token",
        )
    return create_token_pair(user)


@router.post("/logout/", status_code=status.HTTP_204_NO_CONTENT)
async def logout_endpoint(
    current_user: User = Depends(get_current_auth_user),
    session: AsyncSession = Depends(session_getter),
) -> None:
    """Revoke all currently issued access and refresh tokens for the user."""
    await session.execute(
        update(User).where(User.id == current_user.id).values(token_version=User.token_version + 1)
    )
    await session.commit()
    return None


@router.get("/users/me/")
async def auth_user_check_info(
    payload: dict[str, Any] = Depends(get_token_payload),
    user: User = Depends(get_current_auth_user),
):
    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "is_admin": user.is_admin,
        "logged_in_at": payload["iat"],
    }


@router.post(
    "/register/",
    response_model=Token,
    status_code=status.HTTP_201_CREATED,
)
async def register_user(
    request: Request,
    user_data: UserCreateInput,
    session: AsyncSession = Depends(session_getter),
) -> Token:
    enforce_rate_limit(
        request,
        bucket="register",
        identity=client_ip(request),
        limit=settings.rate_limit_register_per_minute,
    )
    try:
        hashed_password = await run_in_threadpool(auth_utils.hash_password, user_data.password)
        new_user = User(
            username=user_data.username.lower(),
            email=user_data.email.lower(),
            password=hashed_password,
        )
        session.add(new_user)
        await session.commit()
        await session.refresh(new_user)
        return create_token_pair(new_user)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username or email already exists.",
        )
