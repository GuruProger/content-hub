import json
from typing import Any

import pytest
from fastapi import FastAPI, Request

from core.middleware import (
    MAX_REQUEST_BODY_BYTES,
    REQUEST_BODY_TOO_LARGE_DETAIL,
    RequestBodySizeLimitMiddleware,
)
from main import app


def _scope(
    *,
    method: str = "POST",
    path: str = "/jwt/register/",
    headers: list[tuple[bytes, bytes]] | None = None,
) -> dict[str, Any]:
    return {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "root_path": "",
        "headers": [(b"host", b"test"), *(headers or [])],
        "client": ("127.0.0.1", 12345),
        "server": ("test", 80),
        "state": {},
    }


async def _call_asgi(
    asgi_app: Any,
    scope: dict[str, Any],
    incoming: list[dict[str, Any]] | None = None,
) -> tuple[int | None, bytes]:
    messages = list(incoming or [])
    sent: list[dict[str, Any]] = []

    async def receive() -> dict[str, Any]:
        if messages:
            return messages.pop(0)
        return {"type": "http.disconnect"}

    async def send(message: dict[str, Any]) -> None:
        sent.append(message)

    await asgi_app(scope, receive, send)

    status = next(
        (
            message["status"]
            for message in sent
            if message["type"] == "http.response.start"
        ),
        None,
    )
    body = b"".join(
        message.get("body", b"")
        for message in sent
        if message["type"] == "http.response.body"
    )
    return status, body


@pytest.mark.asyncio
async def test_oversized_unauthenticated_request_returns_413(async_client):
    response = await async_client.patch(
        "/api/v1/users/1",
        content=b"x" * (MAX_REQUEST_BODY_BYTES + 1),
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 413, response.text
    assert response.json() == {"detail": REQUEST_BODY_TOO_LARGE_DETAIL}


@pytest.mark.asyncio
async def test_oversized_content_length_rejected_without_reading_body():
    scope = _scope(
        method="PATCH",
        path="/api/v1/users/1",
        headers=[
            (b"content-length", str(MAX_REQUEST_BODY_BYTES + 1).encode()),
            (b"content-type", b"application/json"),
        ],
    )
    receive_called = False

    async def receive() -> dict[str, Any]:
        nonlocal receive_called
        receive_called = True
        return {"type": "http.request", "body": b"", "more_body": False}

    sent: list[dict[str, Any]] = []

    async def send(message: dict[str, Any]) -> None:
        sent.append(message)

    await app(scope, receive, send)

    assert receive_called is False
    status = next(
        message["status"]
        for message in sent
        if message["type"] == "http.response.start"
    )
    body = b"".join(
        message.get("body", b"")
        for message in sent
        if message["type"] == "http.response.body"
    )
    assert status == 413
    assert json.loads(body) == {"detail": REQUEST_BODY_TOO_LARGE_DETAIL}


@pytest.mark.asyncio
async def test_chunked_raw_asgi_body_over_limit_returns_413():
    chunk = b"x" * (1024 * 1024)
    incoming = [
        {"type": "http.request", "body": chunk, "more_body": True}
        for _ in range(10)
    ]
    incoming.append({"type": "http.request", "body": chunk, "more_body": False})

    status, body = await _call_asgi(
        app,
        _scope(
            method="POST",
            path="/jwt/register/",
            headers=[(b"content-type", b"application/json")],
        ),
        incoming,
    )

    assert status == 413
    assert json.loads(body) == {"detail": REQUEST_BODY_TOO_LARGE_DETAIL}


@pytest.mark.asyncio
async def test_chunked_body_within_limit_is_buffered_and_replayed():
    custom_app = FastAPI()
    custom_app.add_middleware(RequestBodySizeLimitMiddleware, max_body_size=8)

    @custom_app.post("/echo")
    async def echo(request: Request) -> dict[str, str]:
        return {"body": (await request.body()).decode()}

    status, body = await _call_asgi(
        custom_app,
        _scope(
            method="POST",
            path="/echo",
            headers=[(b"content-type", b"text/plain")],
        ),
        [
            {"type": "http.request", "body": b"hello", "more_body": True},
            {"type": "http.request", "body": b"!!!", "more_body": False},
        ],
    )

    assert status == 200
    assert json.loads(body) == {"body": "hello!!!"}

    over_status, over_body = await _call_asgi(
        custom_app,
        _scope(
            method="POST",
            path="/echo",
            headers=[(b"content-type", b"text/plain")],
        ),
        [
            {"type": "http.request", "body": b"12345", "more_body": True},
            {"type": "http.request", "body": b"6789", "more_body": False},
        ],
    )
    assert over_status == 413
    assert json.loads(over_body) == {"detail": REQUEST_BODY_TOO_LARGE_DETAIL}


@pytest.mark.asyncio
async def test_http_disconnect_before_body_is_forwarded():
    status, _ = await _call_asgi(
        app,
        _scope(method="GET", path="/health"),
        [{"type": "http.disconnect"}],
    )
    assert status == 200
