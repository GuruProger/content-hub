from uuid import uuid4

import pytest

from .conftest import async_client  # noqa: F401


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
        ({"email": f"{uuid4().hex}@example.com"}, 201),
        ({"email": f"{uuid4().hex}{'a' * 6}@example.com"}, 201),
        ({"email": f"{uuid4().hex}{'a' * 7}@example.com"}, 422),
        ({"bio": "b" * 1000}, 201),
        ({"bio": "b" * 1001}, 422),
    ],
)
async def test_users_create_validation_bounds(
    async_client, overrides, expected_status
):
    data = {
        "username": _unique("usr"),
        "email": f"{uuid4().hex}@example.com",
        "password": "secure_password",
    }
    data.update(overrides)
    response = await async_client.post("/api/v1/users/", data=data)
    assert response.status_code == expected_status, response.text


@pytest.mark.asyncio
async def test_register_and_users_conflict_on_duplicate_username_or_email(
    async_client,
):
    username = _unique("dup")
    email = f"{uuid4().hex}@example.com"
    created = await async_client.post(
        "/api/v1/users/",
        data={
            "username": username,
            "email": email,
            "password": "secure_password",
        },
    )
    assert created.status_code == 201, created.text

    duplicate_username_jwt = await async_client.post(
        "/jwt/register/",
        json={
            "username": username,
            "email": f"{uuid4().hex}@example.com",
            "password": "secure_password",
        },
    )
    assert duplicate_username_jwt.status_code == 409
    assert (
        duplicate_username_jwt.json()["detail"]
        == "Username or email already exists."
    )

    duplicate_username_users = await async_client.post(
        "/api/v1/users/",
        data={
            "username": username,
            "email": f"{uuid4().hex}@example.com",
            "password": "secure_password",
        },
    )
    assert duplicate_username_users.status_code == 409

    duplicate_email_jwt = await async_client.post(
        "/jwt/register/",
        json={
            "username": _unique("dup"),
            "email": email,
            "password": "secure_password",
        },
    )
    assert duplicate_email_jwt.status_code == 409
    assert (
        duplicate_email_jwt.json()["detail"]
        == "Username or email already exists."
    )

    duplicate_email_users = await async_client.post(
        "/api/v1/users/",
        data={
            "username": _unique("dup"),
            "email": email,
            "password": "secure_password",
        },
    )
    assert duplicate_email_users.status_code == 409


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "field,value",
    [
        ("username", "x"),
        ("username", "u" * 51),
        ("email", f"{uuid4().hex}{'a' * 7}@example.com"),
        ("bio", "b" * 1001),
        ("password", "1234567"),
        ("password", "p" * 31),
    ],
)
async def test_patch_user_validation_limits(async_client, field, value):
    username = _unique("patch")
    email = f"{uuid4().hex}@example.com"
    password = "secure_password"
    created = await async_client.post(
        "/api/v1/users/",
        data={"username": username, "email": email, "password": password},
    )
    assert created.status_code == 201, created.text
    user_id = created.json()["id"]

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
