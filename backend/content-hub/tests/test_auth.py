import os
import subprocess
import sys
from pathlib import Path
from typing import Any, AsyncGenerator
from uuid import uuid4

import jwt
import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth.auth_utils import hash_password
from core.models.db_helper import db_helper
from core.models.user import User

session_getter = db_helper.session_getter


@pytest_asyncio.fixture(scope="function")
async def setup_test_user(get_async_session: AsyncSession) -> AsyncGenerator[User, Any]:
    suffix = uuid4().hex[:8]
    hashed_password = hash_password("test_password")
    test_user_dict = {
        "username": f"test_user_{suffix}",
        "password": hashed_password,
        "email": f"test_user_{suffix}@example.com",
    }
    test_user = User(**test_user_dict)
    async with get_async_session as session:
        session.add(test_user)
        await session.commit()
    yield test_user
    async with get_async_session as session:
        await session.delete(test_user)
        await session.commit()


@pytest.mark.asyncio
async def test_login_user(async_client, setup_test_user: User):
    response = await async_client.post(
        "/jwt/login/",
        data={
            "username": setup_test_user.username,
            "password": "test_password",
        },
    )
    assert response.status_code == 200
    response_data = response.json()
    assert "access_token" in response_data
    assert "refresh_token" in response_data
    assert response_data["token_type"] == "Bearer"
    assert response_data["expires_in"] > 0


@pytest.mark.asyncio
async def test_users_me(async_client, setup_test_user: User):
    login_response = await async_client.post(
        "/jwt/login/",
        data={
            "username": setup_test_user.username,
            "password": "test_password",
        },
    )
    assert login_response.status_code == 200
    token = login_response.json().get("access_token")

    response = await async_client.get(
        "/jwt/users/me/", headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 200
    response_data = response.json()
    assert response_data["id"] == setup_test_user.id
    assert response_data["username"] == setup_test_user.username
    assert "email" in response_data
    assert response_data["is_admin"] is False
    assert "logged_in_at" in response_data


@pytest.mark.asyncio
async def test_register_successful(async_client):
    suffix = uuid4().hex[:8]
    payload = {
        "username": f"test_register_success_{suffix}",
        "email": f"test_register_success_{suffix}@example.com",
        "password": "my_secure_password",
    }
    response = await async_client.post("/jwt/register/", json=payload)
    assert response.status_code == 201, f"First registration failed: {response.text}"
    resp_data = response.json()
    assert "access_token" in resp_data
    assert "refresh_token" in resp_data
    assert resp_data["token_type"] == "Bearer"
    assert resp_data["expires_in"] > 0


@pytest.mark.asyncio
async def test_register_duplicate(async_client):
    suffix = uuid4().hex[:8]
    payload = {
        "username": f"test_register_duplicate_{suffix}",
        "email": f"test_register_duplicate_{suffix}@example.com",
        "password": "my_secure_password",
    }
    response1 = await async_client.post("/jwt/register/", json=payload)
    assert response1.status_code == 201, f"First registration failed: {response1.text}"
    response2 = await async_client.post("/jwt/register/", json=payload)
    assert (
        response2.status_code == 409
    ), f"Duplicate registration did not produce expected error: {response2.text}"
    resp_data = response2.json()
    assert resp_data["detail"] == "Username or email already exists."


@pytest.mark.asyncio
async def test_register_missing_field(async_client):
    payload = {
        "username": f"test_register_missing_{uuid4().hex[:8]}",
        "password": "my_secure_password",
    }
    response = await async_client.post("/jwt/register/", json=payload)
    assert (
        response.status_code == 422
    ), f"Validation error was not triggered: {response.text}"


@pytest.mark.asyncio
async def test_inactive_user_cannot_login_or_use_token(async_client, get_async_session):
    from uuid import uuid4

    from core.models.user import AccountStatus

    username = f"banned_{uuid4().hex[:8]}"
    async with get_async_session as session:
        user = User(
            username=username,
            email=f"{username}@example.com",
            password=hash_password("test_password"),
            status=AccountStatus.BANNED,
        )
        session.add(user)
        await session.commit()
        await session.refresh(user)
        user_id = user.id

    try:
        login_response = await async_client.post(
            "/jwt/login/",
            data={"username": username, "password": "test_password"},
        )
        assert login_response.status_code == 401
        assert login_response.json()["detail"] == "Inactive user"

        from api.auth.auth_utils import encode_jwt

        token = encode_jwt(
            {
                "sub": str(user_id),
                "username": username,
                "email": f"{username}@example.com",
                "ver": 0,
            }
        )
        me_response = await async_client.get(
            "/jwt/users/me/",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert me_response.status_code == 401, me_response.text

        refresh_token = encode_jwt(
            {"sub": str(user_id), "ver": 0},
            token_type="refresh",
        )
        refresh_response = await async_client.post(
            "/jwt/refresh/",
            json={"refresh_token": refresh_token},
        )
        assert refresh_response.status_code == 401
        assert refresh_response.json()["detail"] == "Invalid refresh token"
    finally:
        async with get_async_session as session:
            user = await session.get(User, user_id)
            if user:
                await session.delete(user)
                await session.commit()


@pytest.mark.asyncio
async def test_register_username_too_long(async_client):
    response = await async_client.post(
        "/jwt/register/",
        json={
            "username": "x" * 51,
            "email": f"too_long_{uuid4().hex[:8]}@example.com",
            "password": "test_password",
        },
    )
    assert response.status_code == 422, response.text


@pytest.mark.asyncio
async def test_refresh_token_flow(async_client, setup_test_user):
    login_response = await async_client.post(
        "/jwt/login/",
        data={
            "username": setup_test_user.username,
            "password": "test_password",
        },
    )
    assert login_response.status_code == 200
    tokens = login_response.json()

    refresh_response = await async_client.post(
        "/jwt/refresh/",
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert refresh_response.status_code == 200, refresh_response.text
    new_tokens = refresh_response.json()
    assert new_tokens["access_token"]
    assert new_tokens["refresh_token"]
    assert new_tokens["expires_in"] > 0

    me_response = await async_client.get(
        "/jwt/users/me/",
        headers={"Authorization": f"Bearer {new_tokens['access_token']}"},
    )
    assert me_response.status_code == 200

    # Access token cannot be used at the refresh endpoint.
    wrong_type_refresh = await async_client.post(
        "/jwt/refresh/",
        json={"refresh_token": tokens["access_token"]},
    )
    assert wrong_type_refresh.status_code == 401
    assert wrong_type_refresh.json()["detail"] == "Invalid refresh token"

    # Refresh token cannot be used as an access token.
    wrong_type_access = await async_client.get(
        "/jwt/users/me/",
        headers={"Authorization": f"Bearer {tokens['refresh_token']}"},
    )
    assert wrong_type_access.status_code == 401
    assert wrong_type_access.json()["detail"] == "Invalid token"


@pytest.mark.asyncio
async def test_token_without_type_is_rejected(async_client, setup_test_user):
    from api.auth.auth_utils import encode_jwt

    token = encode_jwt(
        {
            "sub": str(setup_test_user.id),
            "ver": setup_test_user.token_version,
            "username": setup_test_user.username,
            "email": setup_test_user.email,
        },
        token_type=None,
    )
    response = await async_client.get(
        "/jwt/users/me/",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid token"


@pytest.mark.asyncio
async def test_expired_access_token_is_rejected(async_client, setup_test_user):
    from api.auth.auth_utils import encode_jwt

    token = encode_jwt(
        {
            "sub": str(setup_test_user.id),
            "ver": setup_test_user.token_version,
            "username": setup_test_user.username,
            "email": setup_test_user.email,
        },
        expire_minutes=-1,
    )
    response = await async_client.get(
        "/jwt/users/me/",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid token"


@pytest.mark.asyncio
async def test_expired_and_untyped_refresh_tokens_are_rejected(
    async_client, setup_test_user
):
    from datetime import timedelta

    from api.auth.auth_utils import encode_jwt

    expired = encode_jwt(
        {
            "sub": str(setup_test_user.id),
            "ver": setup_test_user.token_version,
        },
        expire_timedelta=timedelta(seconds=-1),
        token_type="refresh",
    )
    expired_response = await async_client.post(
        "/jwt/refresh/", json={"refresh_token": expired}
    )
    assert expired_response.status_code == 401
    assert expired_response.json()["detail"] == "Invalid refresh token"

    untyped = encode_jwt(
        {
            "sub": str(setup_test_user.id),
            "ver": setup_test_user.token_version,
        },
        expire_timedelta=timedelta(days=1),
        token_type=None,
    )
    untyped_response = await async_client.post(
        "/jwt/refresh/", json={"refresh_token": untyped}
    )
    assert untyped_response.status_code == 401
    assert untyped_response.json()["detail"] == "Invalid refresh token"


@pytest.mark.asyncio
async def test_refresh_with_malformed_token_returns_401(async_client):
    response = await async_client.post(
        "/jwt/refresh/",
        json={"refresh_token": "not-a-jwt"},
    )
    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid refresh token"


@pytest.mark.asyncio
async def test_invalid_token_detail_is_generic(async_client):
    response = await async_client.get(
        "/jwt/users/me/",
        headers={"Authorization": "Bearer invalid.token.value"},
    )
    assert response.status_code == 401
    detail = response.json()["detail"]
    assert detail == "Invalid token"
    assert "InvalidTokenError" not in detail
    assert "Signature verification failed" not in detail


@pytest.mark.asyncio
async def test_login_short_credentials_return_401(async_client):
    response = await async_client.post(
        "/jwt/login/",
        data={"username": "ab", "password": "short"},
    )
    assert response.status_code == 401, response.text
    assert response.json()["detail"] == "Incorrect username or password"


def test_missing_jwt_private_key_raises_runtime_error(monkeypatch, tmp_path):
    from api.auth import auth_utils
    from core.config import settings

    monkeypatch.setattr(
        settings.auth_jwt,
        "private_key_path",
        tmp_path / "missing-private.pem",
    )
    auth_utils._get_private_key.cache_clear()
    try:
        with pytest.raises(RuntimeError, match="JWT private key"):
            auth_utils.encode_jwt({"sub": "missing-key"})
    finally:
        auth_utils._get_private_key.cache_clear()


@pytest.mark.asyncio
async def test_disabled_auth_uses_persisted_dev_user(monkeypatch, prepare_database):
    from uuid import uuid4

    from httpx import ASGITransport, AsyncClient

    from core.config import settings
    from core.models.db_helper import db_helper
    from main import create_app

    from .conftest import override_get_async_session

    monkeypatch.setattr(settings, "disable_auth", True)
    monkeypatch.setattr(settings, "app_env", "test")
    custom_app = create_app()
    custom_app.dependency_overrides[db_helper.session_getter] = (
        override_get_async_session
    )
    async with AsyncClient(
        transport=ASGITransport(app=custom_app), base_url="http://test"
    ) as client:
        first_me = await client.get("/jwt/users/me/")
        assert first_me.status_code == 200, first_me.text
        dev_id = first_me.json()["id"]

        article_response = await client.post(
            "/api/v1/articles/",
            json={
                "title": f"Disabled auth {uuid4().hex[:8]}",
                "content": "Created with DISABLE_AUTH enabled",
                "user_id": dev_id,
                "is_published": True,
                "tags": [f"dev-auth-{uuid4().hex[:8]}"],
            },
        )
        assert article_response.status_code == 201, article_response.text
        assert article_response.json()["user_id"] == dev_id

        second_me = await client.get("/jwt/users/me/")
        assert second_me.status_code == 200, second_me.text
        assert second_me.json()["id"] == dev_id


@pytest.mark.asyncio
async def test_tokens_bind_to_user_id_and_version(async_client, setup_test_user):
    from api.auth.auth_utils import decode_jwt

    login_response = await async_client.post(
        "/jwt/login/",
        data={"username": setup_test_user.username, "password": "test_password"},
    )
    assert login_response.status_code == 200, login_response.text
    tokens = login_response.json()

    access_payload = decode_jwt(tokens["access_token"])
    refresh_payload = decode_jwt(tokens["refresh_token"])
    for payload in (access_payload, refresh_payload):
        assert payload["sub"] == str(setup_test_user.id)
        assert payload["ver"] == setup_test_user.token_version


@pytest.mark.asyncio
async def test_rename_does_not_transfer_old_tokens(
    async_client, setup_test_user, get_async_session
):
    from api.auth.auth_utils import decode_jwt, encode_jwt

    old_username = setup_test_user.username
    login_response = await async_client.post(
        "/jwt/login/",
        data={"username": old_username, "password": "test_password"},
    )
    assert login_response.status_code == 200, login_response.text
    tokens = login_response.json()
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}

    suffix = uuid4().hex[:8]
    rename_response = await async_client.patch(
        f"/api/v1/users/{setup_test_user.id}",
        data={
            "username": f"renamed_{suffix}",
            "email": f"renamed_{suffix}@example.com",
            "current_password": "test_password",
        },
        headers=headers,
    )
    assert rename_response.status_code == 200, rename_response.text

    register_response = await async_client.post(
        "/jwt/register/",
        json={
            "username": old_username,
            "email": f"reused_{suffix}@example.com",
            "password": "test_password",
        },
    )
    assert register_response.status_code == 201, register_response.text
    new_owner_id = decode_jwt(register_response.json()["access_token"])["sub"]
    assert new_owner_id != str(setup_test_user.id)

    me_response = await async_client.get("/jwt/users/me/", headers=headers)
    assert me_response.status_code == 200, me_response.text
    assert me_response.json()["id"] == setup_test_user.id

    refresh_response = await async_client.post(
        "/jwt/refresh/", json={"refresh_token": tokens["refresh_token"]}
    )
    assert refresh_response.status_code == 200, refresh_response.text
    refreshed_sub = decode_jwt(refresh_response.json()["access_token"])["sub"]
    assert refreshed_sub == str(setup_test_user.id)

    forged = encode_jwt({"sub": old_username, "ver": 0})
    forged_response = await async_client.get(
        "/jwt/users/me/", headers={"Authorization": f"Bearer {forged}"}
    )
    assert forged_response.status_code == 401
    assert forged_response.json()["detail"] == "Invalid token"


@pytest.mark.asyncio
async def test_token_version_mismatch_is_rejected(
    async_client, setup_test_user, get_async_session
):
    login_response = await async_client.post(
        "/jwt/login/",
        data={"username": setup_test_user.username, "password": "test_password"},
    )
    assert login_response.status_code == 200, login_response.text
    tokens = login_response.json()

    async with get_async_session as session:
        user = await session.get(User, setup_test_user.id)
        user.token_version += 1
        await session.commit()

    me_response = await async_client.get(
        "/jwt/users/me/",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    assert me_response.status_code == 401
    assert me_response.json()["detail"] == "Invalid token"

    refresh_response = await async_client.post(
        "/jwt/refresh/", json={"refresh_token": tokens["refresh_token"]}
    )
    assert refresh_response.status_code == 401
    assert refresh_response.json()["detail"] == "Invalid refresh token"


@pytest.mark.asyncio
async def test_logout_revokes_access_and_refresh_tokens(
    async_client, setup_test_user
):
    login_response = await async_client.post(
        "/jwt/login/",
        data={"username": setup_test_user.username, "password": "test_password"},
    )
    assert login_response.status_code == 200, login_response.text
    tokens = login_response.json()
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}

    logout_response = await async_client.post("/jwt/logout/", headers=headers)
    assert logout_response.status_code == 204, logout_response.text

    me_response = await async_client.get("/jwt/users/me/", headers=headers)
    assert me_response.status_code == 401
    assert me_response.json()["detail"] == "Invalid token"

    refresh_response = await async_client.post(
        "/jwt/refresh/", json={"refresh_token": tokens["refresh_token"]}
    )
    assert refresh_response.status_code == 401
    assert refresh_response.json()["detail"] == "Invalid refresh token"

    relogin = await async_client.post(
        "/jwt/login/",
        data={"username": setup_test_user.username, "password": "test_password"},
    )
    assert relogin.status_code == 200, relogin.text
    new_tokens = relogin.json()
    new_me = await async_client.get(
        "/jwt/users/me/",
        headers={"Authorization": f"Bearer {new_tokens['access_token']}"},
    )
    assert new_me.status_code == 200, new_me.text
    new_refresh = await async_client.post(
        "/jwt/refresh/", json={"refresh_token": new_tokens["refresh_token"]}
    )
    assert new_refresh.status_code == 200, new_refresh.text


@pytest.mark.asyncio
async def test_password_change_revokes_existing_tokens(
    async_client, setup_test_user
):
    login_response = await async_client.post(
        "/jwt/login/",
        data={"username": setup_test_user.username, "password": "test_password"},
    )
    assert login_response.status_code == 200, login_response.text
    tokens = login_response.json()
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}

    update_response = await async_client.patch(
        f"/api/v1/users/{setup_test_user.id}",
        data={
            "password": "new_test_password",
            "current_password": "test_password",
        },
        headers=headers,
    )
    assert update_response.status_code == 200, update_response.text

    me_response = await async_client.get("/jwt/users/me/", headers=headers)
    assert me_response.status_code == 401
    assert me_response.json()["detail"] == "Invalid token"

    refresh_response = await async_client.post(
        "/jwt/refresh/", json={"refresh_token": tokens["refresh_token"]}
    )
    assert refresh_response.status_code == 401
    assert refresh_response.json()["detail"] == "Invalid refresh token"

    old_password_login = await async_client.post(
        "/jwt/login/",
        data={"username": setup_test_user.username, "password": "test_password"},
    )
    assert old_password_login.status_code == 401

    new_password_login = await async_client.post(
        "/jwt/login/",
        data={"username": setup_test_user.username, "password": "new_test_password"},
    )
    assert new_password_login.status_code == 200, new_password_login.text


@pytest.mark.asyncio
async def test_login_unknown_user_performs_dummy_password_check(
    async_client, monkeypatch
):
    from api.auth import auth_config

    calls = []
    original_validate = auth_config.auth_utils.validate_password

    def spy_validate(password: str, hashed_password: bytes) -> bool:
        calls.append((password, hashed_password))
        return original_validate(password, hashed_password)

    monkeypatch.setattr(auth_config.auth_utils, "validate_password", spy_validate)

    response = await async_client.post(
        "/jwt/login/",
        data={
            "username": f"missing_user_{uuid4().hex[:8]}",
            "password": "test_password",
        },
    )
    assert response.status_code == 401
    assert response.json()["detail"] == "Incorrect username or password"
    assert len(calls) == 1
    assert calls[0][0] == "test_password"
    assert calls[0][1] == auth_config._get_dummy_password_hash()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Authorization": "Basic dXNlcjpwYXNz"},
        {"Authorization": "Bearer"},
    ],
)
async def test_protected_endpoint_rejects_missing_or_non_bearer_auth(
    async_client, headers
):
    response = await async_client.get("/jwt/users/me/", headers=headers)
    assert response.status_code == 403, response.text
    assert response.json()["detail"] == "Not authenticated"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Authorization": "Basic dXNlcjpwYXNz"},
        {"Authorization": "Bearer"},
    ],
)
async def test_protected_write_endpoints_reject_missing_or_non_bearer_auth(
    async_client, setup_test_user, headers
):
    """Write routes must fail closed with the same 403 before touching the body."""
    create_response = await async_client.post(
        "/api/v1/articles/",
        json={
            "title": "Unauthenticated write",
            "content": "This article must never be stored",
            "user_id": setup_test_user.id,
        },
        headers=headers,
    )
    assert create_response.status_code == 403, create_response.text
    assert create_response.json()["detail"] == "Not authenticated"

    patch_response = await async_client.patch(
        f"/api/v1/users/{setup_test_user.id}",
        data={"bio": "This bio must never be applied"},
        headers=headers,
    )
    assert patch_response.status_code == 403, patch_response.text
    assert patch_response.json()["detail"] == "Not authenticated"


def _encode_raw_jwt(payload: dict[str, Any]) -> str:
    from api.auth import auth_utils
    from core.config import settings

    return jwt.encode(
        payload,
        auth_utils._get_private_key(),
        algorithm=settings.auth_jwt.algorithm,
    )


@pytest.mark.asyncio
async def test_access_token_missing_iat_or_exp_returns_401(
    async_client, setup_test_user
):
    from datetime import datetime, timedelta, timezone

    base_payload: dict[str, Any] = {
        "sub": str(setup_test_user.id),
        "ver": setup_test_user.token_version,
        "username": setup_test_user.username,
        "email": setup_test_user.email,
        "type": "access",
    }
    now = datetime.now(timezone.utc)
    missing_iat = {**base_payload, "exp": now + timedelta(minutes=5)}
    missing_exp = {**base_payload, "iat": now}

    for payload in (missing_iat, missing_exp):
        token = _encode_raw_jwt(payload)
        response = await async_client.get(
            "/jwt/users/me/",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 401, response.text
        assert response.json()["detail"] == "Invalid token"


@pytest.mark.asyncio
async def test_refresh_token_missing_iat_or_exp_returns_401(
    async_client, setup_test_user
):
    from datetime import datetime, timedelta, timezone

    now = datetime.now(timezone.utc)
    base_payload: dict[str, Any] = {
        "sub": str(setup_test_user.id),
        "ver": setup_test_user.token_version,
        "type": "refresh",
    }
    missing_iat = {**base_payload, "exp": now + timedelta(minutes=5)}
    missing_exp = {**base_payload, "iat": now}

    for payload in (missing_iat, missing_exp):
        token = _encode_raw_jwt(payload)
        response = await async_client.post(
            "/jwt/refresh/", json={"refresh_token": token}
        )
        assert response.status_code == 401, response.text
        assert response.json()["detail"] == "Invalid refresh token"


def test_missing_jwt_private_key_settings_path_raises_runtime_error(
    monkeypatch, tmp_path
):
    from api.auth import auth_utils
    from core.config import settings

    missing = tmp_path / "missing-private.pem"
    monkeypatch.setattr(settings.auth_jwt, "private_key_path", missing)
    auth_utils._get_private_key.cache_clear()
    try:
        with pytest.raises(RuntimeError, match="JWT private key") as exc_info:
            auth_utils.encode_jwt({"sub": "missing-key"})
        assert str(missing) in str(exc_info.value)
    finally:
        auth_utils._get_private_key.cache_clear()


def test_missing_jwt_public_key_settings_path_raises_runtime_error(
    monkeypatch, tmp_path
):
    from api.auth import auth_utils
    from core.config import settings

    missing = tmp_path / "missing-public.pem"
    monkeypatch.setattr(settings.auth_jwt, "public_key_path", missing)
    auth_utils._get_public_key.cache_clear()
    try:
        with pytest.raises(RuntimeError, match="JWT public key") as exc_info:
            auth_utils.decode_jwt("not-a-jwt")
        assert str(missing) in str(exc_info.value)
    finally:
        auth_utils._get_public_key.cache_clear()


def test_jwt_key_paths_resolve_relative_to_backend_root(monkeypatch):
    from api.auth import auth_utils
    from core.config import settings

    monkeypatch.setattr(
        settings.auth_jwt,
        "private_key_path",
        Path("keys/jwt-private.pem"),
    )
    monkeypatch.setattr(
        settings.auth_jwt,
        "public_key_path",
        Path("keys/jwt-public.pem"),
    )
    assert auth_utils._get_private_key_path() == (
        auth_utils.BACKEND_DIR / "keys" / "jwt-private.pem"
    )
    assert auth_utils._get_public_key_path() == (
        auth_utils.BACKEND_DIR / "keys" / "jwt-public.pem"
    )
    assert auth_utils.BACKEND_DIR == Path(__file__).resolve().parent.parent

    monkeypatch.setattr(
        settings.auth_jwt, "private_key_path", Path("~/jwt-private.pem")
    )
    assert auth_utils._get_private_key_path() == (
        Path.home() / "jwt-private.pem"
    )


def test_auth_utils_import_validates_jwt_keys(tmp_path):
    project_root = Path(__file__).resolve().parent.parent
    missing = tmp_path / "missing-private.pem"
    env = os.environ.copy()
    env["JWT_PRIVATE_KEY_PATH"] = str(missing)
    code = (
        "import importlib.util, sys; "
        "sys.path.insert(0, '.'); "
        "spec = importlib.util.spec_from_file_location("
        "'auth_utils_under_test', 'api/auth/auth_utils.py'); "
        "module = importlib.util.module_from_spec(spec); "
        "sys.modules[spec.name] = module; "
        "spec.loader.exec_module(module)"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=project_root,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0
    assert "JWT private key" in result.stderr
    assert str(missing) in result.stderr


@pytest.mark.asyncio
async def test_bcrypt_operations_run_in_threadpool(
    async_client, setup_test_user, monkeypatch
):
    from api.auth import auth_config

    calls: list[str] = []
    original = auth_config.run_in_threadpool

    async def spy(func, *args, **kwargs):
        calls.append(getattr(func, "__name__", repr(func)))
        return await original(func, *args, **kwargs)

    monkeypatch.setattr(auth_config, "run_in_threadpool", spy)

    login_response = await async_client.post(
        "/jwt/login/",
        data={"username": setup_test_user.username, "password": "test_password"},
    )
    assert login_response.status_code == 200, login_response.text
    assert "validate_password" in calls

    calls.clear()
    suffix = uuid4().hex[:8]
    register_response = await async_client.post(
        "/jwt/register/",
        json={
            "username": f"ThreadPool_{suffix}",
            "email": f"threadpool_{suffix}@example.com",
            "password": "secure_password",
        },
    )
    assert register_response.status_code == 201, register_response.text
    assert "hash_password" in calls


@pytest.mark.asyncio
async def test_disabled_auth_fails_closed_for_inactive_dev_user(
    monkeypatch, get_async_session
):
    from httpx import ASGITransport, AsyncClient
    from sqlalchemy import select

    from core.config import settings
    from core.models.db_helper import db_helper
    from core.models.user import AccountStatus, User
    from main import create_app

    from .conftest import override_get_async_session

    dev_id: int | None = None
    original_status: AccountStatus | None = None
    async with get_async_session as session:
        result = await session.execute(
            select(User).where(User.username == "dev")
        )
        dev_user = result.scalar_one_or_none()
        if dev_user is None:
            dev_user = User(
                username="dev",
                email="dev-user@content-hub.local",
                password=hash_password("dev_password"),
                status=AccountStatus.BANNED,
            )
            session.add(dev_user)
            await session.commit()
            await session.refresh(dev_user)
        else:
            original_status = dev_user.status
            dev_user.status = AccountStatus.BANNED
            await session.commit()
        dev_id = dev_user.id

    monkeypatch.setattr(settings, "disable_auth", True)
    monkeypatch.setattr(settings, "app_env", "test")
    custom_app = create_app()
    custom_app.dependency_overrides[db_helper.session_getter] = (
        override_get_async_session
    )
    try:
        async with AsyncClient(
            transport=ASGITransport(app=custom_app), base_url="http://test"
        ) as client:
            response = await client.get("/jwt/users/me/")
            assert response.status_code == 403, response.text
            assert (
                response.json()["detail"]
                == "Disabled-auth dev user is not active"
            )
        async with get_async_session as session:
            stored = await session.get(User, dev_id)
            assert stored is not None
            assert stored.status == AccountStatus.BANNED
    finally:
        async with get_async_session as session:
            stored = await session.get(User, dev_id)
            if stored is not None:
                if original_status is None:
                    await session.delete(stored)
                else:
                    stored.status = original_status
                await session.commit()

