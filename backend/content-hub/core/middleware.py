from collections.abc import Awaitable, Callable
from typing import Any

from starlette.requests import Headers
from starlette.responses import JSONResponse

MAX_REQUEST_BODY_BYTES = 10 * 1024 * 1024
REQUEST_BODY_TOO_LARGE_DETAIL = "Request body too large"

ASGIReceive = Callable[[], Awaitable[dict[str, Any]]]
ASGISend = Callable[[dict[str, Any]], Awaitable[None]]


class RequestBodySizeLimitMiddleware:
    """Reject request bodies larger than ``max_body_size`` before route handling.

    A declared ``Content-Length`` above the limit is rejected without reading
    the body. Requests without ``Content-Length`` (for example chunked
    uploads) are buffered up to the limit and replayed to the wrapped app.
    """

    def __init__(
        self,
        app: Callable[..., Awaitable[None]],
        *,
        max_body_size: int = MAX_REQUEST_BODY_BYTES,
    ) -> None:
        self.app = app
        self.max_body_size = max_body_size

    async def __call__(
        self,
        scope: dict[str, Any],
        receive: ASGIReceive,
        send: ASGISend,
    ) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        content_length = headers.get("content-length")
        if content_length is not None:
            try:
                declared_length = int(content_length)
            except ValueError:
                declared_length = None
            if declared_length is not None and declared_length > self.max_body_size:
                await self._send_too_large(scope, receive, send)
                return
            await self.app(scope, receive, send)
            return

        body = bytearray()
        while True:
            message = await receive()
            message_type = message.get("type")
            if message_type == "http.disconnect":
                disconnect_message = message

                async def disconnected_receive() -> dict[str, Any]:
                    return disconnect_message

                await self.app(scope, disconnected_receive, send)
                return
            if message_type != "http.request":
                continue
            chunk = message.get("body", b"")
            if chunk:
                body.extend(chunk)
                if len(body) > self.max_body_size:
                    await self._send_too_large(scope, receive, send)
                    return
            if not message.get("more_body", False):
                break

        buffered_body = bytes(body)
        replay_pending = True

        async def replay_receive() -> dict[str, Any]:
            nonlocal replay_pending
            if replay_pending:
                replay_pending = False
                return {
                    "type": "http.request",
                    "body": buffered_body,
                    "more_body": False,
                }
            return await receive()

        await self.app(scope, replay_receive, send)

    async def _send_too_large(
        self,
        scope: dict[str, Any],
        receive: ASGIReceive,
        send: ASGISend,
    ) -> None:
        response = JSONResponse(
            status_code=413,
            content={"detail": REQUEST_BODY_TOO_LARGE_DETAIL},
        )
        await response(scope, receive, send)
