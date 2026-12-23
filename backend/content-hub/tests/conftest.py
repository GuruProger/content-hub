import os
import sys
from collections.abc import AsyncGenerator

import pytest_asyncio
from sqlalchemy import NullPool
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../"))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from core.config import ensure_test_database_isolated, settings  # noqa: E402
from core.models.base import Base  # noqa: E402
from core.models.db_helper import db_helper  # noqa: E402
from main import app  # noqa: E402

db_config = settings.db
test_url_configured = db_config.test_url_configured
test_url = (
    str(test_url_configured) if test_url_configured is not None else None
)
ensure_test_database_isolated(str(db_config.url), test_url)
assert test_url is not None

engine = create_async_engine(url=test_url, poolclass=NullPool)
async_session_maker = async_sessionmaker(
    engine, class_=AsyncSession, expire_on_commit=False
)


@pytest_asyncio.fixture(scope="session")
async def prepare_database():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


async def create_async_session() -> AsyncGenerator[AsyncSession, None]:
    async with async_session_maker() as session:
        yield session


@pytest_asyncio.fixture(scope="function")
async def get_async_session(prepare_database) -> AsyncGenerator[AsyncSession, None]:
    async for session in create_async_session():
        yield session


async def override_get_async_session():
    async for session in create_async_session():
        yield session


app.dependency_overrides[db_helper.session_getter] = override_get_async_session


@pytest_asyncio.fixture
async def async_client(prepare_database):
    from httpx import ASGITransport, AsyncClient

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        yield ac
