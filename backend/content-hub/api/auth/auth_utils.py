import os
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

import bcrypt
import jwt

from core.config import settings

BACKEND_DIR = Path(__file__).resolve().parent.parent.parent


def _resolve_key_path(env_var: str, fallback: Path) -> Path:
    raw_path = os.environ.get(env_var)
    if raw_path:
        path = Path(raw_path).expanduser()
        if not path.is_absolute():
            path = BACKEND_DIR / path
        return path
    return fallback


def _get_private_key_path() -> Path:
    return _resolve_key_path(
        "JWT_PRIVATE_KEY_PATH", settings.auth_jwt.private_key_path
    )


def _get_public_key_path() -> Path:
    return _resolve_key_path(
        "JWT_PUBLIC_KEY_PATH", settings.auth_jwt.public_key_path
    )


@lru_cache
def _get_private_key() -> str:
    path = _get_private_key_path()
    try:
        return path.read_text()
    except OSError as exc:
        raise RuntimeError(
            f"JWT private key could not be read from {path}: {exc}"
        ) from exc


@lru_cache
def _get_public_key() -> str:
    path = _get_public_key_path()
    try:
        return path.read_text()
    except OSError as exc:
        raise RuntimeError(
            f"JWT public key could not be read from {path}: {exc}"
        ) from exc


def _validate_jwt_keys() -> None:
    """Fail fast when the configured JWT key files are missing or unreadable."""
    _get_private_key()
    _get_public_key()


_validate_jwt_keys()


def encode_jwt(
    payload: dict,
    private_key: str | None = None,
    algorithm: str | None = None,
    expire_minutes: int | None = None,
    expire_timedelta: timedelta | None = None,
    token_type: str | None = "access",
) -> str:
    if private_key is None:
        private_key = _get_private_key()
    if algorithm is None:
        algorithm = settings.auth_jwt.algorithm
    if expire_minutes is None:
        expire_minutes = settings.access_token_expire_minutes
    to_encode = payload.copy()
    if token_type is not None:
        to_encode["type"] = token_type
    now = datetime.now(timezone.utc)
    if expire_timedelta:
        expire = now + expire_timedelta
    else:
        expire = now + timedelta(minutes=expire_minutes)
    to_encode.update(
        exp=expire,
        iat=now,
    )
    return jwt.encode(
        to_encode,
        private_key,
        algorithm=algorithm
    )


def decode_jwt(
    token: str | bytes,
    public_key: str | None = None,
    algorithm: str | None = None,
) -> dict:
    if public_key is None:
        public_key = _get_public_key()
    if algorithm is None:
        algorithm = settings.auth_jwt.algorithm
    return jwt.decode(
        token,
        public_key,
        algorithms=[algorithm],
        options={"require": ["exp", "iat"]},
    )


def hash_password(
    password: str,
) -> bytes:
    salt = bcrypt.gensalt()
    pwd_bytes: bytes = password.encode()
    return bcrypt.hashpw(pwd_bytes, salt)


def validate_password(
    password: str,
    hashed_password: bytes,
) -> bool:
    return bcrypt.checkpw(
        password=password.encode(),
        hashed_password=hashed_password,
    )
