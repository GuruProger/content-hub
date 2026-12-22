from uuid import uuid4

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.auth_utils import hash_password, validate_password
from core.models import User
from core.models.user import AccountStatus
from scripts.create_admin import (
    AdminAlreadyExistsError,
    InvalidAdminDataError,
    create_admin_user,
)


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
async def test_admin_can_ban_and_unban_user(
    async_client, admin_user, normal_user
):
    admin_tokens = await _login(
        async_client, admin_user.username, "admin_password"
    )
    user_tokens = await _login(
        async_client, normal_user.username, "test_password"
    )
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
async def test_admin_status_endpoint_authorization(
    async_client, admin_user, normal_user
):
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

    user_tokens = await _login(
        async_client, normal_user.username, "test_password"
    )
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
    admin_tokens = await _login(
        async_client, admin_user.username, "admin_password"
    )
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
