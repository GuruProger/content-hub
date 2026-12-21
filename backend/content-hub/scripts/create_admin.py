"""Create an administrator account from the command line."""

import argparse
import asyncio
import sys
from pathlib import Path

from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from api.auth.auth_utils import hash_password  # noqa: E402
from api.auth.schemas import UserCreateInput  # noqa: E402
from core.models.db_helper import db_helper  # noqa: E402
from core.models.user import AccountStatus, User  # noqa: E402


class InvalidAdminDataError(ValueError):
    """Raised when administrator credentials do not pass registration rules."""


class AdminAlreadyExistsError(ValueError):
    """Raised when the username or email is already taken."""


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
        raise InvalidAdminDataError(str(exc)) from exc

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
    parser.add_argument("--password", required=True)
    return parser


async def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        user = await create_admin(args.username, args.email, args.password)
    except (InvalidAdminDataError, AdminAlreadyExistsError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(f"Created administrator '{user.username}' (id={user.id})")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
