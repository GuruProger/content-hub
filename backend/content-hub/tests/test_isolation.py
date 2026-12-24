from uuid import uuid4

import pytest

USERNAME = f"isolation_probe_{uuid4().hex[:8]}"
EMAIL = f"{USERNAME}@example.com"
PASSWORD = "isolation-pass-123"


async def _register(async_client):
    return await async_client.post(
        "/jwt/register/",
        json={
            "username": USERNAME,
            "email": EMAIL,
            "password": PASSWORD,
        },
    )


@pytest.mark.asyncio
async def test_isolation_probe_registers_user(async_client):
    response = await _register(async_client)
    assert response.status_code == 201, response.text


@pytest.mark.asyncio
async def test_isolation_probe_previous_test_rows_were_removed(async_client):
    response = await _register(async_client)
    assert response.status_code == 201, response.text
