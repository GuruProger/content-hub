import os
import sys
from collections.abc import AsyncGenerator
from typing import TYPE_CHECKING

import pytest
import pytest_asyncio
from sqlalchemy import NullPool, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

if TYPE_CHECKING:
    from httpx import AsyncClient

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../"))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

_engine: AsyncEngine | None = None
_async_session_maker: async_sessionmaker[AsyncSession] | None = None


@pytest.fixture(autouse=True)
def _disable_rate_limits(monkeypatch: pytest.MonkeyPatch):
    """Disable HTTP rate limiting for the suite; tests enable it explicitly."""
    from core.config import settings
    from core.rate_limit import rate_limiter

    monkeypatch.setattr(settings, "rate_limit_enabled", False)
    rate_limiter.reset()
    yield
    rate_limiter.reset()


def _initialize_database() -> None:
    """Validate test isolation and create the test engine on first DB use."""
    global _engine, _async_session_maker
    if _engine is not None:
        return

    from core.config import ensure_test_database_isolated, settings

    db_config = settings.db
    test_url_configured = db_config.test_url_configured
    test_url = str(test_url_configured) if test_url_configured is not None else None
    ensure_test_database_isolated(str(db_config.url), test_url)
    assert test_url is not None

    _engine = create_async_engine(url=test_url, poolclass=NullPool)
    _async_session_maker = async_sessionmaker(_engine, class_=AsyncSession, expire_on_commit=False)


def _require_session_maker() -> async_sessionmaker[AsyncSession]:
    if _async_session_maker is None:
        raise RuntimeError("Test database is not prepared; request a DB fixture")
    return _async_session_maker


async def _truncate_all_tables(engine: AsyncEngine) -> None:
    from core.models.base import Base

    table_names = ", ".join(f'"{table.name}"' for table in Base.metadata.sorted_tables)
    if not table_names:
        return
    async with engine.begin() as conn:
        await conn.execute(text(f"TRUNCATE TABLE {table_names} RESTART IDENTITY CASCADE"))


@pytest_asyncio.fixture(scope="session")
async def _database_schema() -> AsyncGenerator[None, None]:
    from core.models.base import Base

    _initialize_database()
    assert _engine is not None
    engine = _engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    try:
        yield
    finally:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
        await engine.dispose()


@pytest_asyncio.fixture(scope="function")
async def prepare_database(
    _database_schema: None,
) -> AsyncGenerator[None, None]:
    try:
        yield
    finally:
        assert _engine is not None
        await _truncate_all_tables(_engine)


async def create_async_session() -> AsyncGenerator[AsyncSession, None]:
    async with _require_session_maker()() as session:
        yield session


@pytest_asyncio.fixture(scope="function")
async def get_async_session(
    prepare_database: None,
) -> AsyncGenerator[AsyncSession, None]:
    async for session in create_async_session():
        yield session


async def override_get_async_session() -> AsyncGenerator[AsyncSession, None]:
    async for session in create_async_session():
        yield session


@pytest_asyncio.fixture
async def async_client(
    prepare_database: None,
) -> AsyncGenerator["AsyncClient", None]:
    from httpx import ASGITransport, AsyncClient

    from core.models.db_helper import db_helper
    from main import app

    app.dependency_overrides[db_helper.session_getter] = override_get_async_session
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac
