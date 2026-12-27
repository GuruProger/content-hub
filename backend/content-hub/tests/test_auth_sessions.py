import hashlib
from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select, update

from api.auth.auth_utils import decode_jwt, encode_jwt, hash_password
from core.models.auth_session import AuthSession
from core.models.mixins.timestamp_mixin import utc_now
from core.models.user import User

from .conftest import create_async_session


def _auth(tokens: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def _sha256(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


async def _register(
    async_client,
    *,
    password: str = "test_password",
    user_agent: str | None = None,
) -> tuple[int, str, dict]:
    suffix = uuid4().hex[:8]
    username = f"sess_{suffix}"
    headers = {"User-Agent": user_agent} if user_agent else None
    response = await async_client.post(
        "/jwt/register/",
        json={
            "username": username,
            "email": f"{username}@example.com",
            "password": password,
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    tokens = response.json()
    me = await async_client.get("/jwt/users/me/", headers=_auth(tokens))
    assert me.status_code == 200, me.text
    return int(me.json()["id"]), username, tokens


async def _login(
    async_client,
    username: str,
    *,
    password: str = "test_password",
    user_agent: str | None = None,
) -> dict:
    headers = {"User-Agent": user_agent} if user_agent else None
    response = await async_client.post(
        "/jwt/login/",
        data={"username": username, "password": password},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    return response.json()


async def _fetch_sessions(user_id: int) -> list[AuthSession]:
    async for session in create_async_session():
        result = await session.execute(
            select(AuthSession).where(AuthSession.user_id == user_id).order_by(AuthSession.id)
        )
        return list(result.scalars().all())
    raise AssertionError("unreachable")


async def _update_session(session_id: int, **values) -> None:
    async for session in create_async_session():
        await session.execute(
            update(AuthSession).where(AuthSession.id == session_id).values(**values)
        )
        await session.commit()
        return
    raise AssertionError("unreachable")


async def _create_admin(get_async_session, password: str = "test_password") -> str:
    suffix = uuid4().hex[:8]
    username = f"adm_{suffix}"
    async with get_async_session as session:
        admin = User(
            username=username,
            email=f"{username}@example.com",
            password=hash_password(password),
            is_admin=True,
        )
        session.add(admin)
        await session.commit()
    return username


@pytest.mark.asyncio
async def test_register_and_login_create_sessions(async_client):
    user_id, username, register_tokens = await _register(
        async_client, user_agent="RegisterAgent/1.0"
    )
    sessions = await _fetch_sessions(user_id)
    assert len(sessions) == 1
    assert sessions[0].user_agent == "RegisterAgent/1.0"
    assert sessions[0].refresh_token_hash == _sha256(register_tokens["refresh_token"])
    assert sessions[0].revoked_at is None
    assert isinstance(decode_jwt(register_tokens["access_token"]).get("sid"), int)
    assert decode_jwt(register_tokens["refresh_token"])["sid"] == sessions[0].id
    assert decode_jwt(register_tokens["refresh_token"])["jti"]

    login_tokens = await _login(async_client, username, user_agent="LoginAgent/2.0")
    sessions = await _fetch_sessions(user_id)
    assert len(sessions) == 2
    assert sessions[1].user_agent == "LoginAgent/2.0"
    assert sessions[1].refresh_token_hash == _sha256(login_tokens["refresh_token"])

    response = await async_client.get("/jwt/sessions/", headers=_auth(login_tokens))
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["total"] == 2
    assert payload["limit"] == 20
    assert payload["offset"] == 0
    items = payload["items"]
    assert [item["id"] for item in items] == [sessions[1].id, sessions[0].id]
    assert items[0]["is_current"] is True
    assert items[1]["is_current"] is False
    assert items[0]["user_agent"] == "LoginAgent/2.0"
    assert set(items[0]) == {
        "id",
        "user_agent",
        "created_at",
        "last_used_at",
        "expires_at",
        "is_current",
    }


@pytest.mark.asyncio
async def test_user_agent_is_truncated(async_client):
    user_id, _username, _tokens = await _register(async_client, user_agent="x" * 400)
    sessions = await _fetch_sessions(user_id)
    assert sessions[0].user_agent == "x" * 255


@pytest.mark.asyncio
async def test_refresh_rotates_tokens_and_reuse_revokes_session(async_client):
    user_id, _username, tokens = await _register(async_client)
    old_refresh = tokens["refresh_token"]

    refresh_response = await async_client.post(
        "/jwt/refresh/", json={"refresh_token": old_refresh}
    )
    assert refresh_response.status_code == 200, refresh_response.text
    new_tokens = refresh_response.json()
    assert new_tokens["refresh_token"] != old_refresh
    old_payload = decode_jwt(old_refresh)
    new_payload = decode_jwt(new_tokens["refresh_token"])
    assert new_payload["sid"] == old_payload["sid"]
    assert new_payload["jti"] != old_payload["jti"]
    assert decode_jwt(new_tokens["access_token"])["sid"] == old_payload["sid"]

    sessions = await _fetch_sessions(user_id)
    assert sessions[0].refresh_token_hash == _sha256(new_tokens["refresh_token"])
    assert sessions[0].revoked_at is None

    # Reusing the rotated token is detected and revokes the whole session.
    reuse = await async_client.post("/jwt/refresh/", json={"refresh_token": old_refresh})
    assert reuse.status_code == 401, reuse.text
    assert reuse.json()["detail"] == "Invalid refresh token"

    sessions = await _fetch_sessions(user_id)
    assert sessions[0].revoked_at is not None

    # The newly issued refresh token and access token are now dead as well.
    after_revoke = await async_client.post(
        "/jwt/refresh/", json={"refresh_token": new_tokens["refresh_token"]}
    )
    assert after_revoke.status_code == 401
    assert after_revoke.json()["detail"] == "Invalid refresh token"

    me = await async_client.get("/jwt/users/me/", headers=_auth(new_tokens))
    assert me.status_code == 401
    assert me.json()["detail"] == "Invalid token"


@pytest.mark.asyncio
async def test_refresh_requires_valid_sid_and_owned_session(async_client):
    user_id, username, tokens = await _register(async_client)
    _other_id, _other_username, other_tokens = await _register(async_client)
    refresh_payload = decode_jwt(tokens["refresh_token"])
    other_sid = decode_jwt(other_tokens["refresh_token"])["sid"]

    cases = [
        {"sub": str(user_id), "ver": 0},
        {"sub": str(user_id), "ver": 0, "sid": 999_999},
        {"sub": str(user_id), "ver": 0, "sid": other_sid},
        {"sub": str(user_id), "ver": 0, "sid": True},
        {"sub": str(user_id), "ver": 0, "sid": str(refresh_payload["sid"])},
    ]
    for payload in cases:
        token = encode_jwt(
            payload,
            expire_timedelta=timedelta(days=1),
            token_type="refresh",
        )
        response = await async_client.post("/jwt/refresh/", json={"refresh_token": token})
        assert response.status_code == 401, (payload, response.text)
        assert response.json()["detail"] == "Invalid refresh token"


@pytest.mark.asyncio
async def test_expired_session_cannot_refresh(async_client):
    user_id, _username, tokens = await _register(async_client)
    sessions = await _fetch_sessions(user_id)
    await _update_session(sessions[0].id, expires_at=utc_now() - timedelta(days=1))

    response = await async_client.post(
        "/jwt/refresh/", json={"refresh_token": tokens["refresh_token"]}
    )
    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid refresh token"


@pytest.mark.asyncio
async def test_revoked_session_invalidates_access_token_immediately(async_client):
    user_id, _username, tokens = await _register(async_client)
    sessions = await _fetch_sessions(user_id)
    sid = sessions[0].id

    delete_response = await async_client.delete(f"/jwt/sessions/{sid}", headers=_auth(tokens))
    assert delete_response.status_code == 204, delete_response.text

    me = await async_client.get("/jwt/users/me/", headers=_auth(tokens))
    assert me.status_code == 401
    assert me.json()["detail"] == "Invalid token"

    refresh = await async_client.post(
        "/jwt/refresh/", json={"refresh_token": tokens["refresh_token"]}
    )
    assert refresh.status_code == 401
    assert refresh.json()["detail"] == "Invalid refresh token"


@pytest.mark.asyncio
async def test_list_sessions_paginates_and_hides_inactive(async_client):
    user_id, username, tokens = await _register(async_client)
    await _login(async_client, username)
    third = await _login(async_client, username)
    sessions = await _fetch_sessions(user_id)
    assert len(sessions) == 3

    headers = _auth(third)
    page_one = await async_client.get("/jwt/sessions/?limit=2&offset=0", headers=headers)
    assert page_one.status_code == 200, page_one.text
    data = page_one.json()
    assert data["total"] == 3
    assert data["limit"] == 2
    assert data["offset"] == 0
    assert [item["id"] for item in data["items"]] == [sessions[2].id, sessions[1].id]
    assert [item["is_current"] for item in data["items"]] == [True, False]

    page_two = await async_client.get("/jwt/sessions/?limit=2&offset=2", headers=headers)
    assert page_two.status_code == 200
    assert [item["id"] for item in page_two.json()["items"]] == [sessions[0].id]

    # Revoked and expired sessions disappear from the active list.
    await _update_session(sessions[0].id, revoked_at=utc_now())
    await _update_session(sessions[1].id, expires_at=utc_now() - timedelta(minutes=1))
    active = await async_client.get("/jwt/sessions/", headers=headers)
    assert active.status_code == 200
    assert active.json()["total"] == 1
    assert [item["id"] for item in active.json()["items"]] == [sessions[2].id]

    # Other users never see these sessions.
    _other_id, _other_username, other_tokens = await _register(async_client)
    other = await async_client.get("/jwt/sessions/", headers=_auth(other_tokens))
    assert other.status_code == 200
    assert other.json()["total"] == 1
    assert [item["is_current"] for item in other.json()["items"]] == [True]

    for query in ("limit=0", "limit=101", "offset=-1"):
        invalid = await async_client.get(f"/jwt/sessions/?{query}", headers=headers)
        assert invalid.status_code == 422, (query, invalid.text)


@pytest.mark.asyncio
async def test_delete_session_rules(async_client):
    user_a_id, username_a, tokens_a = await _register(async_client)
    login_a = await _login(async_client, username_a)
    sessions_a = await _fetch_sessions(user_a_id)
    first_sid, second_sid = sessions_a[0].id, sessions_a[1].id

    user_b_id, _username_b, tokens_b = await _register(async_client)
    sessions_b = await _fetch_sessions(user_b_id)

    # A session of another user is not found and stays active.
    foreign = await async_client.delete(
        f"/jwt/sessions/{sessions_b[0].id}", headers=_auth(tokens_a)
    )
    assert foreign.status_code == 404, foreign.text
    assert foreign.json()["detail"] == "Session not found"
    assert (await _fetch_sessions(user_b_id))[0].revoked_at is None

    missing = await async_client.delete("/jwt/sessions/999999", headers=_auth(tokens_a))
    assert missing.status_code == 404

    # Revoke the other session; repeating returns 404.
    revoked = await async_client.delete(f"/jwt/sessions/{second_sid}", headers=_auth(tokens_a))
    assert revoked.status_code == 204, revoked.text
    repeat = await async_client.delete(f"/jwt/sessions/{second_sid}", headers=_auth(tokens_a))
    assert repeat.status_code == 404

    listed = await async_client.get("/jwt/sessions/", headers=_auth(tokens_a))
    assert [item["id"] for item in listed.json()["items"]] == [first_sid]

    second_refresh = await async_client.post(
        "/jwt/refresh/", json={"refresh_token": login_a["refresh_token"]}
    )
    assert second_refresh.status_code == 401

    # Revoking the current session invalidates the token used for the request.
    current = await async_client.delete(f"/jwt/sessions/{first_sid}", headers=_auth(tokens_a))
    assert current.status_code == 204
    assert (await async_client.get("/jwt/users/me/", headers=_auth(tokens_a))).status_code == 401

    unauth = await async_client.delete(f"/jwt/sessions/{first_sid}")
    assert unauth.status_code == 403
    assert unauth.json()["detail"] == "Not authenticated"


@pytest.mark.asyncio
async def test_logout_revokes_all_sessions(async_client):
    user_id, username, tokens_one = await _register(async_client)
    tokens_two = await _login(async_client, username)

    logout = await async_client.post("/jwt/logout/", headers=_auth(tokens_two))
    assert logout.status_code == 204, logout.text

    sessions = await _fetch_sessions(user_id)
    assert len(sessions) == 2
    assert all(session.revoked_at is not None for session in sessions)

    for tokens in (tokens_one, tokens_two):
        refresh = await async_client.post(
            "/jwt/refresh/", json={"refresh_token": tokens["refresh_token"]}
        )
        assert refresh.status_code == 401
        assert refresh.json()["detail"] == "Invalid refresh token"
        me = await async_client.get("/jwt/users/me/", headers=_auth(tokens))
        assert me.status_code == 401
        assert me.json()["detail"] == "Invalid token"

    sessions_list = await async_client.get("/jwt/sessions/", headers=_auth(tokens_one))
    assert sessions_list.status_code == 401


@pytest.mark.asyncio
async def test_password_change_revokes_sessions(async_client):
    user_id, username, tokens = await _register(async_client)
    await _login(async_client, username)
    assert len(await _fetch_sessions(user_id)) == 2

    response = await async_client.patch(
        f"/api/v1/users/{user_id}",
        data={"password": "new_test_password", "current_password": "test_password"},
        headers=_auth(tokens),
    )
    assert response.status_code == 200, response.text

    sessions = await _fetch_sessions(user_id)
    assert all(session.revoked_at is not None for session in sessions)
    assert (await async_client.get("/jwt/users/me/", headers=_auth(tokens))).status_code == 401


@pytest.mark.asyncio
async def test_status_change_revokes_sessions(async_client, get_async_session):
    admin_username = await _create_admin(get_async_session)
    admin_tokens = await _login(async_client, admin_username)
    target_id, target_username, target_tokens = await _register(async_client)
    await _login(async_client, target_username)

    response = await async_client.patch(
        f"/api/v1/users/{target_id}/status",
        json={"status": "banned"},
        headers=_auth(admin_tokens),
    )
    assert response.status_code == 200, response.text

    sessions = await _fetch_sessions(target_id)
    assert len(sessions) == 2
    assert all(session.revoked_at is not None for session in sessions)
    assert (
        await async_client.get("/jwt/users/me/", headers=_auth(target_tokens))
    ).status_code == 401


@pytest.mark.asyncio
async def test_soft_delete_revokes_sessions(async_client):
    user_id, _username, tokens = await _register(async_client)
    await _login(async_client, _username)

    response = await async_client.delete(f"/api/v1/users/{user_id}", headers=_auth(tokens))
    assert response.status_code == 204, response.text

    sessions = await _fetch_sessions(user_id)
    assert len(sessions) == 2
    assert all(session.revoked_at is not None for session in sessions)
