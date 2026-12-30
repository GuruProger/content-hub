import getpass
import io
import sys
from types import SimpleNamespace
from uuid import uuid4

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.auth_utils import encode_jwt, hash_password, validate_password
from core.config import Settings
from core.models import User
from core.models.user import AccountStatus
from crud import users as users_crud
from scripts import create_admin as create_admin_module
from scripts.create_admin import (
    AdminAlreadyExistsError,
    InvalidAdminDataError,
    PasswordInputError,
    build_parser,
    create_admin_user,
    resolve_password,
)
from scripts.create_admin import main as admin_main


def _unique(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex[:8]}"


async def _login(async_client, username: str, password: str) -> dict:
    response = await async_client.post(
        "/jwt/login/", data={"username": username, "password": password}
    )
    assert response.status_code == 200, response.text
    return response.json()


async def _create_user(
    session_getter,
    *,
    prefix: str,
    password: str = "test_password",
    is_admin: bool = False,
    status: AccountStatus = AccountStatus.ACTIVE,
) -> User:
    username = _unique(prefix)
    password_bytes = hash_password(password)
    async with session_getter as session:
        user = User(
            username=username,
            email=f"{username}@example.com",
            password=password_bytes,
            is_admin=is_admin,
            status=status,
        )
        session.add(user)
        await session.commit()
        await session.refresh(user)
        return user


@pytest_asyncio.fixture
async def admin_user(get_async_session: AsyncSession):
    return await _create_user(
        get_async_session,
        prefix="admin",
        password="admin_password",
        is_admin=True,
    )


@pytest_asyncio.fixture
async def normal_user(get_async_session: AsyncSession):
    return await _create_user(
        get_async_session,
        prefix="normal",
        password="test_password",
    )


@pytest.mark.asyncio
async def test_admin_can_ban_and_unban_user(async_client, admin_user, normal_user):
    admin_tokens = await _login(async_client, admin_user.username, "admin_password")
    user_tokens = await _login(async_client, normal_user.username, "test_password")
    headers = {"Authorization": f"Bearer {admin_tokens['access_token']}"}

    ban_response = await async_client.patch(
        f"/api/v1/users/{normal_user.id}/status",
        json={"status": "banned"},
        headers=headers,
    )
    assert ban_response.status_code == 200, ban_response.text
    assert ban_response.json() == {
        "id": normal_user.id,
        "username": normal_user.username,
        "status": "banned",
    }

    login_after_ban = await async_client.post(
        "/jwt/login/",
        data={
            "username": normal_user.username,
            "password": "test_password",
        },
    )
    assert login_after_ban.status_code == 401
    assert login_after_ban.json()["detail"] == "Inactive user"

    me_after_ban = await async_client.get(
        "/jwt/users/me/",
        headers={"Authorization": f"Bearer {user_tokens['access_token']}"},
    )
    assert me_after_ban.status_code == 401
    assert me_after_ban.json()["detail"] == "Inactive user"

    refresh_after_ban = await async_client.post(
        "/jwt/refresh/",
        json={"refresh_token": user_tokens["refresh_token"]},
    )
    assert refresh_after_ban.status_code == 401
    assert refresh_after_ban.json()["detail"] == "Invalid refresh token"

    unban_response = await async_client.patch(
        f"/api/v1/users/{normal_user.id}/status",
        json={"status": "active"},
        headers=headers,
    )
    assert unban_response.status_code == 200, unban_response.text
    assert unban_response.json()["status"] == "active"

    login_after_unban = await async_client.post(
        "/jwt/login/",
        data={
            "username": normal_user.username,
            "password": "test_password",
        },
    )
    assert login_after_unban.status_code == 200

    stale_access = await async_client.get(
        "/jwt/users/me/",
        headers={"Authorization": f"Bearer {user_tokens['access_token']}"},
    )
    assert stale_access.status_code == 401
    assert stale_access.json()["detail"] == "Invalid token"

    stale_refresh = await async_client.post(
        "/jwt/refresh/",
        json={"refresh_token": user_tokens["refresh_token"]},
    )
    assert stale_refresh.status_code == 401
    assert stale_refresh.json()["detail"] == "Invalid refresh token"


@pytest.mark.asyncio
async def test_admin_status_endpoint_authorization(async_client, admin_user, normal_user):
    url = f"/api/v1/users/{normal_user.id}/status"

    anonymous = await async_client.patch(url, json={"status": "banned"})
    assert anonymous.status_code == 401

    invalid = await async_client.patch(
        url,
        json={"status": "banned"},
        headers={"Authorization": "Bearer invalid.token.value"},
    )
    assert invalid.status_code == 401
    assert invalid.json()["detail"] == "Invalid token"

    user_tokens = await _login(async_client, normal_user.username, "test_password")
    non_admin = await async_client.patch(
        url,
        json={"status": "banned"},
        headers={"Authorization": f"Bearer {user_tokens['access_token']}"},
    )
    assert non_admin.status_code == 403
    assert non_admin.json()["detail"] == "Admin access required"


@pytest.mark.asyncio
async def test_admin_status_validation_and_target_errors(
    async_client, admin_user, get_async_session: AsyncSession
):
    admin_tokens = await _login(async_client, admin_user.username, "admin_password")
    headers = {"Authorization": f"Bearer {admin_tokens['access_token']}"}

    missing = await async_client.patch(
        "/api/v1/users/999999999/status",
        json={"status": "banned"},
        headers=headers,
    )
    assert missing.status_code == 404

    self_ban = await async_client.patch(
        f"/api/v1/users/{admin_user.id}/status",
        json={"status": "banned"},
        headers=headers,
    )
    assert self_ban.status_code == 400

    deleted_user = await _create_user(
        get_async_session,
        prefix="deleted",
        status=AccountStatus.DELETED,
    )
    deleted_target = await async_client.patch(
        f"/api/v1/users/{deleted_user.id}/status",
        json={"status": "active"},
        headers=headers,
    )
    assert deleted_target.status_code == 409

    for invalid_status in ("deleted", "unknown"):
        invalid = await async_client.patch(
            f"/api/v1/users/{admin_user.id}/status",
            json={"status": invalid_status},
            headers=headers,
        )
        assert invalid.status_code == 422, invalid.text


@pytest.mark.asyncio
async def test_admin_status_endpoint_error_details(
    async_client, admin_user, normal_user, get_async_session: AsyncSession
):
    """Every failure mode of the admin status endpoint returns its documented detail."""
    url = f"/api/v1/users/{normal_user.id}/status"
    body = {"status": "banned"}

    anonymous = await async_client.patch(url, json=body)
    assert anonymous.status_code == 401, anonymous.text
    assert anonymous.json()["detail"] == "Not authenticated"

    for headers in (
        {"Authorization": "Basic dXNlcjpwYXNz"},
        {"Authorization": "Bearer invalid.token.value"},
    ):
        malformed = await async_client.patch(url, json=body, headers=headers)
        assert malformed.status_code == 401, malformed.text
        assert malformed.json()["detail"] == "Invalid token"

    banned_user = await _create_user(
        get_async_session,
        prefix="inactive",
        status=AccountStatus.BANNED,
    )
    inactive_token = encode_jwt({"sub": str(banned_user.id), "ver": banned_user.token_version})
    inactive = await async_client.patch(
        url,
        json=body,
        headers={"Authorization": f"Bearer {inactive_token}"},
    )
    assert inactive.status_code == 401, inactive.text
    assert inactive.json()["detail"] == "Inactive user"

    ghost_token = encode_jwt({"sub": "999999999", "ver": 0})
    ghost = await async_client.patch(
        url,
        json=body,
        headers={"Authorization": f"Bearer {ghost_token}"},
    )
    assert ghost.status_code == 401, ghost.text
    assert ghost.json()["detail"] == "Invalid token"

    user_tokens = await _login(async_client, normal_user.username, "test_password")
    non_admin = await async_client.patch(
        url,
        json=body,
        headers={"Authorization": f"Bearer {user_tokens['access_token']}"},
    )
    assert non_admin.status_code == 403, non_admin.text
    assert non_admin.json()["detail"] == "Admin access required"

    admin_tokens = await _login(async_client, admin_user.username, "admin_password")
    admin_headers = {"Authorization": f"Bearer {admin_tokens['access_token']}"}

    missing = await async_client.patch(
        "/api/v1/users/999999999/status",
        json=body,
        headers=admin_headers,
    )
    assert missing.status_code == 404, missing.text
    assert missing.json()["detail"] == "User not found"

    self_ban = await async_client.patch(
        f"/api/v1/users/{admin_user.id}/status",
        json=body,
        headers=admin_headers,
    )
    assert self_ban.status_code == 400, self_ban.text
    assert self_ban.json()["detail"] == "Cannot ban yourself"

    deleted_user = await _create_user(
        get_async_session,
        prefix="deleted",
        status=AccountStatus.DELETED,
    )
    deleted_target = await async_client.patch(
        f"/api/v1/users/{deleted_user.id}/status",
        json={"status": "active"},
        headers=admin_headers,
    )
    assert deleted_target.status_code == 409, deleted_target.text
    assert deleted_target.json()["detail"] == "Cannot change status of deleted user"


@pytest.mark.asyncio
async def test_admin_can_ban_other_admin_while_remaining_admin_stays_active(
    async_client, admin_user, get_async_session: AsyncSession
):
    target_admin = await _create_user(
        get_async_session,
        prefix="admin_target",
        password="target_admin_password",
        is_admin=True,
    )
    admin_tokens = await _login(async_client, admin_user.username, "admin_password")
    headers = {"Authorization": f"Bearer {admin_tokens['access_token']}"}

    response = await async_client.patch(
        f"/api/v1/users/{target_admin.id}/status",
        json={"status": "banned"},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "banned"

    me = await async_client.get("/jwt/users/me/", headers=headers)
    assert me.status_code == 200, me.text
    assert me.json()["id"] == admin_user.id


@pytest.mark.asyncio
async def test_mutual_admin_ban_cannot_remove_the_last_active_administrator(
    async_client, get_async_session: AsyncSession
):
    target_admin = await _create_user(
        get_async_session,
        prefix="mutual_target",
        is_admin=True,
    )
    banned_actor = await _create_user(
        get_async_session,
        prefix="mutual_actor",
        is_admin=True,
    )

    async with get_async_session as session:
        await session.execute(
            update(User).where(User.id == banned_actor.id).values(status=AccountStatus.BANNED)
        )
        other_admin_result = await session.execute(
            select(User.id).where(
                User.is_admin.is_(True),
                User.status == AccountStatus.ACTIVE,
                User.id != target_admin.id,
            )
        )
        other_admin_ids = [
            admin_id
            for admin_id in other_admin_result.scalars().all()
            if admin_id != banned_actor.id
        ]
        if other_admin_ids:
            await session.execute(
                update(User)
                .where(User.id.in_(other_admin_ids))
                .values(status=AccountStatus.BANNED)
            )
        await session.commit()

    try:
        async with get_async_session as session:
            with pytest.raises(HTTPException) as exc_info:
                await users_crud.update_user_status(
                    session=session,
                    user_id=target_admin.id,
                    new_status=AccountStatus.BANNED,
                    actor_id=banned_actor.id,
                )
            assert exc_info.value.status_code == 409
            assert exc_info.value.detail == "Cannot remove the last active administrator"
            await session.rollback()

        async with get_async_session as session:
            remaining = await session.get(User, target_admin.id)
            assert remaining is not None
            assert remaining.status == AccountStatus.ACTIVE
    finally:
        if other_admin_ids:
            async with get_async_session as session:
                await session.execute(
                    update(User)
                    .where(User.id.in_(other_admin_ids))
                    .values(status=AccountStatus.ACTIVE)
                )
                await session.commit()


@pytest.mark.asyncio
async def test_create_admin_helper_creates_admin_and_rejects_duplicates(
    async_client, get_async_session: AsyncSession
):
    session_getter = get_async_session
    username = _unique("cli_admin")
    email = f"{username}@example.com"
    password = "admin_password"

    async with session_getter as session:
        admin = await create_admin_user(session, username, email, password)
        assert admin.is_admin is True
        assert admin.status == AccountStatus.ACTIVE
        assert admin.username == username
        assert validate_password(password, admin.password)

    login = await async_client.post(
        "/jwt/login/",
        data={"username": username, "password": password},
    )
    assert login.status_code == 200, login.text

    async with session_getter as session:
        with pytest.raises(AdminAlreadyExistsError):
            await create_admin_user(
                session,
                username,
                f"{uuid4().hex}@example.com",
                password,
            )
        with pytest.raises(AdminAlreadyExistsError):
            await create_admin_user(
                session,
                _unique("cli_admin"),
                email,
                password,
            )
        with pytest.raises(InvalidAdminDataError):
            await create_admin_user(
                session,
                _unique("cli_admin"),
                f"{uuid4().hex}@example.com",
                "short",
            )

        result = await session.execute(select(User).where(User.username == username))
        assert result.scalar_one_or_none() is not None


@pytest.mark.asyncio
async def test_admin_cli_rejects_password_argument():
    with pytest.raises(SystemExit) as exc:
        build_parser().parse_args(
            [
                "--username",
                "admin",
                "--email",
                "admin@example.com",
                "--password",
                "secret_password",
            ]
        )
    assert exc.value.code == 2


def _resolve_settings() -> Settings:
    return Settings(
        _env_file=None,  # pyright: ignore[reportCallIssue]
        postgres_db="db",
        postgres_user="user",
        postgres_password="password",
    )


def test_resolve_password_from_env(monkeypatch):
    monkeypatch.setenv("ADMIN_PASSWORD", "env_password_123")
    password = resolve_password(
        password_stdin=False,
        stdin=io.StringIO(""),
        settings=_resolve_settings(),
    )
    assert password == "env_password_123"


def test_resolve_password_from_dotenv(tmp_path, monkeypatch):
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text("ADMIN_PASSWORD=file_password_123\n", encoding="utf-8")
    settings = Settings(
        _env_file=env_file,  # pyright: ignore[reportCallIssue]
        postgres_db="db",
        postgres_user="user",
        postgres_password="password",
    )
    password = resolve_password(
        password_stdin=False,
        stdin=io.StringIO(""),
        settings=settings,
    )
    assert password == "file_password_123"


def test_resolve_password_process_env_precedes_dotenv(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("ADMIN_PASSWORD=file_password_123\n", encoding="utf-8")
    monkeypatch.setenv("ADMIN_PASSWORD", "env_password_123")
    settings = Settings(
        _env_file=env_file,  # pyright: ignore[reportCallIssue]
        postgres_db="db",
        postgres_user="user",
        postgres_password="password",
    )
    password = resolve_password(
        password_stdin=False,
        stdin=io.StringIO(""),
        settings=settings,
    )
    assert password == "env_password_123"


def test_resolve_password_from_stdin_prefers_stdin_over_env(monkeypatch):
    monkeypatch.setenv("ADMIN_PASSWORD", "env_password_123")
    password = resolve_password(
        password_stdin=True,
        stdin=io.StringIO("stdin_password_123\nsecond line\n"),
        settings=_resolve_settings(),
    )
    assert password == "stdin_password_123"


def test_resolve_password_interactive_prompt(monkeypatch):
    class TTY(io.StringIO):
        def isatty(self) -> bool:
            return True

    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    monkeypatch.setattr(
        getpass,
        "getpass",
        lambda prompt: "interactive_password_123",
    )
    password = resolve_password(
        password_stdin=False,
        stdin=TTY(""),
        settings=_resolve_settings(),
    )
    assert password == "interactive_password_123"


def test_resolve_password_requires_input(monkeypatch):
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    with pytest.raises(PasswordInputError, match="Password is required"):
        resolve_password(
            password_stdin=False,
            stdin=io.StringIO(""),
            settings=_resolve_settings(),
        )


def test_resolve_password_rejects_empty_env(monkeypatch):
    monkeypatch.setenv("ADMIN_PASSWORD", "")
    with pytest.raises(PasswordInputError, match="ADMIN_PASSWORD is empty"):
        resolve_password(
            password_stdin=False,
            stdin=io.StringIO(""),
            settings=_resolve_settings(),
        )


@pytest.mark.asyncio
async def test_admin_cli_reads_password_from_env_and_stdin(monkeypatch, capsys):
    recorded: list[tuple[str, str, str]] = []

    async def fake_create_admin(username, email, password):
        recorded.append((username, email, password))
        return SimpleNamespace(username=username, id=42)

    monkeypatch.setattr(create_admin_module, "create_admin", fake_create_admin)
    monkeypatch.setenv("ADMIN_PASSWORD", "env_password_123")

    exit_code = await admin_main(["--username", "admin", "--email", "admin@example.com"])
    assert exit_code == 0
    assert recorded[-1] == (
        "admin",
        "admin@example.com",
        "env_password_123",
    )
    assert "Created administrator 'admin' (id=42)" in capsys.readouterr().out

    monkeypatch.setattr(
        sys,
        "stdin",
        io.StringIO("stdin_password_123\n"),
    )
    exit_code = await admin_main(
        [
            "--username",
            "admin2",
            "--email",
            "admin2@example.com",
            "--password-stdin",
        ]
    )
    assert exit_code == 0
    assert recorded[-1] == (
        "admin2",
        "admin2@example.com",
        "stdin_password_123",
    )


@pytest.mark.asyncio
async def test_admin_cli_reports_missing_password(monkeypatch, capsys):
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    monkeypatch.setattr(create_admin_module, "Settings", lambda: _resolve_settings())
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))

    exit_code = await admin_main(["--username", "admin", "--email", "admin@example.com"])
    assert exit_code == 1
    captured = capsys.readouterr()
    assert "Password is required" in captured.err


@pytest.mark.asyncio
async def test_admin_users_list_authorization(async_client, normal_user):
    response = await async_client.get("/api/v1/admin/users/")
    assert response.status_code == 401, response.text
    assert response.json()["detail"] == "Not authenticated"

    invalid = await async_client.get(
        "/api/v1/admin/users/",
        headers={"Authorization": "Bearer invalid.token.value"},
    )
    assert invalid.status_code == 401
    assert invalid.json()["detail"] == "Invalid token"

    tokens = await _login(async_client, normal_user.username, "test_password")
    forbidden = await async_client.get(
        "/api/v1/admin/users/",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    assert forbidden.status_code == 403
    assert forbidden.json()["detail"] == "Admin access required"


@pytest.mark.asyncio
async def test_admin_users_list_search_filter_pagination(
    async_client, admin_user, normal_user, get_async_session: AsyncSession
):
    suffix = uuid4().hex[:8]
    banned = await _create_user(
        get_async_session,
        prefix=f"target_{suffix}",
        status=AccountStatus.BANNED,
    )
    deleted = await _create_user(
        get_async_session,
        prefix=f"gone_{suffix}",
        status=AccountStatus.DELETED,
    )
    tokens = await _login(async_client, admin_user.username, "admin_password")
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}

    listing = await async_client.get("/api/v1/admin/users/", headers=headers)
    assert listing.status_code == 200, listing.text
    body = listing.json()
    assert body["total"] == 4
    assert body["limit"] == 20
    assert {item["id"] for item in body["items"]} == {
        admin_user.id,
        normal_user.id,
        banned.id,
        deleted.id,
    }
    admin_item = next(item for item in body["items"] if item["id"] == admin_user.id)
    assert admin_item["is_admin"] is True
    assert admin_item["email"] == admin_user.email
    assert admin_item["status"] == "active"
    assert "password" not in admin_item

    searched = await async_client.get(
        "/api/v1/admin/users/", params={"q": f"target_{suffix}"}, headers=headers
    )
    assert searched.status_code == 200
    assert [item["id"] for item in searched.json()["items"]] == [banned.id]

    searched_email = await async_client.get(
        "/api/v1/admin/users/", params={"q": deleted.email}, headers=headers
    )
    assert [item["id"] for item in searched_email.json()["items"]] == [deleted.id]

    banned_only = await async_client.get(
        "/api/v1/admin/users/", params={"status": "banned"}, headers=headers
    )
    assert [item["id"] for item in banned_only.json()["items"]] == [banned.id]

    paged = await async_client.get(
        "/api/v1/admin/users/",
        params={"limit": 1, "offset": 0},
        headers=headers,
    )
    assert paged.status_code == 200
    assert len(paged.json()["items"]) == 1
    assert paged.json()["total"] == 4


@pytest.mark.asyncio
async def test_admin_users_list_validation(async_client, admin_user):
    tokens = await _login(async_client, admin_user.username, "admin_password")
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}

    bad_status = await async_client.get(
        "/api/v1/admin/users/", params={"status": "unknown"}, headers=headers
    )
    assert bad_status.status_code == 422

    nul_query = await async_client.get(
        "/api/v1/admin/users/", params={"q": "bad\x00query"}, headers=headers
    )
    assert nul_query.status_code == 422
    assert nul_query.json()["detail"] == "Query parameter q must not contain NUL bytes"
