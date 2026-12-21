import pytest
from httpx import ASGITransport, AsyncClient

from core.config import (
    DEFAULT_CORS_ORIGINS,
    Settings,
    parse_cors_origins,
    settings,
)
from main import create_app


def test_parse_cors_origins_splits_and_strips():
    assert parse_cors_origins(
        "http://localhost:3000, https://app.example.com ,, "
    ) == ["http://localhost:3000", "https://app.example.com"]


def test_parse_cors_origins_empty_values():
    assert parse_cors_origins("") == []
    assert parse_cors_origins(None) == []
    assert parse_cors_origins(" , , ") == []


def test_default_cors_origins():
    assert parse_cors_origins(DEFAULT_CORS_ORIGINS) == [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]


def test_token_ttl_defaults():
    assert Settings.model_fields["access_token_expire_minutes"].default == 10
    assert Settings.model_fields["refresh_token_expire_days"].default == 7


def test_settings_override_cors_and_ttl():
    custom = Settings(
        cors_origins=" https://one.example.com , https://two.example.com ",
        access_token_expire_minutes=15,
        refresh_token_expire_days=2,
    )
    assert custom.cors_origins_list == [
        "https://one.example.com",
        "https://two.example.com",
    ]
    assert custom.access_token_expire_minutes == 15
    assert custom.refresh_token_expire_days == 2


@pytest.mark.asyncio
async def test_cors_headers_for_allowed_and_disallowed_origin(async_client):
    allowed = await async_client.get(
        "/api/v1/articles/suggested/",
        headers={"Origin": "http://localhost:3000"},
    )
    assert allowed.status_code == 200
    assert allowed.headers.get("access-control-allow-origin") == (
        "http://localhost:3000"
    )

    preflight = await async_client.options(
        "/api/v1/articles/suggested/",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert preflight.status_code == 200
    assert preflight.headers.get("access-control-allow-origin") == (
        "http://localhost:3000"
    )

    disallowed = await async_client.get(
        "/api/v1/articles/suggested/",
        headers={"Origin": "https://evil.example"},
    )
    assert disallowed.status_code == 200
    assert "access-control-allow-origin" not in disallowed.headers


@pytest.mark.asyncio
async def test_cors_middleware_uses_configured_origins(monkeypatch):
    monkeypatch.setattr(settings, "cors_origins", "https://app.example.com")
    custom_app = create_app()
    async with AsyncClient(
        transport=ASGITransport(app=custom_app), base_url="http://test"
    ) as client:
        allowed = await client.options(
            "/api/v1/articles/suggested/",
            headers={
                "Origin": "https://app.example.com",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert allowed.status_code == 200
        assert allowed.headers.get("access-control-allow-origin") == (
            "https://app.example.com"
        )

        disallowed = await client.options(
            "/api/v1/articles/suggested/",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert "access-control-allow-origin" not in disallowed.headers
