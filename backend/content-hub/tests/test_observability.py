import json
import logging

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError

from core.config import Settings
from core.logging import JsonFormatter, configure_logging, request_logger
from core.metrics import reset_metrics
from main import create_app


def test_json_formatter_serializes_request_fields_and_errors():
    formatter = JsonFormatter()
    record = logging.LogRecord(
        name="content_hub.requests",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="request method=GET path=/health status=200 duration_ms=1.23 request_id=req-1",
        args=(),
        exc_info=None,
    )
    record.request_id = "req-1"
    record.method = "GET"
    record.path = "/health"
    record.status = 200
    record.duration_ms = 1.23

    payload = json.loads(formatter.format(record))
    assert payload["level"] == "INFO"
    assert payload["logger"] == "content_hub.requests"
    assert payload["request_id"] == "req-1"
    assert payload["method"] == "GET"
    assert payload["path"] == "/health"
    assert payload["status"] == 200
    assert payload["duration_ms"] == 1.23
    assert "timestamp" in payload
    assert "method=GET" in payload["message"]

    try:
        raise RuntimeError("boom")
    except RuntimeError:
        error_record = logging.LogRecord(
            name="content_hub.errors",
            level=logging.ERROR,
            pathname=__file__,
            lineno=1,
            msg="Unhandled exception",
            args=(),
            exc_info=__import__("sys").exc_info(),
        )
    error_payload = json.loads(formatter.format(error_record))
    assert "RuntimeError: boom" in error_payload["exception"]


def test_configure_logging_switches_formatter_between_text_and_json():
    configure_logging("INFO", "json")
    handler = next(
        h for h in logging.getLogger().handlers if getattr(h, "_content_hub_handler", False)
    )
    assert isinstance(handler.formatter, JsonFormatter)
    configure_logging("INFO", "text")
    assert not isinstance(handler.formatter, JsonFormatter)
    assert "%(asctime)s" in handler.formatter._fmt


def test_log_format_setting_is_normalized_and_validated():
    settings = Settings(
        _env_file=None,  # pyright: ignore[reportCallIssue]
        postgres_user="user",
        postgres_password="pass",
        postgres_db="db",
        log_format=" JSON ",  # pyright: ignore[reportArgumentType]
    )
    assert settings.log_format == "json"
    default_settings = Settings(
        _env_file=None,  # pyright: ignore[reportCallIssue]
        postgres_user="user",
        postgres_password="pass",
        postgres_db="db",
    )
    assert default_settings.log_format == "text"
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,  # pyright: ignore[reportCallIssue]
            postgres_user="user",
            postgres_password="pass",
            postgres_db="db",
            log_format="xml",  # pyright: ignore[reportArgumentType]
        )


@pytest.mark.asyncio
async def test_request_log_record_exposes_structured_extras(async_client, caplog):
    with caplog.at_level(logging.INFO):
        response = await async_client.get("/health", headers={"X-Request-ID": "obs-req-1"})
    assert response.status_code == 200
    records = [
        record
        for record in caplog.records
        if record.name == request_logger.name and "path=/health" in record.getMessage()
    ]
    assert records
    record = records[-1]
    assert record.request_id == "obs-req-1"
    assert record.method == "GET"
    assert record.path == "/health"
    assert record.status == 200
    assert record.duration_ms >= 0


@pytest.mark.asyncio
async def test_metrics_expose_http_histogram_counter_and_db_pool(async_client):
    reset_metrics()
    health = await async_client.get("/health", headers={"X-Request-ID": "metrics-test"})
    assert health.status_code == 200

    metrics = await async_client.get("/metrics")
    assert metrics.status_code == 200
    assert metrics.headers["content-type"].startswith("text/plain; version=0.0.4")
    body = metrics.text

    assert "content_hub_up 1" in body
    assert "# TYPE content_hub_http_requests_total counter" in body
    assert 'content_hub_http_requests_total{method="GET",route="/health",status="200"}' in body
    assert "# TYPE content_hub_http_request_duration_seconds histogram" in body
    assert (
        'content_hub_http_request_duration_seconds_bucket{method="GET",route="/health",le="+Inf"}'
        in body
    )
    assert (
        'content_hub_http_request_duration_seconds_count{method="GET",route="/health"} 1' in body
    )
    assert "content_hub_db_pool_size " in body
    assert "content_hub_db_pool_checked_out " in body
    assert "content_hub_db_pool_checked_in " in body
    assert "content_hub_db_pool_overflow " in body
    # /metrics does not instrument itself.
    assert 'route="/metrics"' not in body

    second = await async_client.get("/metrics")
    assert (
        'content_hub_http_request_duration_seconds_count{method="GET",route="/health"} 1'
        in second.text
    )


@pytest.mark.asyncio
async def test_metrics_normalize_routes_and_record_errors(async_client):
    reset_metrics()
    missing = await async_client.get("/api/v1/articles/424242")
    assert missing.status_code == 404
    unknown = await async_client.get("/definitely-missing-route-xyz")
    assert unknown.status_code == 404
    api_404 = await async_client.get("/api/v1/articles/not-a-number")
    assert api_404.status_code == 404

    custom_app = create_app()

    @custom_app.get("/_metrics_boom")
    async def boom():
        raise RuntimeError("boom")

    async with AsyncClient(
        transport=ASGITransport(app=custom_app, raise_app_exceptions=False),
        base_url="http://test",
    ) as client:
        failure = await client.get("/_metrics_boom")
        assert failure.status_code == 500
        metrics = await client.get("/metrics")

    body = metrics.text
    assert 'route="/api/v1/articles/{article_id}"' in body
    assert 'route="/definitely-missing-route-xyz"' not in body
    assert 'route="unmatched"' in body
    assert (
        'content_hub_http_requests_total{method="GET",route="/_metrics_boom",status="500"}' in body
    )
