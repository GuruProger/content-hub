from uuid import uuid4

import pytest

from api.auth.auth_utils import decode_jwt


def _unique(prefix: str, length: int = 8) -> str:
    return f"{prefix}_{uuid4().hex[:length]}"


def _long_username(length: int) -> str:
    base = f"u{uuid4().hex}"
    return (base + "x" * length)[:length]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "overrides,expected_status",
    [
        ({"username": "x"}, 422),
        ({"username": _long_username(2)}, 201),
        ({"username": _long_username(50)}, 201),
        ({"username": _long_username(51)}, 422),
        ({"password": "1234567"}, 422),
        ({"password": "12345678"}, 201),
        ({"password": "p" * 30}, 201),
        ({"password": "p" * 31}, 422),
        ({"password": "😀" * 18 + "aaa"}, 422),
        ({"password": "😀" * 18}, 201),
        ({"email": f"{uuid4().hex}@example.com"}, 201),
        ({"email": f"{uuid4().hex}{'a' * 6}@example.com"}, 201),
        ({"email": f"{uuid4().hex}{'a' * 7}@example.com"}, 422),
    ],
)
async def test_jwt_register_validation_bounds(
    async_client, overrides, expected_status
):
    payload = {
        "username": _unique("reg"),
        "email": f"{uuid4().hex}@example.com",
        "password": "secure_password",
    }
    payload.update(overrides)
    response = await async_client.post("/jwt/register/", json=payload)
    assert response.status_code == expected_status, response.text


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "username",
    [
        "dev",
        "DEV",
        "deleted_someone",
        "DELETED_someone",
        "bad name",
        "bad@name",
        "bad/name",
        "имя",
    ],
)
async def test_register_rejects_reserved_and_invalid_usernames(
    async_client, username
):
    response = await async_client.post(
        "/jwt/register/",
        json={
            "username": username,
            "email": f"{uuid4().hex}@example.com",
            "password": "secure_password",
        },
    )
    assert response.status_code == 422, response.text


@pytest.mark.asyncio
async def test_register_lowercases_username_and_email_and_login_normalizes(
    async_client,
):
    suffix = uuid4().hex[:8]
    raw_username = f"MixedUser_{suffix}"
    raw_email = f"Mixed_{suffix}@Example.COM"
    response = await async_client.post(
        "/jwt/register/",
        json={
            "username": raw_username,
            "email": raw_email,
            "password": "secure_password",
        },
    )
    assert response.status_code == 201, response.text
    token = response.json()["access_token"]
    user_id = int(decode_jwt(token)["sub"])

    me_response = await async_client.get(
        "/jwt/users/me/",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert me_response.status_code == 200, me_response.text
    me = me_response.json()
    assert me["username"] == raw_username.lower()
    assert me["email"] == raw_email.lower()

    profile = await async_client.get(f"/api/v1/users/{user_id}")
    assert profile.status_code == 200, profile.text
    assert profile.json()["username"] == raw_username.lower()

    login = await async_client.post(
        "/jwt/login/",
        data={"username": raw_username.upper(), "password": "secure_password"},
    )
    assert login.status_code == 200, login.text


@pytest.mark.asyncio
async def test_duplicate_registration_endpoint_removed(async_client):
    response = await async_client.post(
        "/api/v1/users/",
        data={
            "username": _unique("reg"),
            "email": f"{uuid4().hex}@example.com",
            "password": "secure_password",
        },
    )
    assert response.status_code in (404, 405), response.text


@pytest.mark.asyncio
async def test_register_conflict_on_duplicate_username_or_email(
    async_client,
):
    username = _unique("dup")
    email = f"{uuid4().hex}@example.com"
    created = await async_client.post(
        "/jwt/register/",
        json={
            "username": username,
            "email": email,
            "password": "secure_password",
        },
    )
    assert created.status_code == 201, created.text

    duplicate_username = await async_client.post(
        "/jwt/register/",
        json={
            "username": username,
            "email": f"{uuid4().hex}@example.com",
            "password": "secure_password",
        },
    )
    assert duplicate_username.status_code == 409
    assert (
        duplicate_username.json()["detail"]
        == "Username or email already exists."
    )

    duplicate_email = await async_client.post(
        "/jwt/register/",
        json={
            "username": _unique("dup"),
            "email": email,
            "password": "secure_password",
        },
    )
    assert duplicate_email.status_code == 409
    assert (
        duplicate_email.json()["detail"]
        == "Username or email already exists."
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "field,value",
    [
        ("username", "x"),
        ("username", "u" * 51),
        ("username", "dev"),
        ("username", "deleted_someone"),
        ("username", "bad name"),
        ("email", f"{uuid4().hex}{'a' * 7}@example.com"),
        ("bio", "b" * 1001),
        ("password", "1234567"),
        ("password", "p" * 31),
        ("password", "😀" * 18 + "aaa"),
    ],
)
async def test_patch_user_validation_limits(async_client, field, value):
    username = _unique("patch")
    email = f"{uuid4().hex}@example.com"
    password = "secure_password"
    created = await async_client.post(
        "/jwt/register/",
        json={"username": username, "email": email, "password": password},
    )
    assert created.status_code == 201, created.text
    user_id = int(decode_jwt(created.json()["access_token"])["sub"])

    login = await async_client.post(
        "/jwt/login/",
        data={"username": username, "password": password},
    )
    assert login.status_code == 200, login.text
    response = await async_client.patch(
        f"/api/v1/users/{user_id}",
        data={field: value},
        headers={"Authorization": f"Bearer {login.json()['access_token']}"},
    )
    assert response.status_code == 422, response.text


def _assert_sanitized_validation_detail(response, secret: str) -> None:
    assert response.status_code == 422, response.text
    assert secret not in response.text
    detail = response.json()["detail"]
    assert isinstance(detail, list) and detail, response.text
    for error in detail:
        assert set(error) == {"loc", "msg", "type"}, error


@pytest.mark.asyncio
async def test_register_validation_errors_omit_request_input(async_client):
    secret_password = "😀" * 18 + "aaa"
    response = await async_client.post(
        "/jwt/register/",
        json={
            "username": _unique("reg"),
            "email": f"{uuid4().hex}@example.com",
            "password": secret_password,
        },
    )
    _assert_sanitized_validation_detail(response, secret_password)

    missing_secret = "MissingFieldSecret123"
    missing = await async_client.post(
        "/jwt/register/",
        json={"username": _unique("miss"), "password": missing_secret},
    )
    _assert_sanitized_validation_detail(missing, missing_secret)


@pytest.mark.asyncio
async def test_patch_user_validation_error_omits_request_input(async_client):
    username = _unique("redact")
    email = f"{uuid4().hex}@example.com"
    password = "secure_password"
    created = await async_client.post(
        "/jwt/register/",
        json={"username": username, "email": email, "password": password},
    )
    assert created.status_code == 201, created.text
    user_id = int(decode_jwt(created.json()["access_token"])["sub"])
    login = await async_client.post(
        "/jwt/login/",
        data={"username": username, "password": password},
    )
    assert login.status_code == 200, login.text

    secret_password = "😀" * 18 + "aaa"
    response = await async_client.patch(
        f"/api/v1/users/{user_id}",
        data={"password": secret_password},
        headers={"Authorization": f"Bearer {login.json()['access_token']}"},
    )
    _assert_sanitized_validation_detail(response, secret_password)
