import logging
import re

import pytest
from httpx import ASGITransport, AsyncClient

from main import create_app


@pytest.mark.asyncio
async def test_request_id_echoed_and_logged(async_client, caplog):
    with caplog.at_level(logging.INFO):
        response = await async_client.get(
            "/health",
            headers={"X-Request-ID": "req-123_abc.def"},
        )

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "req-123_abc.def"
    assert "request_id=req-123_abc.def" in caplog.text


@pytest.mark.asyncio
async def test_request_id_generated_when_missing(async_client, caplog):
    with caplog.at_level(logging.INFO):
        response = await async_client.get("/health")

    request_id = response.headers["X-Request-ID"]
    assert re.fullmatch(r"[0-9a-f]{32}", request_id)
    assert f"request_id={request_id}" in caplog.text


@pytest.mark.parametrize("bad_id", ["bad id!", "x" * 65, "invalid/header", ""])
@pytest.mark.asyncio
async def test_invalid_request_id_is_replaced(async_client, bad_id):
    response = await async_client.get(
        "/health",
        headers={"X-Request-ID": bad_id},
    )

    request_id = response.headers["X-Request-ID"]
    assert request_id != bad_id
    assert re.fullmatch(r"[0-9a-f]{32}", request_id)


@pytest.mark.asyncio
async def test_unhandled_error_includes_request_id_header_and_log(caplog):
    custom_app = create_app()

    @custom_app.get("/_boom")
    async def boom():
        raise RuntimeError("sensitive internal details")

    with caplog.at_level(logging.ERROR):
        async with AsyncClient(
            transport=ASGITransport(app=custom_app, raise_app_exceptions=False),
            base_url="http://test",
        ) as client:
            response = await client.get(
                "/_boom",
                headers={"X-Request-ID": "error-req-1"},
            )

    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error"}
    assert response.headers["X-Request-ID"] == "error-req-1"
    assert "request_id=error-req-1" in caplog.text
    assert caplog.text.count("Traceback (most recent call last)") == 1
