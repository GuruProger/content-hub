import re
from typing import Annotated

from pydantic import AfterValidator, EmailStr, Field, StringConstraints

USERNAME_MIN_LENGTH = 2
USERNAME_MAX_LENGTH = 50
PASSWORD_MIN_LENGTH = 8
PASSWORD_MAX_LENGTH = 30
PASSWORD_MAX_BYTES = 72
EMAIL_MAX_LENGTH = 50
BIO_MAX_LENGTH = 1000
ARTICLE_TITLE_MIN_LENGTH = 1
ARTICLE_TITLE_MAX_LENGTH = 255
ARTICLE_CONTENT_MIN_LENGTH = 1
ARTICLE_CONTENT_MAX_LENGTH = 100000
COMMENT_CONTENT_MIN_LENGTH = 1
COMMENT_CONTENT_MAX_LENGTH = 10000
TAG_MIN_LENGTH = 1
TAG_MAX_LENGTH = 50

USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+$")
RESERVED_USERNAMES = frozenset({"dev"})
RESERVED_USERNAME_PREFIXES = ("deleted_",)


def _normalize_username(value: str) -> str:
    if not USERNAME_PATTERN.fullmatch(value):
        raise ValueError(
            "Username may only contain letters, digits, '_', '.', '-'"
        )
    normalized = value.lower()
    if normalized in RESERVED_USERNAMES or normalized.startswith(
        RESERVED_USERNAME_PREFIXES
    ):
        raise ValueError("Username is reserved")
    return normalized


def _validate_password_bytes(value: str) -> str:
    if len(value.encode("utf-8")) > PASSWORD_MAX_BYTES:
        raise ValueError(
            f"Password must not exceed {PASSWORD_MAX_BYTES} UTF-8 bytes"
        )
    return value


def _normalize_email(value: str) -> str:
    return value.lower()


Username = Annotated[
    str,
    StringConstraints(
        min_length=USERNAME_MIN_LENGTH,
        max_length=USERNAME_MAX_LENGTH,
    ),
    AfterValidator(_normalize_username),
]
Password = Annotated[
    str,
    StringConstraints(
        min_length=PASSWORD_MIN_LENGTH,
        max_length=PASSWORD_MAX_LENGTH,
    ),
    AfterValidator(_validate_password_bytes),
]
Email = Annotated[
    EmailStr,
    Field(max_length=EMAIL_MAX_LENGTH),
    AfterValidator(_normalize_email),
]
