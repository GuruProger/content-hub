from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, PostgresDsn
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url

from utils.db_url import build_postgres_db_url

# Load environment variables from the optional .env file in the backend directory.
BASE_DIR = Path(__file__).resolve().parent.parent
backend_path = Path(__file__).resolve().parent.parent.parent
env_path = backend_path / ".env"

DEFAULT_CORS_ORIGINS = "http://localhost:3000,http://127.0.0.1:3000"


def parse_cors_origins(raw: str | None) -> list[str]:
    """Parse a comma-separated CORS origins string into a clean list."""
    if not raw:
        return []
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


def _normalise_postgres_target(url: str) -> tuple[str, int, str]:
    """Return (host, port, database) for a PostgreSQL URL, ignoring the scheme."""
    parsed = make_url(url)
    host = (parsed.host or "localhost").lower()
    port = parsed.port or 5432
    database = parsed.database or ""
    return host, port, database


def ensure_test_database_isolated(
    app_url: str, test_url: str | None
) -> None:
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
    max_overflow: int = 20
    pool_size: int = 10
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
    postgres_port: int = 5432

    test_postgres_db: str | None = None
    test_postgres_user: str | None = None
    test_postgres_password: str | None = None
    test_postgres_host: str | None = None
    test_postgres_port: int | None = None

    backend_host: str = "0.0.0.0"
    backend_port: int = 8000

    app_env: Literal["development", "test", "production"] = "production"
    log_level: str = "INFO"
    disable_auth: bool = False
    cors_origins: str = DEFAULT_CORS_ORIGINS
    access_token_expire_minutes: int = 10
    refresh_token_expire_days: int = 7

    api: ApiPrefix = ApiPrefix()
    auth_jwt: AuthJWT = AuthJWT()
    article: ArticleConfig = ArticleConfig()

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
            test_url_configured=(
                PostgresDsn(test_url) if test_url is not None else None
            ),
        )


settings = Settings()  # pyright: ignore[reportCallIssue]
