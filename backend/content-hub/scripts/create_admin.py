"""Create an administrator account from the command line."""

import argparse
import asyncio
import getpass
import sys
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import TextIO

from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from api.auth.auth_utils import hash_password  # noqa: E402
from api.auth.schemas import UserCreateInput  # noqa: E402
from core.config import Settings  # noqa: E402
from core.models.db_helper import db_helper  # noqa: E402
from core.models.user import AccountStatus, User  # noqa: E402


class InvalidAdminDataError(ValueError):
    """Raised when administrator credentials do not pass registration rules."""


class AdminAlreadyExistsError(ValueError):
    """Raised when the username or email is already taken."""


class PasswordInputError(ValueError):
    """Raised when the administrator password cannot be read safely."""


def format_validation_error(exc: ValidationError) -> str:
    """Render only field locations and messages, never submitted input values."""
    parts = []
    for error in exc.errors(include_input=False, include_url=False):
        location = ".".join(str(part) for part in error["loc"]) or "data"
        parts.append(f"{location}: {error['msg']}")
    return "; ".join(parts) or "Invalid administrator data"


async def create_admin_user(
    session: AsyncSession,
    username: str,
    email: str,
    password: str,
) -> User:
    try:
        validated = UserCreateInput(
            username=username,
            email=email,
            password=password,
        )
    except ValidationError as exc:
        raise InvalidAdminDataError(format_validation_error(exc)) from None

    user = User(
        username=validated.username,
        email=validated.email,
        password=hash_password(validated.password),
        is_admin=True,
        status=AccountStatus.ACTIVE,
    )
    session.add(user)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise AdminAlreadyExistsError("Username or email already exists") from exc
    await session.refresh(user)
    return user


async def create_admin(username: str, email: str, password: str) -> User:
    async with db_helper.session_factory() as session:
        return await create_admin_user(session, username, email, password)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Create an active administrator account."
    )
    parser.add_argument("--username", required=True)
    parser.add_argument("--email", required=True)
    parser.add_argument(
        "--password-stdin",
        action="store_true",
        help="Read the password from the first line of standard input",
    )
    return parser


def _admin_password_from_settings(settings: Settings) -> str | None:
    secret = settings.admin_password
    if secret is None:
        return None
    value = secret.get_secret_value()
    if not value:
        raise PasswordInputError("ADMIN_PASSWORD is empty")
    return value


def resolve_password(
    *,
    password_stdin: bool,
    env: Mapping[str, str] | None = None,
    stdin: TextIO | None = None,
    prompt_fn: Callable[[str], str] | None = None,
    settings: Settings | None = None,
) -> str:
    """Read the password from stdin, ADMIN_PASSWORD, or an interactive prompt.

    Precedence: ``--password-stdin`` > ``ADMIN_PASSWORD`` (process environment
    overrides ``backend/.env`` through Settings) > interactive TTY prompt.
    The password is never accepted as a command-line argument because argv is
    visible in process listings and shell history.
    """
    stdin_source = sys.stdin if stdin is None else stdin

    if password_stdin:
        password = stdin_source.readline().rstrip("\r\n")
        if not password:
            raise PasswordInputError("No password provided on stdin")
        return password

    if env is not None:
        env_password = env.get("ADMIN_PASSWORD")
        if env_password is not None:
            if not env_password:
                raise PasswordInputError("ADMIN_PASSWORD is empty")
            return env_password
    else:
        settings_source = (
            settings
            if settings is not None
            else Settings()  # pyright: ignore[reportCallIssue]
        )
        env_password = _admin_password_from_settings(settings_source)
        if env_password is not None:
            return env_password

    if stdin_source.isatty():
        prompt = getpass.getpass if prompt_fn is None else prompt_fn
        password = prompt("Admin password: ")
        if not password:
            raise PasswordInputError("Password cannot be empty")
        return password

    raise PasswordInputError(
        "Password is required: set ADMIN_PASSWORD, use --password-stdin, "
        "or run interactively"
    )


async def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        password = resolve_password(password_stdin=args.password_stdin)
        user = await create_admin(args.username, args.email, password)
    except (
        InvalidAdminDataError,
        AdminAlreadyExistsError,
        PasswordInputError,
    ) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    finally:
        await db_helper.dispose()
    print(f"Created administrator '{user.username}' (id={user.id})")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
