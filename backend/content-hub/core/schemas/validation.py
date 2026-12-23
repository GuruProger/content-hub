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


def _is_xml_10_char(char: str) -> bool:
    """Return True when ``char`` is allowed in an XML 1.0 document."""
    code = ord(char)
    return (
        code in (0x9, 0xA, 0xD)
        or 0x20 <= code <= 0xD7FF
        or 0xE000 <= code <= 0xFFFD
        or 0x10000 <= code <= 0x10FFFF
    )


def contains_invalid_xml_char(value: str) -> bool:
    """Return True when ``value`` contains characters forbidden by XML 1.0.

    XML 1.0 forbids C0 control characters except tab (U+0009), line feed
    (U+000A), and carriage return (U+000D), as well as U+FFFE, U+FFFF, and
    UTF-16 surrogate code points.
    """
    return any(not _is_xml_10_char(char) for char in value)


def sanitize_xml_text(value: str) -> str:
    """Remove characters that cannot be represented in XML 1.0."""
    if not contains_invalid_xml_char(value):
        return value
    return "".join(char for char in value if _is_xml_10_char(char))


def validate_xml_text(value: str, field_name: str = "Text") -> str:
    """Reject XML-invalid characters in text (raises ``ValueError``)."""
    if contains_invalid_xml_char(value):
        raise ValueError(
            f"{field_name} contains characters that are invalid in XML"
        )
    return value


def contains_nul_byte(value: str) -> bool:
    """Return True when ``value`` contains a NUL (U+0000) character."""
    return "\x00" in value


def validate_no_nul(value: str, field_name: str = "Value") -> str:
    """Reject strings containing a NUL byte (raises ``ValueError``)."""
    if contains_nul_byte(value):
        raise ValueError(f"{field_name} must not contain NUL bytes")
    return value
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
