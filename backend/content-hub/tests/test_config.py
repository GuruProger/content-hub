import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import PostgresDsn, ValidationError
from sqlalchemy.engine import make_url

from core.config import (
    DEFAULT_CORS_ORIGINS,
    Settings,
    parse_cors_origins,
    settings,
)
from main import create_app
from utils.db_url import build_postgres_db_url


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
    custom = Settings(  # pyright: ignore[reportCallIssue]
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


def test_env_only_settings_without_env_file(monkeypatch):
    monkeypatch.setenv("POSTGRES_DB", "env_db")
    monkeypatch.setenv("POSTGRES_USER", "env_user")
    monkeypatch.setenv("POSTGRES_PASSWORD", "env_password")
    monkeypatch.setenv("POSTGRES_HOST", "db.example.com")
    monkeypatch.setenv("POSTGRES_PORT", "5433")
    for name in (
        "TEST_POSTGRES_DB",
        "TEST_POSTGRES_USER",
        "TEST_POSTGRES_PASSWORD",
        "TEST_POSTGRES_HOST",
        "TEST_POSTGRES_PORT",
        "BACKEND_PORT",
    ):
        monkeypatch.delenv(name, raising=False)

    custom = Settings(_env_file=None)  # pyright: ignore[reportCallIssue]

    parsed = make_url(str(custom.db.url))
    assert parsed.host == "db.example.com"
    assert parsed.port == 5433
    assert parsed.database == "env_db"
    assert custom.run.port == 8000
    with pytest.raises(ValueError, match="TEST_POSTGRES"):
        _ = custom.db.test_url


def test_settings_requires_postgres_env(monkeypatch):
    for name in (
        "POSTGRES_DB",
        "POSTGRES_USER",
        "POSTGRES_PASSWORD",
        "POSTGRES_HOST",
        "POSTGRES_PORT",
        "TEST_POSTGRES_DB",
        "TEST_POSTGRES_USER",
        "TEST_POSTGRES_PASSWORD",
        "TEST_POSTGRES_HOST",
        "TEST_POSTGRES_PORT",
        "BACKEND_PORT",
    ):
        monkeypatch.delenv(name, raising=False)

    with pytest.raises(ValidationError) as exc_info:
        Settings(_env_file=None)  # pyright: ignore[reportCallIssue]

    errors = {error["loc"][0] for error in exc_info.value.errors()}
    assert {"postgres_db", "postgres_user", "postgres_password"} <= errors


def test_backend_port_validated(monkeypatch):
    monkeypatch.setenv("POSTGRES_DB", "env_db")
    monkeypatch.setenv("POSTGRES_USER", "env_user")
    monkeypatch.setenv("POSTGRES_PASSWORD", "env_password")
    monkeypatch.setenv("BACKEND_PORT", "not-a-number")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)  # pyright: ignore[reportCallIssue]

    monkeypatch.setenv("BACKEND_PORT", "9000")
    assert Settings(_env_file=None).run.port == 9000  # pyright: ignore[reportCallIssue]


def test_db_url_escapes_special_characters():
    username = "user@name:test"
    password = "p@ss:w/rd#1%"
    url = build_postgres_db_url(
        user=username,
        password=password,
        host="db.example.com",
        port=5432,
        database="content-hub",
    )
    parsed = make_url(url)
    assert parsed.username == username
    assert parsed.password == password
    assert parsed.host == "db.example.com"
    assert parsed.database == "content-hub"
    assert PostgresDsn(url)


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


def test_disable_auth_rejected_in_production(monkeypatch):
    monkeypatch.setattr(settings, "disable_auth", True)
    monkeypatch.setattr(settings, "app_env", "production")
    with pytest.raises(RuntimeError, match="DISABLE_AUTH"):
        create_app()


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
