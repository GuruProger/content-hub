import logging
import time
from collections.abc import Awaitable, Callable

from fastapi import Request, Response
from fastapi.responses import JSONResponse

request_logger = logging.getLogger("content_hub.requests")
error_logger = logging.getLogger("content_hub.errors")


def configure_logging(level: str) -> None:
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    logging.basicConfig(
        level=numeric_level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    logging.getLogger().setLevel(numeric_level)


async def request_logging_middleware(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    started_at = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        duration_ms = (time.perf_counter() - started_at) * 1000
        request_logger.error(
            "request method=%s path=%s status=%d duration_ms=%.2f",
            request.method,
            request.url.path,
            500,
            duration_ms,
        )
        raise

    duration_ms = (time.perf_counter() - started_at) * 1000
    request_logger.info(
        "request method=%s path=%s status=%d duration_ms=%.2f",
        request.method,
        request.url.path,
        response.status_code,
        duration_ms,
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
    error_logger.error(
        "Unhandled exception on %s %s",
        request.method,
        request.url.path,
        exc_info=(type(root), root, root.__traceback__),
    )
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"},
    )
