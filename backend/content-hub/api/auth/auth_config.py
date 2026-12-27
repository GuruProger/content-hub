import hashlib
import logging
from datetime import timedelta
from functools import lru_cache
from secrets import token_urlsafe
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer, OAuth2PasswordRequestForm
from fastapi.security.utils import get_authorization_scheme_param
from jwt.exceptions import InvalidTokenError
from pydantic import ValidationError
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool
from starlette.requests import HTTPConnection

from api.auth import auth_utils as auth_utils
from api.auth.schemas import (
    AuthSessionOut,
    RefreshTokenRequest,
    Token,
    UserCreateInput,
    UserLoginInput,
)
from core.config import settings
from core.models.auth_session import AuthSession
from core.models.db_helper import db_helper
from core.models.mixins.timestamp_mixin import utc_now
from core.models.user import AccountStatus, User
from core.rate_limit import client_ip, enforce_rate_limit
from core.schemas.pagination import Page

session_getter = db_helper.session_getter

USER_AGENT_MAX_LENGTH = 255
auth_logger = logging.getLogger("content_hub.auth")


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
    sid = payload.get("sid")
    if sid is not None:
        if not isinstance(sid, int) or isinstance(sid, bool):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token",
            )
        auth_session = await session.get(AuthSession, sid)
        if (
            auth_session is None
            or auth_session.user_id != user.id
            or auth_session.revoked_at is not None
        ):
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


def _hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _normalize_user_agent(request: Request) -> str | None:
    raw = request.headers.get("user-agent")
    if raw is None:
        return None
    agent = raw.strip()
    if not agent:
        return None
    return agent[:USER_AGENT_MAX_LENGTH]


def _invalid_refresh_token() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid refresh token",
    )


def _build_session_token_pair(user: User, *, session_id: int) -> tuple[Token, str]:
    access_token = auth_utils.encode_jwt(
        {
            "sub": str(user.id),
            "username": user.username,
            "email": user.email,
            "ver": user.token_version,
            "sid": session_id,
        },
        expire_minutes=settings.access_token_expire_minutes,
        token_type="access",
    )
    refresh_token = auth_utils.encode_jwt(
        {
            "sub": str(user.id),
            "ver": user.token_version,
            "sid": session_id,
            "jti": token_urlsafe(24),
        },
        expire_timedelta=timedelta(days=settings.refresh_token_expire_days),
        token_type="refresh",
    )
    return (
        Token(
            access_token=access_token,
            refresh_token=refresh_token,
            token_type="Bearer",
            expires_in=settings.access_token_expire_minutes * 60,
        ),
        refresh_token,
    )


async def _issue_session_token_pair(
    session: AsyncSession,
    user: User,
    *,
    user_agent: str | None,
    commit: bool = True,
) -> Token:
    now = utc_now()
    auth_session = AuthSession(
        user_id=user.id,
        refresh_token_hash="",
        user_agent=user_agent,
        last_used_at=now,
        expires_at=now + timedelta(days=settings.refresh_token_expire_days),
    )
    session.add(auth_session)
    await session.flush()
    token, refresh_token = _build_session_token_pair(user, session_id=auth_session.id)
    auth_session.refresh_token_hash = _hash_refresh_token(refresh_token)
    if commit:
        await session.commit()
    return token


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
    return await _issue_session_token_pair(
        session,
        user,
        user_agent=_normalize_user_agent(request),
    )


@router.post("/refresh/", response_model=Token)
async def refresh_token_endpoint(
    token_in: RefreshTokenRequest,
    session: AsyncSession = Depends(session_getter),
) -> Token:
    try:
        payload = auth_utils.decode_jwt(token=token_in.refresh_token)
    except InvalidTokenError:
        raise _invalid_refresh_token()
    if payload.get("type") != "refresh":
        raise _invalid_refresh_token()
    user_id = _get_user_id_from_payload(payload, "Invalid refresh token")
    result = await session.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user or user.status != AccountStatus.ACTIVE:
        raise _invalid_refresh_token()
    if payload.get("ver") != user.token_version:
        raise _invalid_refresh_token()

    sid = payload.get("sid")
    if not isinstance(sid, int) or isinstance(sid, bool):
        raise _invalid_refresh_token()
    now = utc_now()
    session_result = await session.execute(
        select(AuthSession)
        .where(AuthSession.id == sid, AuthSession.user_id == user.id)
        .with_for_update()
    )
    auth_session = session_result.scalar_one_or_none()
    if (
        auth_session is None
        or auth_session.revoked_at is not None
        or auth_session.expires_at <= now
    ):
        raise _invalid_refresh_token()

    if auth_session.refresh_token_hash != _hash_refresh_token(token_in.refresh_token):
        auth_session.revoked_at = now
        await session.commit()
        auth_logger.warning(
            "Refresh token reuse detected for user_id=%s session_id=%s",
            user.id,
            auth_session.id,
        )
        raise _invalid_refresh_token()

    new_token, new_refresh_token = _build_session_token_pair(user, session_id=auth_session.id)
    auth_session.refresh_token_hash = _hash_refresh_token(new_refresh_token)
    auth_session.last_used_at = now
    auth_session.expires_at = now + timedelta(days=settings.refresh_token_expire_days)
    await session.commit()
    return new_token


@router.get("/sessions/", response_model=Page[AuthSessionOut])
async def list_sessions_endpoint(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    payload: dict[str, Any] = Depends(get_token_payload),
    current_user: User = Depends(get_current_auth_user),
    session: AsyncSession = Depends(session_getter),
) -> Page[AuthSessionOut]:
    now = utc_now()
    filters = (
        AuthSession.user_id == current_user.id,
        AuthSession.revoked_at.is_(None),
        AuthSession.expires_at > now,
    )
    total = await session.scalar(select(func.count(AuthSession.id)).where(*filters)) or 0
    result = await session.execute(
        select(AuthSession)
        .where(*filters)
        .order_by(AuthSession.created_at.desc(), AuthSession.id.desc())
        .limit(limit)
        .offset(offset)
    )
    current_sid = payload.get("sid")
    items = [
        AuthSessionOut(
            id=auth_session.id,
            user_agent=auth_session.user_agent,
            created_at=auth_session.created_at,
            last_used_at=auth_session.last_used_at,
            expires_at=auth_session.expires_at,
            is_current=isinstance(current_sid, int)
            and not isinstance(current_sid, bool)
            and auth_session.id == current_sid,
        )
        for auth_session in result.scalars().all()
    ]
    return Page[AuthSessionOut](
        items=items,
        total=total,
        limit=limit,
        offset=offset,
    )


@router.delete("/sessions/{session_id:int}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_session_endpoint(
    session_id: int,
    current_user: User = Depends(get_current_auth_user),
    session: AsyncSession = Depends(session_getter),
) -> None:
    now = utc_now()
    result = await session.execute(
        select(AuthSession)
        .where(AuthSession.id == session_id, AuthSession.user_id == current_user.id)
        .with_for_update()
    )
    auth_session = result.scalar_one_or_none()
    if (
        auth_session is None
        or auth_session.revoked_at is not None
        or auth_session.expires_at <= now
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )
    auth_session.revoked_at = now
    await session.commit()
    return None


@router.post("/logout/", status_code=status.HTTP_204_NO_CONTENT)
async def logout_endpoint(
    current_user: User = Depends(get_current_auth_user),
    session: AsyncSession = Depends(session_getter),
) -> None:
    """Revoke all currently issued access and refresh tokens for the user."""
    now = utc_now()
    await session.execute(
        update(User).where(User.id == current_user.id).values(token_version=User.token_version + 1)
    )
    await session.execute(
        update(AuthSession)
        .where(
            AuthSession.user_id == current_user.id,
            AuthSession.revoked_at.is_(None),
        )
        .values(revoked_at=now)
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
        await session.flush()
        token = await _issue_session_token_pair(
            session,
            new_user,
            user_agent=_normalize_user_agent(request),
            commit=False,
        )
        await session.commit()
        return token
    except IntegrityError:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username or email already exists.",
        )
