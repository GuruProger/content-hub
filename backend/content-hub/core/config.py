import socket
from ipaddress import ip_address
from pathlib import Path
from typing import Literal, Self
from urllib.parse import urlsplit

from pydantic import (
    BaseModel,
    Field,
    PostgresDsn,
    SecretStr,
    field_validator,
    model_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url

from utils.db_url import build_postgres_db_url

# Load environment variables from the optional .env file in the backend directory.
BASE_DIR = Path(__file__).resolve().parent.parent
backend_path = Path(__file__).resolve().parent.parent.parent
env_path = backend_path / ".env"

DEFAULT_CORS_ORIGINS = "http://localhost:3000,http://127.0.0.1:3000"

MIN_PORT = 1
MAX_PORT = 65535
MAX_ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24 * 30  # 30 days
MAX_REFRESH_TOKEN_EXPIRE_DAYS = 3650  # 10 years

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
LogFormat = Literal["text", "json"]


def parse_cors_origins(raw: str | None) -> list[str]:
    """Parse a comma-separated CORS origins string into a clean list."""
    if not raw:
        return []
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


def _normalise_postgres_host(host: str) -> str:
    """Canonicalise hosts so loopback aliases compare equal."""
    normalised = host.strip().lower()
    if normalised.startswith("[") and normalised.endswith("]"):
        normalised = normalised[1:-1]
    if normalised.rstrip(".") in {"", "localhost"}:
        return "localhost"

    try:
        address = ip_address(normalised.split("%", 1)[0])
    except ValueError:
        pass
    else:
        if address.is_loopback or address.is_unspecified:
            return "localhost"
        return str(address)

    hostname = normalised.rstrip(".")
    try:
        infos = socket.getaddrinfo(hostname, None, proto=socket.IPPROTO_TCP)
    except OSError:
        return hostname
    resolved_loopback = False
    for info in infos:
        try:
            address = ip_address(str(info[4][0]).split("%", 1)[0])
        except ValueError:
            return hostname
        if not (address.is_loopback or address.is_unspecified):
            return hostname
        resolved_loopback = True
    return "localhost" if resolved_loopback else hostname


def _normalise_postgres_target(url: str) -> tuple[str, int, str]:
    """Return (host, port, database) for a PostgreSQL URL, ignoring the scheme."""
    parsed = make_url(url)
    host = _normalise_postgres_host(parsed.host or "localhost")
    port = parsed.port or 5432
    database = parsed.database or ""
    return host, port, database


def ensure_test_database_isolated(app_url: str, test_url: str | None) -> None:
    """Refuse to run tests against the application database.

    Tests drop all tables, so the test database must be explicitly configured
    and must resolve to a different (host, port, database) target than the
    application database.
    """
    if test_url is None:
        raise RuntimeError(
            "TEST_POSTGRES_* environment variables are required to run tests; "
            "set distinct TEST_POSTGRES_* values (e.g. "
            "TEST_POSTGRES_DB=content-hub-test) in backend/.env."
        )

    app_target = _normalise_postgres_target(app_url)
    test_target = _normalise_postgres_target(str(test_url))

    if app_target == test_target:
        host, port, database = test_target
        raise RuntimeError(
            "Refusing to run tests against the application database "
            f"({host}:{port}/{database}). Tests drop all tables; set distinct "
            "TEST_POSTGRES_* values (e.g. TEST_POSTGRES_DB=content-hub-test) "
            "in backend/.env."
        )


class RunConfig(BaseModel):
    """Configuration for running the application"""

    host: str = "0.0.0.0"
    port: int = 8000


class DatabaseConfig(BaseModel):
    """Configuration for the database connection"""

    url: PostgresDsn
    test_url_configured: PostgresDsn | None = Field(default=None, exclude=True)
    echo: bool = False
    echo_pool: bool = False
    max_overflow: int = Field(default=20, gt=0)
    pool_size: int = Field(default=10, gt=0)
    naming_convention: dict[str, str] = {
        "ix": "ix_%(column_0_label)s",
        "uq": "uq_%(table_name)s_%(column_0_N_name)s",
        "ck": "ck_%(table_name)s_%(constraint_name)s",
        "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
        "pk": "pk_%(table_name)s",
    }

    @property
    def test_url(self) -> PostgresDsn:
        if self.test_url_configured is None:
            raise ValueError(
                "TEST_POSTGRES_* environment variables are required to access test_url"
            )
        return self.test_url_configured


class ApiV1Prefix(BaseModel):
    """Configuration for API version 1 prefix"""

    prefix: str = "/v1"

    users: str = "/users"
    articles: str = "/articles"
    like_articles: str = "/like_articles"
    comments: str = "/comments"
    like_comments: str = "/like_comments"
    bookmarks: str = "/bookmarks"
    tags: str = "/tags"
    admin: str = "/admin"
    follows: str = "/follows"
    notifications: str = "/notifications"


class ApiPrefix(BaseModel):
    """Configuration for the base API prefix"""

    prefix: str = "/api"
    v1: ApiV1Prefix = ApiV1Prefix()


class AuthJWT(BaseModel):
    private_key_path: Path = BASE_DIR / "keys" / "jwt-private.pem"
    public_key_path: Path = BASE_DIR / "keys" / "jwt-public.pem"
    algorithm: str = "RS256"


class ArticleConfig(BaseModel):
    """Configuration for article-related settings"""

    max_tags: int = 20


class Settings(BaseSettings):
    """Main settings class."""

    model_config = SettingsConfigDict(
        env_file=env_path,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    postgres_db: str
    postgres_user: str
    postgres_password: str
    postgres_host: str = "localhost"
    postgres_port: int = Field(default=5432, ge=MIN_PORT, le=MAX_PORT)

    test_postgres_db: str | None = None
    test_postgres_user: str | None = None
    test_postgres_password: str | None = None
    test_postgres_host: str | None = None
    test_postgres_port: int | None = Field(default=None, ge=MIN_PORT, le=MAX_PORT)

    backend_host: str = "0.0.0.0"
    backend_port: int = Field(default=8000, ge=MIN_PORT, le=MAX_PORT)

    pool_size: int = Field(default=10, gt=0)
    max_overflow: int = Field(default=20, gt=0)

    jwt_private_key_path: Path | None = None
    jwt_public_key_path: Path | None = None

    site_url: str = "http://localhost:3000"
    app_env: Literal["development", "test", "production"] = "production"
    log_level: LogLevel = "INFO"
    log_format: LogFormat = "text"
    disable_auth: bool = False
    cors_origins: str = DEFAULT_CORS_ORIGINS
    access_token_expire_minutes: int = Field(default=10, gt=0, le=MAX_ACCESS_TOKEN_EXPIRE_MINUTES)
    refresh_token_expire_days: int = Field(default=7, gt=0, le=MAX_REFRESH_TOKEN_EXPIRE_DAYS)
    rate_limit_enabled: bool = True
    rate_limit_login_per_minute: int = Field(default=10, gt=0, le=10_000)
    rate_limit_register_per_minute: int = Field(default=5, gt=0, le=10_000)
    rate_limit_comment_per_minute: int = Field(default=20, gt=0, le=10_000)
    migrate_timeout_seconds: float = Field(default=60.0, gt=0, allow_inf_nan=False)
    admin_password: SecretStr | None = None

    api: ApiPrefix = ApiPrefix()
    auth_jwt: AuthJWT = AuthJWT()
    article: ArticleConfig = ArticleConfig()

    @field_validator("log_level", mode="before")
    @classmethod
    def _normalise_log_level(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().upper()
        return value

    @field_validator("log_format", mode="before")
    @classmethod
    def _normalise_log_format(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().lower()
        return value

    @field_validator("site_url")
    @classmethod
    def _validate_site_url(cls, value: str) -> str:
        raw = value.strip()
        if any(char.isspace() for char in raw):
            raise ValueError("SITE_URL must not contain whitespace")
        parsed = urlsplit(raw)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("SITE_URL must be an http(s) URL with a host")
        if parsed.username is not None or parsed.password is not None:
            raise ValueError("SITE_URL must be a bare origin without credentials")
        if not parsed.hostname:
            raise ValueError("SITE_URL must be a bare origin with a host")
        try:
            parsed.port
        except ValueError as exc:
            raise ValueError("SITE_URL must be a bare origin with a valid port") from exc
        if parsed.query or parsed.fragment:
            raise ValueError("SITE_URL must not include a query or fragment")
        if parsed.path not in {"", "/"}:
            raise ValueError("SITE_URL must be a bare origin without a path")
        return f"{parsed.scheme}://{parsed.netloc}"

    @field_validator("cors_origins")
    @classmethod
    def _reject_wildcard_cors_origins(cls, value: str) -> str:
        if "*" in parse_cors_origins(value):
            raise ValueError(
                "CORS_ORIGINS must not contain the wildcard '*' entry because "
                "credentials are allowed; list explicit origins instead"
            )
        return value

    @model_validator(mode="after")
    def _apply_jwt_key_path_overrides(self) -> Self:
        if self.jwt_private_key_path is not None:
            self.auth_jwt.private_key_path = self.jwt_private_key_path
        if self.jwt_public_key_path is not None:
            self.auth_jwt.public_key_path = self.jwt_public_key_path
        return self

    @property
    def cors_origins_list(self) -> list[str]:
        return parse_cors_origins(self.cors_origins)

    @property
    def run(self) -> RunConfig:
        return RunConfig(host=self.backend_host, port=self.backend_port)

    @property
    def db(self) -> DatabaseConfig:
        url = build_postgres_db_url(
            user=self.postgres_user,
            password=self.postgres_password,
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )
        test_url = None
        test_user = self.test_postgres_user
        test_password = self.test_postgres_password
        test_host = self.test_postgres_host
        test_port = self.test_postgres_port
        test_database = self.test_postgres_db
        if (
            test_user is not None
            and test_password is not None
            and test_host is not None
            and test_port is not None
            and test_database is not None
        ):
            test_url = build_postgres_db_url(
                user=test_user,
                password=test_password,
                host=test_host,
                port=test_port,
                database=test_database,
            )
        return DatabaseConfig(
            url=PostgresDsn(url),
            test_url_configured=(PostgresDsn(test_url) if test_url is not None else None),
            max_overflow=self.max_overflow,
            pool_size=self.pool_size,
        )


settings = Settings()  # pyright: ignore[reportCallIssue]
