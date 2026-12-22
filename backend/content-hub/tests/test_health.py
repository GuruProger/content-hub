import logging

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.exc import SQLAlchemyError

from core.models.db_helper import db_helper
from main import create_app


@pytest.mark.asyncio
async def test_health_returns_ok(async_client):
    response = await async_client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.asyncio
async def test_health_returns_503_when_database_unavailable():
    class FailingSession:
        async def execute(self, *args, **kwargs):
            raise SQLAlchemyError("database is down")

    async def failing_session():
        yield FailingSession()

    custom_app = create_app()
    custom_app.dependency_overrides[db_helper.session_getter] = failing_session
    async with AsyncClient(
        transport=ASGITransport(app=custom_app), base_url="http://test"
    ) as client:
        response = await client.get("/health")
    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}


@pytest.mark.asyncio
async def test_unhandled_exception_returns_generic_500_and_logs_traceback(caplog):
    custom_app = create_app()

    @custom_app.get("/_boom")
    async def boom():
        raise RuntimeError("sensitive internal details")

    with caplog.at_level(logging.ERROR):
        async with AsyncClient(
            transport=ASGITransport(app=custom_app, raise_app_exceptions=False),
            base_url="http://test",
        ) as client:
            response = await client.get("/_boom")

    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error"}
    assert "sensitive internal details" not in response.text
    assert "/_boom" in caplog.text
    assert "RuntimeError" in caplog.text
    assert caplog.text.count("Traceback (most recent call last)") == 1


@pytest.mark.asyncio
async def test_request_logging_has_method_path_status_duration_without_secrets(
    async_client, caplog
):
    with caplog.at_level(logging.INFO):
        response = await async_client.get(
            "/health",
            headers={"Authorization": "Bearer super-secret-token"},
        )
    assert response.status_code == 200
    assert "method=GET" in caplog.text
    assert "path=/health" in caplog.text
    assert "status=200" in caplog.text
    assert "duration_ms=" in caplog.text
    assert "super-secret-token" not in caplog.text


@pytest.mark.asyncio
async def test_article_error_handler_maps_exceptions(get_async_session):
    from fastapi import HTTPException
    from sqlalchemy.exc import IntegrityError, SQLAlchemyError

    from utils.decorators import article_error_handler

    @article_error_handler
    async def integrity_error(session):
        raise IntegrityError("stmt", {}, Exception("unique constraint"))

    @article_error_handler
    async def sqlalchemy_error(session):
        raise SQLAlchemyError("database failure")

    @article_error_handler
    async def unexpected_error(session):
        raise RuntimeError("sensitive details")

    with pytest.raises(HTTPException) as integrity:
        await integrity_error(get_async_session)
    assert integrity.value.status_code == 400
    assert integrity.value.detail == "Database integrity error"

    with pytest.raises(HTTPException) as db_error:
        await sqlalchemy_error(get_async_session)
    assert db_error.value.status_code == 500
    assert db_error.value.detail == "Database error"

    with pytest.raises(HTTPException) as unexpected:
        await unexpected_error(get_async_session)
    assert unexpected.value.status_code == 500
    assert unexpected.value.detail == "Internal server error"
