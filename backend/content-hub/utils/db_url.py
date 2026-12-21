import os

from sqlalchemy.engine import URL


def build_postgres_db_url(
    user: str,
    password: str,
    host: str,
    port: int,
    database: str,
) -> str:
    """Build an async PostgreSQL URL, safely encoding credentials and host."""
    return URL.create(
        drivername="postgresql+asyncpg",
        username=user,
        password=password,
        host=host,
        port=port,
        database=database,
    ).render_as_string(hide_password=False)


def generate_postgres_db_url(test: bool = False) -> str:
    """Backward-compatible env-based URL builder."""
    prefix = "TEST_POSTGRES" if test else "POSTGRES"
    return build_postgres_db_url(
        user=os.getenv(f"{prefix}_USER") or "",
        password=os.getenv(f"{prefix}_PASSWORD") or "",
        host=os.getenv(f"{prefix}_HOST") or "localhost",
        port=int(os.getenv(f"{prefix}_PORT") or "5432"),
        database=os.getenv(f"{prefix}_DB") or "",
    )
