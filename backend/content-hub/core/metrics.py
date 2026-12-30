"""Low-cardinality Prometheus metrics for HTTP traffic and database pool state."""

import re
import threading
import time
from collections.abc import Awaitable, Callable

from fastapi import APIRouter, Request, Response

from core.models import db_helper

HTTP_BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0)
PROMETHEUS_CONTENT_TYPE = "text/plain; version=0.0.4; charset=utf-8"

_lock = threading.Lock()
_http_requests: dict[tuple[str, str, str], int] = {}
_http_duration_count: dict[tuple[str, str], int] = {}
_http_duration_sum: dict[tuple[str, str], float] = {}
_http_duration_buckets: dict[tuple[str, str], list[int]] = {}

router = APIRouter(tags=["Metrics"])


def reset_metrics() -> None:
    """Clear collected HTTP metrics (used by tests)."""
    with _lock:
        _http_requests.clear()
        _http_duration_count.clear()
        _http_duration_sum.clear()
        _http_duration_buckets.clear()


def _escape_label(value: str) -> str:
    return value.replace("\\", "\\\\").replace("\n", "\\n").replace('"', '\\"')


def _labels(**values: str) -> str:
    return ",".join(f'{key}="{_escape_label(value)}"' for key, value in values.items())


def record_http_request(
    method: str, route: str, status_code: int, duration_seconds: float
) -> None:
    method_label = method.upper()
    status_label = str(status_code)
    duration = max(0.0, duration_seconds)
    with _lock:
        key = (method_label, route, status_label)
        _http_requests[key] = _http_requests.get(key, 0) + 1
        hist_key = (method_label, route)
        _http_duration_count[hist_key] = _http_duration_count.get(hist_key, 0) + 1
        _http_duration_sum[hist_key] = _http_duration_sum.get(hist_key, 0.0) + duration
        buckets = _http_duration_buckets.get(hist_key)
        if buckets is None:
            buckets = [0] * (len(HTTP_BUCKETS) + 1)
            _http_duration_buckets[hist_key] = buckets
        for index, bound in enumerate(HTTP_BUCKETS):
            if duration <= bound:
                buckets[index] += 1
                break
        else:
            buckets[len(HTTP_BUCKETS)] += 1


def _db_pool_values() -> dict[str, float]:
    values = {"size": 0.0, "checked_out": 0.0, "checked_in": 0.0, "overflow": 0.0}
    try:
        pool = db_helper.engine.pool
        for key, attribute in (
            ("size", "size"),
            ("checked_out", "checkedout"),
            ("checked_in", "checkedin"),
            ("overflow", "overflow"),
        ):
            getter = getattr(pool, attribute, None)
            if callable(getter):
                raw_value = getter()
                if isinstance(raw_value, (int, float)):
                    values[key] = max(0.0, float(raw_value))
    except Exception:
        # Pool introspection is best-effort; the endpoint must still respond.
        pass
    return values


def _format_number(value: float) -> str:
    if value.is_integer():
        return str(int(value))
    return f"{value:g}"


def render_metrics() -> str:
    with _lock:
        requests = sorted(_http_requests.items())
        duration_counts = sorted(_http_duration_count.items())
        duration_sums = dict(_http_duration_sum)
        duration_buckets = {key: list(value) for key, value in _http_duration_buckets.items()}
    pool = _db_pool_values()

    lines: list[str] = [
        "# HELP content_hub_up Whether the Content Hub API process is up.",
        "# TYPE content_hub_up gauge",
        "content_hub_up 1",
        "",
        "# HELP content_hub_http_requests_total Total HTTP requests handled.",
        "# TYPE content_hub_http_requests_total counter",
    ]
    for (method, route, status), count in requests:
        labels = _labels(method=method, route=route, status=status)
        lines.append(f"content_hub_http_requests_total{{{labels}}} {count}")
    lines.extend(
        [
            "",
            "# HELP content_hub_http_request_duration_seconds HTTP request duration in seconds.",
            "# TYPE content_hub_http_request_duration_seconds histogram",
        ]
    )
    for (method, route), count in duration_counts:
        labels = _labels(method=method, route=route)
        buckets = duration_buckets.get((method, route), [0] * (len(HTTP_BUCKETS) + 1))
        running = 0
        for index, bound in enumerate(HTTP_BUCKETS):
            running += buckets[index]
            lines.append(
                "content_hub_http_request_duration_seconds_bucket"
                f"{{{_labels(method=method, route=route, le=str(bound))}}} {running}"
            )
        running += buckets[len(HTTP_BUCKETS)]
        lines.append(
            "content_hub_http_request_duration_seconds_bucket"
            f"{{{_labels(method=method, route=route, le='+Inf')}}} {running}"
        )
        lines.append(
            f"content_hub_http_request_duration_seconds_sum{{{labels}}} {duration_sums.get((method, route), 0.0):g}"
        )
        lines.append(f"content_hub_http_request_duration_seconds_count{{{labels}}} {count}")
    lines.extend(
        [
            "",
            "# HELP content_hub_db_pool_size SQLAlchemy pool size.",
            "# TYPE content_hub_db_pool_size gauge",
        ]
    )
    lines.append(f"content_hub_db_pool_size {_format_number(pool['size'])}")
    lines.append(
        "# HELP content_hub_db_pool_checked_out Checked out database connections.\n"
        "# TYPE content_hub_db_pool_checked_out gauge\n"
        f"content_hub_db_pool_checked_out {_format_number(pool['checked_out'])}"
    )
    lines.append(
        "# HELP content_hub_db_pool_checked_in Idle database connections in the pool.\n"
        "# TYPE content_hub_db_pool_checked_in gauge\n"
        f"content_hub_db_pool_checked_in {_format_number(pool['checked_in'])}"
    )
    lines.append(
        "# HELP content_hub_db_pool_overflow Overflow database connections in use.\n"
        "# TYPE content_hub_db_pool_overflow gauge\n"
        f"content_hub_db_pool_overflow {_format_number(pool['overflow'])}"
    )
    lines.append("")
    return "\n".join(lines)


_ROUTE_CONVERTER_RE = re.compile(r"\{([^}:]+):[^}]+\}")


def _route_template(request: Request) -> str:
    """Return a low-cardinality path template for the matched route."""
    route = request.scope.get("route")
    route_path = getattr(route, "path", None)
    if not route_path:
        return "unmatched"
    normalized = _ROUTE_CONVERTER_RE.sub(r"{\1}", route_path)
    template_parts = [part for part in normalized.split("/") if part]
    actual = request.scope.get("path", request.url.path)
    actual_parts = [part for part in actual.split("/") if part]
    if not template_parts:
        return actual if actual.startswith("/") else f"/{actual}"
    prefix_parts = actual_parts[: max(0, len(actual_parts) - len(template_parts))]
    prefix = "/" + "/".join(prefix_parts) if prefix_parts else ""
    return f"{prefix}{normalized}"


async def metrics_middleware(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    if request.url.path == "/metrics":
        return await call_next(request)
    started_at = time.perf_counter()
    status_code = 500
    try:
        response = await call_next(request)
        status_code = response.status_code
        return response
    finally:
        duration = time.perf_counter() - started_at
        record_http_request(request.method, _route_template(request), status_code, duration)


@router.get("/metrics", include_in_schema=False)
async def metrics_endpoint() -> Response:
    return Response(content=render_metrics(), media_type=PROMETHEUS_CONTENT_TYPE)
