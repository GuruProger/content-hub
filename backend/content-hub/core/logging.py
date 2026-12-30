import json
import logging
import re
import time
from collections.abc import Awaitable, Callable
from contextvars import ContextVar
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import Request, Response
from fastapi.responses import JSONResponse

request_logger = logging.getLogger("content_hub.requests")
error_logger = logging.getLogger("content_hub.errors")

REQUEST_ID_HEADER = "X-Request-ID"
_REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
request_id_contextvar: ContextVar[str | None] = ContextVar("request_id", default=None)

TEXT_LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"
_JSON_EXTRA_FIELDS = ("request_id", "method", "path", "status", "duration_ms", "event")


def sanitize_request_id(raw: str | None) -> str:
    """Return a valid request id, generating a new one when absent or unsafe."""
    if raw is not None and _REQUEST_ID_PATTERN.fullmatch(raw):
        return raw
    return uuid4().hex


def get_request_id(request: Request | None = None) -> str | None:
    request_id = request_id_contextvar.get()
    if request_id:
        return request_id
    if request is not None:
        state_request_id = getattr(request.state, "request_id", None)
        if isinstance(state_request_id, str):
            return state_request_id
    return None


class JsonFormatter(logging.Formatter):
    """Render log records as single-line JSON with structured request fields."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for field in _JSON_EXTRA_FIELDS:
            if hasattr(record, field):
                payload[field] = getattr(record, field)
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False, default=str)


def configure_logging(level: str, log_format: str = "text") -> None:
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    root = logging.getLogger()
    handler = next(
        (item for item in root.handlers if getattr(item, "_content_hub_handler", False)),
        None,
    )
    if handler is None:
        handler = logging.StreamHandler()
        handler._content_hub_handler = True  # type: ignore[attr-defined]
        root.addHandler(handler)
    if log_format.lower() == "json":
        handler.setFormatter(JsonFormatter())
    else:
        handler.setFormatter(logging.Formatter(TEXT_LOG_FORMAT))
    root.setLevel(numeric_level)


async def request_id_middleware(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    request_id = sanitize_request_id(request.headers.get(REQUEST_ID_HEADER))
    request.state.request_id = request_id
    token = request_id_contextvar.set(request_id)
    try:
        response = await call_next(request)
    finally:
        request_id_contextvar.reset(token)
    response.headers[REQUEST_ID_HEADER] = request_id
    return response


async def request_logging_middleware(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    started_at = time.perf_counter()
    request_id = get_request_id(request) or "-"
    try:
        response = await call_next(request)
    except Exception:
        duration_ms = (time.perf_counter() - started_at) * 1000
        request_logger.error(
            "request method=%s path=%s status=%d duration_ms=%.2f request_id=%s",
            request.method,
            request.url.path,
            500,
            duration_ms,
            request_id,
            extra={
                "event": "http_request",
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status": 500,
                "duration_ms": round(duration_ms, 2),
            },
        )
        raise

    duration_ms = (time.perf_counter() - started_at) * 1000
    request_logger.info(
        "request method=%s path=%s status=%d duration_ms=%.2f request_id=%s",
        request.method,
        request.url.path,
        response.status_code,
        duration_ms,
        request_id,
        extra={
            "event": "http_request",
            "request_id": request_id,
            "method": request.method,
            "path": request.url.path,
            "status": response.status_code,
            "duration_ms": round(duration_ms, 2),
        },
    )
    return response


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    root: BaseException = exc
    while isinstance(root, BaseExceptionGroup) and root.exceptions:
        root = root.exceptions[0]
    # Starlette may wrap middleware exceptions in an ExceptionGroup and attach
    # it as context; log only the root cause to avoid duplicate tracebacks.
    root.__context__ = None
    root.__cause__ = None
    root.__suppress_context__ = True
    request_id = get_request_id(request)
    error_logger.error(
        "Unhandled exception on %s %s request_id=%s",
        request.method,
        request.url.path,
        request_id or "-",
        exc_info=(type(root), root, root.__traceback__),
        extra={
            "event": "unhandled_exception",
            "request_id": request_id,
            "method": request.method,
            "path": request.url.path,
        },
    )
    headers = {REQUEST_ID_HEADER: request_id} if request_id else None
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"},
        headers=headers,
    )
