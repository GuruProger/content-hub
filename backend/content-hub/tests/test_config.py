from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import PostgresDsn, ValidationError
from sqlalchemy.engine import make_url

from core.config import (
    DEFAULT_CORS_ORIGINS,
    DatabaseConfig,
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


def _base_settings_kwargs() -> dict[str, object]:
    return {
        "postgres_db": "db",
        "postgres_user": "user",
        "postgres_password": "password",
        "postgres_host": "localhost",
        "postgres_port": 5432,
    }


@pytest.mark.parametrize(
    "field", ["backend_port", "postgres_port", "test_postgres_port"]
)
@pytest.mark.parametrize("value", [0, -1, 65536])
def test_ports_reject_out_of_range_values(field, value):
    values = _base_settings_kwargs()
    values[field] = value
    with pytest.raises(ValidationError) as exc_info:
        Settings(_env_file=None, **values)  # pyright: ignore[reportCallIssue]
    assert field in {error["loc"][0] for error in exc_info.value.errors()}


def test_ports_accept_boundaries():
    values = _base_settings_kwargs()
    values.update(
        backend_port=1,
        postgres_port=65535,
        test_postgres_port=65535,
    )
    custom = Settings(_env_file=None, **values)  # pyright: ignore[reportCallIssue]
    assert custom.backend_port == 1
    assert custom.postgres_port == 65535
    assert custom.test_postgres_port == 65535


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("access_token_expire_minutes", 0),
        ("access_token_expire_minutes", -5),
        ("access_token_expire_minutes", 10**6),
        ("refresh_token_expire_days", 0),
        ("refresh_token_expire_days", -1),
        ("refresh_token_expire_days", 10**6),
    ],
)
def test_token_ttl_rejects_out_of_range_values(field, value):
    values = _base_settings_kwargs()
    values[field] = value
    with pytest.raises(ValidationError) as exc_info:
        Settings(_env_file=None, **values)  # pyright: ignore[reportCallIssue]
    assert field in {error["loc"][0] for error in exc_info.value.errors()}


def test_site_url_default_and_normalization():
    assert Settings.model_fields["site_url"].default == "http://localhost:3000"
    values = _base_settings_kwargs()
    values["site_url"] = "  https://blog.example.com/  "
    custom = Settings(_env_file=None, **values)  # pyright: ignore[reportCallIssue]
    assert custom.site_url == "https://blog.example.com"

    values["site_url"] = "https://blog.example.com:8443/"
    custom = Settings(_env_file=None, **values)  # pyright: ignore[reportCallIssue]
    assert custom.site_url == "https://blog.example.com:8443"


@pytest.mark.parametrize(
    "site_url",
    [
        "",
        "not-a-url",
        "blog.example.com",
        "/relative/path",
        "ftp://blog.example.com",
        "https://blog.example.com/?a=1",
        "https://blog.example.com/#frag",
        "https://blog.example.com/some/path",
        "https://blog.example.com/path/",
        "https://user:pass@blog.example.com",
        "https://user@blog.example.com",
        "https:///path",
        "http://",
        "https://blog.example.com/ /",
        "https://blog.example.com:notaport",
    ],
)
def test_invalid_site_url_is_rejected(site_url):
    values = _base_settings_kwargs()
    values["site_url"] = site_url
    with pytest.raises(ValidationError) as exc_info:
        Settings(_env_file=None, **values)  # pyright: ignore[reportCallIssue]
    assert "site_url" in {error["loc"][0] for error in exc_info.value.errors()}


@pytest.mark.parametrize("level", ["debug", " Info ", "WARNING", "error", "critical"])
def test_log_level_is_case_insensitive(level):
    values = _base_settings_kwargs()
    values["log_level"] = level
    custom = Settings(_env_file=None, **values)  # pyright: ignore[reportCallIssue]
    assert custom.log_level == level.strip().upper()


@pytest.mark.parametrize("level", ["verbose", "NOTSET", "TRACE", ""])
def test_invalid_log_level_rejected(level):
    values = _base_settings_kwargs()
    values["log_level"] = level
    with pytest.raises(ValidationError) as exc_info:
        Settings(_env_file=None, **values)  # pyright: ignore[reportCallIssue]
    assert "log_level" in {error["loc"][0] for error in exc_info.value.errors()}


@pytest.mark.parametrize(
    "origins",
    ["*", "http://localhost:3000, *", " https://app.example.com ,* "],
)
def test_cors_wildcard_is_rejected(origins):
    values = _base_settings_kwargs()
    values["cors_origins"] = origins
    with pytest.raises(ValidationError) as exc_info:
        Settings(_env_file=None, **values)  # pyright: ignore[reportCallIssue]
    assert "wildcard" in str(exc_info.value).lower()


def test_database_pool_settings_require_positive_values():
    assert DatabaseConfig.model_fields["pool_size"].default == 10
    assert DatabaseConfig.model_fields["max_overflow"].default == 20
    url = PostgresDsn("postgresql://user:password@localhost:5432/db")
    for field in ("pool_size", "max_overflow"):
        for value in (0, -1):
            with pytest.raises(ValidationError):
                DatabaseConfig.model_validate({"url": url, field: value})


def test_settings_pool_fields_require_positive_values():
    assert Settings.model_fields["pool_size"].default == 10
    assert Settings.model_fields["max_overflow"].default == 20
    values = _base_settings_kwargs()
    for field in ("pool_size", "max_overflow"):
        for value in (0, -1):
            custom_values = {**values, field: value}
            with pytest.raises(ValidationError) as exc_info:
                Settings(_env_file=None, **custom_values)  # pyright: ignore[reportCallIssue]
            assert field in {error["loc"][0] for error in exc_info.value.errors()}


def test_pool_settings_from_env(monkeypatch):
    monkeypatch.setenv("POSTGRES_DB", "env_pool_db")
    monkeypatch.setenv("POSTGRES_USER", "env_pool_user")
    monkeypatch.setenv("POSTGRES_PASSWORD", "env_pool_password")
    monkeypatch.setenv("POOL_SIZE", "7")
    monkeypatch.setenv("MAX_OVERFLOW", "9")
    custom = Settings(_env_file=None)  # pyright: ignore[reportCallIssue]
    assert custom.pool_size == 7
    assert custom.max_overflow == 9
    assert custom.db.pool_size == 7
    assert custom.db.max_overflow == 9


def test_pool_settings_from_dotenv(tmp_path, monkeypatch):
    for name in (
        "POSTGRES_DB",
        "POSTGRES_USER",
        "POSTGRES_PASSWORD",
        "POSTGRES_HOST",
        "POSTGRES_PORT",
        "POOL_SIZE",
        "MAX_OVERFLOW",
    ):
        monkeypatch.delenv(name, raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text(
        "POSTGRES_DB=dotenv_pool_db\n"
        "POSTGRES_USER=dotenv_pool_user\n"
        "POSTGRES_PASSWORD=dotenv_pool_password\n"
        "POOL_SIZE=7\n"
        "MAX_OVERFLOW=9\n",
        encoding="utf-8",
    )
    custom = Settings(_env_file=env_file)  # pyright: ignore[reportCallIssue]
    assert custom.pool_size == 7
    assert custom.max_overflow == 9
    assert custom.db.pool_size == 7
    assert custom.db.max_overflow == 9


@pytest.mark.asyncio
async def test_database_helper_receives_configured_pool_settings(monkeypatch):
    import importlib

    db_helper_module = importlib.import_module("core.models.db_helper")
    captured: dict[str, object] = {}
    real_create_async_engine = db_helper_module.create_async_engine

    def spy(*args, **kwargs):
        captured.update(kwargs)
        return real_create_async_engine(*args, **kwargs)

    monkeypatch.setattr(db_helper_module, "create_async_engine", spy)
    custom = Settings(
        _env_file=None,  # pyright: ignore[reportCallIssue]
        **_base_settings_kwargs(),
        pool_size=7,
        max_overflow=9,
    )
    db_config = custom.db
    helper = db_helper_module.DatabaseHelper(
        url=str(db_config.url),
        echo=db_config.echo,
        echo_pool=db_config.echo_pool,
        max_overflow=db_config.max_overflow,
        pool_size=db_config.pool_size,
    )
    try:
        assert captured["pool_size"] == 7
        assert captured["max_overflow"] == 9
    finally:
        await helper.dispose()


def test_migrate_timeout_and_admin_password_settings_validation():
    assert Settings.model_fields["migrate_timeout_seconds"].default == 60.0
    values = _base_settings_kwargs()
    configured = Settings(
        _env_file=None,  # pyright: ignore[reportCallIssue]
        **values,
        migrate_timeout_seconds=5,
        admin_password="s3cr3t-password",
    )
    assert configured.migrate_timeout_seconds == 5.0
    assert configured.admin_password is not None
    assert configured.admin_password.get_secret_value() == "s3cr3t-password"
    assert "s3cr3t-password" not in repr(configured)

    for invalid_timeout in (0, -1, float("nan"), float("inf"), float("-inf")):
        with pytest.raises(ValidationError) as exc_info:
            Settings(
                _env_file=None,  # pyright: ignore[reportCallIssue]
                **{**values, "migrate_timeout_seconds": invalid_timeout},
            )
        assert "migrate_timeout_seconds" in {
            error["loc"][0] for error in exc_info.value.errors()
        }


def test_migrate_timeout_dotenv_and_env_precedence(tmp_path, monkeypatch):
    for name in (
        "POSTGRES_DB",
        "POSTGRES_USER",
        "POSTGRES_PASSWORD",
        "POSTGRES_HOST",
        "POSTGRES_PORT",
        "MIGRATE_TIMEOUT_SECONDS",
    ):
        monkeypatch.delenv(name, raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text(
        "POSTGRES_DB=dotenv_timeout_db\n"
        "POSTGRES_USER=dotenv_timeout_user\n"
        "POSTGRES_PASSWORD=dotenv_timeout_password\n"
        "MIGRATE_TIMEOUT_SECONDS=5\n",
        encoding="utf-8",
    )
    custom = Settings(_env_file=env_file)  # pyright: ignore[reportCallIssue]
    assert custom.migrate_timeout_seconds == 5.0

    monkeypatch.setenv("MIGRATE_TIMEOUT_SECONDS", "7")
    override = Settings(_env_file=env_file)  # pyright: ignore[reportCallIssue]
    assert override.migrate_timeout_seconds == 7.0


def test_invalid_migrate_timeout_env_fails_settings(monkeypatch):
    monkeypatch.setenv("MIGRATE_TIMEOUT_SECONDS", "not-a-number")
    with pytest.raises(ValidationError) as exc_info:
        Settings(
            _env_file=None,  # pyright: ignore[reportCallIssue]
            **_base_settings_kwargs(),
        )
    assert "migrate_timeout_seconds" in {
        error["loc"][0] for error in exc_info.value.errors()
    }


def test_jwt_key_paths_from_dotenv_and_env_precedence(tmp_path, monkeypatch):
    for name in (
        "POSTGRES_DB",
        "POSTGRES_USER",
        "POSTGRES_PASSWORD",
        "POSTGRES_HOST",
        "POSTGRES_PORT",
        "JWT_PRIVATE_KEY_PATH",
        "JWT_PUBLIC_KEY_PATH",
    ):
        monkeypatch.delenv(name, raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text(
        "POSTGRES_DB=dotenv_jwt_db\n"
        "POSTGRES_USER=dotenv_jwt_user\n"
        "POSTGRES_PASSWORD=dotenv_jwt_password\n"
        "JWT_PRIVATE_KEY_PATH=keys/dotenv-private.pem\n"
        "JWT_PUBLIC_KEY_PATH=keys/dotenv-public.pem\n",
        encoding="utf-8",
    )
    custom = Settings(_env_file=env_file)  # pyright: ignore[reportCallIssue]
    assert custom.jwt_private_key_path == Path("keys/dotenv-private.pem")
    assert custom.jwt_public_key_path == Path("keys/dotenv-public.pem")
    assert custom.auth_jwt.private_key_path == Path("keys/dotenv-private.pem")
    assert custom.auth_jwt.public_key_path == Path("keys/dotenv-public.pem")

    monkeypatch.setenv("JWT_PRIVATE_KEY_PATH", "/tmp/env-private.pem")
    env_override = Settings(_env_file=env_file)  # pyright: ignore[reportCallIssue]
    assert env_override.auth_jwt.private_key_path == Path("/tmp/env-private.pem")
    assert env_override.auth_jwt.public_key_path == Path(
        "keys/dotenv-public.pem"
    )


@pytest.mark.asyncio
async def test_database_helper_engine_hardening(monkeypatch):
    import importlib

    db_helper_module = importlib.import_module("core.models.db_helper")

    captured: dict[str, object] = {}
    real_create_async_engine = db_helper_module.create_async_engine

    def spy(*args, **kwargs):
        captured.update(kwargs)
        return real_create_async_engine(*args, **kwargs)

    monkeypatch.setattr(db_helper_module, "create_async_engine", spy)
    helper = db_helper_module.DatabaseHelper(
        "postgresql+asyncpg://user:password@localhost:5432/db"
    )
    try:
        assert captured["hide_parameters"] is True
        assert captured["pool_pre_ping"] is True
        connect_args = captured["connect_args"]
        assert isinstance(connect_args, dict)
        assert 0 < connect_args["timeout"] <= 60
        assert captured["pool_size"] == 10
        assert captured["max_overflow"] == 20
        assert getattr(helper.engine.sync_engine, "hide_parameters") is True
        assert getattr(helper.engine.pool, "_pre_ping") is True
    finally:
        await helper.dispose()


def test_reload_enabled_only_in_development(monkeypatch):
    import main as main_module

    monkeypatch.setattr(main_module.settings, "app_env", "development")
    assert main_module.reload_enabled() is True
    for env in ("test", "production"):
        monkeypatch.setattr(main_module.settings, "app_env", env)
        assert main_module.reload_enabled() is False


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
