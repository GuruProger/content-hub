import asyncio
import os
import subprocess
import sys
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import asyncpg
import pytest
from sqlalchemy.engine import make_url

from core.config import settings

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MAINTENANCE_DATABASE = "postgres"
BASE_REVISION = "2cea66e32356"
PREVIOUS_HEAD_REVISION = "d692800f8637"
TOKEN_VERSION_REVISION = "7c4f1a2b9d10"

EXPECTED_INDEXES = {
    "ix_article_user_id",
    "ix_article_tag_tag_id",
    "ix_article_created_at",
}

EXPECTED_CASCADING_FKS = {
    "fk_article_user_id_user",
    "fk_comment_article_id_article",
    "fk_comment_user_id_user",
    "fk_article_tag_article_id_article",
    "fk_article_tag_tag_id_tag",
    "fk_like_article_article_id_article",
    "fk_like_article_user_id_user",
    "fk_like_comment_comment_id_comment",
    "fk_like_comment_user_id_user",
}
BOOKMARK_CASCADING_FKS = {
    "fk_bookmark_article_id_article",
    "fk_bookmark_user_id_user",
}
BOOKMARK_INDEXES = {
    "ix_bookmark_user_id_created_at",
}
AUTH_SESSION_CASCADING_FKS = {
    "fk_auth_session_user_id_user",
}
AUTH_SESSION_INDEXES = {
    "ix_auth_session_user_id",
}
AUTH_SESSION_REVISION = "8a2c4e6f9b10"
FOLLOW_CASCADING_FKS = {
    "fk_follow_follower_id_user",
    "fk_follow_following_id_user",
}
FOLLOW_INDEXES = {
    "ix_follow_follower_id_created_at",
    "ix_follow_following_id_created_at",
}
FOLLOW_REVISION = "d4f2a8b1c6e3"
FOLLOW_PREVIOUS_REVISION = "8a2c4e6f9b10"
NOTIFICATION_CASCADING_FKS = {
    "fk_notification_user_id_user",
    "fk_notification_actor_id_user",
    "fk_notification_article_id_article",
    "fk_notification_comment_id_comment",
}
NOTIFICATION_INDEXES = {
    "ix_notification_user_id_created_at",
    "ix_notification_user_id_read_at",
}
NOTIFICATION_REVISION = "e7a1c3d5f9b2"
NOTIFICATION_PREVIOUS_REVISION = "d4f2a8b1c6e3"
COMMENT_REPLY_CASCADING_FKS = {
    "fk_comment_parent_id_comment",
}
COMMENT_REPLY_INDEXES = {
    "ix_comment_parent_id_created_at",
}
COMMENT_REPLY_REVISION = "f3c5d7a9b1e2"
COMMENT_REPLY_PREVIOUS_REVISION = "e7a1c3d5f9b2"
ARTICLE_COVER_COLUMN = "cover"
ARTICLE_COVER_REVISION = "b7d9e1f3a5c8"
ARTICLE_COVER_PREVIOUS_REVISION = "f3c5d7a9b1e2"
AUTH_SESSION_PREVIOUS_REVISION = "c3d5e7f9a1b2"
REMOVED_REDUNDANT_INDEXES = {
    "ix_comment_article_id",
    "ix_comment_user_id",
    "ix_like_article_user_id",
    "ix_like_comment_user_id",
    "ix_bookmark_article_id",
}
BOOKMARK_REVISION = "b7e4c2a9f610"
BOOKMARK_PREVIOUS_REVISION = "4f1c8b7d2e90"
HOT_QUERY_INDEXES = {
    "ix_comment_article_id_created_at",
    "ix_comment_user_id_created_at",
    "ix_like_article_article_id_created_at",
    "ix_like_article_user_id_created_at",
    "ix_like_comment_comment_id_created_at",
    "ix_like_comment_user_id_created_at",
    "ix_article_published_created_at",
}
HOT_QUERY_PREVIOUS_REVISION = "9b4e7c2a6d18"


@dataclass(frozen=True)
class MigrationDatabase:
    name: str
    host: str
    port: int
    user: str
    password: str = field(repr=False)

    def connect_kwargs(self, database: str | None = None) -> dict[str, Any]:
        return {
            "host": self.host,
            "port": self.port,
            "user": self.user,
            "password": self.password,
            "database": database or self.name,
        }


async def _create_database(database: MigrationDatabase) -> None:
    connection = await asyncpg.connect(**database.connect_kwargs(MAINTENANCE_DATABASE))
    try:
        await connection.execute(f'CREATE DATABASE "{database.name}"')
    finally:
        await connection.close()


async def _drop_database(database: MigrationDatabase) -> None:
    connection = await asyncpg.connect(**database.connect_kwargs(MAINTENANCE_DATABASE))
    try:
        await connection.execute(f'DROP DATABASE IF EXISTS "{database.name}" WITH (FORCE)')
    finally:
        await connection.close()


@pytest.fixture
def migration_database():
    parsed = make_url(str(settings.db.test_url))
    database = MigrationDatabase(
        name=f"content_hub_migration_{uuid.uuid4().hex[:12]}",
        host=parsed.host or "localhost",
        port=parsed.port or 5432,
        user=parsed.username or "",
        password=parsed.password or "",
    )
    asyncio.run(_create_database(database))
    try:
        yield database
    finally:
        asyncio.run(_drop_database(database))


def _run_alembic(
    database: MigrationDatabase,
    *args: str,
) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env.update(
        {
            "POSTGRES_DB": database.name,
            "POSTGRES_USER": database.user,
            "POSTGRES_PASSWORD": database.password,
            "POSTGRES_HOST": database.host,
            "POSTGRES_PORT": str(database.port),
        }
    )
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "alembic.ini", *args],
        cwd=PROJECT_ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, (
        f"alembic {' '.join(args)} failed with exit code {result.returncode}\n"
        f"stdout:\n{result.stdout}\n"
        f"stderr:\n{result.stderr}"
    )
    return result


async def _insert_legacy_user(database: MigrationDatabase) -> int:
    connection = await asyncpg.connect(**database.connect_kwargs())
    try:
        row = await connection.fetchrow(
            'INSERT INTO "user" '
            "(username, email, password, rating, is_admin, created_at) "
            "VALUES ($1, $2, $3, 0, false, now()) RETURNING id",
            "migration_user_legacy",
            "migration_user_legacy@example.com",
            b"hashed-password",
        )
        return int(row["id"])
    finally:
        await connection.close()


async def _fetch_user_status(database: MigrationDatabase, username: str) -> str:
    connection = await asyncpg.connect(**database.connect_kwargs())
    try:
        row = await connection.fetchrow(
            'SELECT status::text AS status FROM "user" WHERE username = $1',
            username,
        )
        assert row is not None
        return str(row["status"])
    finally:
        await connection.close()


async def _insert_user_with_defaults(
    database: MigrationDatabase,
    username: str,
) -> tuple[int, str, datetime]:
    connection = await asyncpg.connect(**database.connect_kwargs())
    try:
        row = await connection.fetchrow(
            'INSERT INTO "user" (username, email, password, rating, is_admin) '
            "VALUES ($1, $2, $3, 0, false) "
            "RETURNING id, status::text AS status, created_at",
            username,
            f"{username}@example.com",
            b"hashed-password",
        )
        assert row is not None
        return int(row["id"]), str(row["status"]), row["created_at"]
    finally:
        await connection.close()


async def _insert_user_without_status(
    database: MigrationDatabase,
    username: str,
) -> str:
    connection = await asyncpg.connect(**database.connect_kwargs())
    try:
        row = await connection.fetchrow(
            'INSERT INTO "user" '
            "(username, email, password, rating, is_admin, created_at) "
            "VALUES ($1, $2, $3, 0, false, now()) "
            "RETURNING status::text AS status",
            username,
            f"{username}@example.com",
            b"hashed-password",
        )
        assert row is not None
        return str(row["status"])
    finally:
        await connection.close()


async def _insert_article_with_defaults(
    database: MigrationDatabase,
    user_id: int,
) -> tuple[datetime, datetime]:
    connection = await asyncpg.connect(**database.connect_kwargs())
    try:
        row = await connection.fetchrow(
            "INSERT INTO article "
            "(title, content, rating, user_id, is_published) "
            "VALUES ($1, $2, 0, $3, false) "
            "RETURNING created_at, updated_at",
            "Migration article",
            "Migration article content",
            user_id,
        )
        assert row is not None
        return row["created_at"], row["updated_at"]
    finally:
        await connection.close()


async def _fetch_indexes(database: MigrationDatabase) -> set[str]:
    connection = await asyncpg.connect(**database.connect_kwargs())
    try:
        rows = await connection.fetch(
            "SELECT indexname FROM pg_indexes WHERE schemaname = 'public'"
        )
        return {str(row["indexname"]) for row in rows}
    finally:
        await connection.close()


async def _fetch_index_defs(database: MigrationDatabase) -> dict[str, str]:
    connection = await asyncpg.connect(**database.connect_kwargs())
    try:
        rows = await connection.fetch(
            "SELECT indexname, indexdef FROM pg_indexes WHERE schemaname = 'public'"
        )
        return {str(row["indexname"]): str(row["indexdef"]) for row in rows}
    finally:
        await connection.close()


async def _fetch_fk_delete_rules(
    database: MigrationDatabase,
) -> dict[str, str]:
    connection = await asyncpg.connect(**database.connect_kwargs())
    try:
        rows = await connection.fetch(
            "SELECT rc.constraint_name, rc.delete_rule "
            "FROM information_schema.referential_constraints rc "
            "JOIN information_schema.table_constraints tc "
            "ON tc.constraint_catalog = rc.constraint_catalog "
            "AND tc.constraint_schema = rc.constraint_schema "
            "AND tc.constraint_name = rc.constraint_name "
            "WHERE tc.constraint_schema = 'public'"
        )
        return {str(row["constraint_name"]): str(row["delete_rule"]) for row in rows}
    finally:
        await connection.close()


async def _table_exists(database: MigrationDatabase, table_name: str) -> bool:
    connection = await asyncpg.connect(**database.connect_kwargs())
    try:
        row = await connection.fetchval(
            "SELECT EXISTS ("
            "SELECT 1 FROM information_schema.tables "
            "WHERE table_schema = 'public' AND table_name = $1"
            ")",
            table_name,
        )
        return bool(row)
    finally:
        await connection.close()


async def _fetch_columns(
    database: MigrationDatabase,
    table_name: str,
) -> dict[str, str]:
    connection = await asyncpg.connect(**database.connect_kwargs())
    try:
        rows = await connection.fetch(
            "SELECT column_name, is_nullable "
            "FROM information_schema.columns "
            "WHERE table_schema = 'public' AND table_name = $1",
            table_name,
        )
        return {str(row["column_name"]): str(row["is_nullable"]) for row in rows}
    finally:
        await connection.close()


async def _fetch_column_defaults(
    database: MigrationDatabase,
    table_name: str,
    column_names: tuple[str, ...],
) -> dict[str, str | None]:
    connection = await asyncpg.connect(**database.connect_kwargs())
    try:
        rows = await connection.fetch(
            "SELECT column_name, column_default "
            "FROM information_schema.columns "
            "WHERE table_schema = 'public' AND table_name = $1 "
            "AND column_name = ANY($2::text[])",
            table_name,
            list(column_names),
        )
        return {str(row["column_name"]): row["column_default"] for row in rows}
    finally:
        await connection.close()


def test_clean_database_upgrade_and_alembic_check(migration_database):
    _run_alembic(migration_database, "upgrade", "head")

    result = _run_alembic(migration_database, "check")
    output = result.stdout + result.stderr
    assert "No new upgrade operations detected" in output


def test_upgrade_from_base_revision_with_existing_user(migration_database):
    _run_alembic(migration_database, "upgrade", BASE_REVISION)
    user_id = asyncio.run(_insert_legacy_user(migration_database))

    _run_alembic(migration_database, "upgrade", "head")

    assert asyncio.run(_fetch_user_status(migration_database, "migration_user_legacy")) == "ACTIVE"

    new_user_id, new_status, created_at = asyncio.run(
        _insert_user_with_defaults(migration_database, "migration_user_defaults")
    )
    assert new_status == "ACTIVE"
    assert created_at is not None

    created_at, updated_at = asyncio.run(
        _insert_article_with_defaults(migration_database, user_id)
    )
    assert created_at is not None
    assert updated_at is not None
    assert new_user_id > 0


def test_schema_indexes_and_cascading_foreign_keys(migration_database):
    _run_alembic(migration_database, "upgrade", "head")

    indexes = asyncio.run(_fetch_indexes(migration_database))
    assert (
        EXPECTED_INDEXES | BOOKMARK_INDEXES | HOT_QUERY_INDEXES | COMMENT_REPLY_INDEXES <= indexes
    )
    assert REMOVED_REDUNDANT_INDEXES.isdisjoint(indexes)

    delete_rules = asyncio.run(_fetch_fk_delete_rules(migration_database))
    assert set(delete_rules) == (
        EXPECTED_CASCADING_FKS
        | BOOKMARK_CASCADING_FKS
        | AUTH_SESSION_CASCADING_FKS
        | FOLLOW_CASCADING_FKS
        | NOTIFICATION_CASCADING_FKS
        | COMMENT_REPLY_CASCADING_FKS
    )
    assert all(rule == "CASCADE" for rule in delete_rules.values())


def test_hot_query_indexes_and_downgrade(migration_database):
    _run_alembic(migration_database, "upgrade", "head")

    index_defs = asyncio.run(_fetch_index_defs(migration_database))
    assert HOT_QUERY_INDEXES <= set(index_defs)
    published_def = index_defs["ix_article_published_created_at"]
    assert "is_published" in published_def
    assert "WHERE is_published" in published_def

    _run_alembic(migration_database, "downgrade", HOT_QUERY_PREVIOUS_REVISION)

    indexes = asyncio.run(_fetch_indexes(migration_database))
    assert HOT_QUERY_INDEXES.isdisjoint(indexes)

    _run_alembic(migration_database, "upgrade", "head")
    indexes = asyncio.run(_fetch_indexes(migration_database))
    assert HOT_QUERY_INDEXES <= indexes


def test_drop_redundant_indexes_downgrade_restores_them(migration_database):
    _run_alembic(migration_database, "upgrade", "head")

    indexes = asyncio.run(_fetch_indexes(migration_database))
    assert REMOVED_REDUNDANT_INDEXES.isdisjoint(indexes)

    _run_alembic(migration_database, "downgrade", BOOKMARK_REVISION)

    indexes = asyncio.run(_fetch_indexes(migration_database))
    assert REMOVED_REDUNDANT_INDEXES <= indexes

    _run_alembic(migration_database, "upgrade", "head")
    indexes = asyncio.run(_fetch_indexes(migration_database))
    assert REMOVED_REDUNDANT_INDEXES.isdisjoint(indexes)


def test_downgrade_reverts_indexes_defaults_and_cascades(migration_database):
    _run_alembic(migration_database, "upgrade", "head")

    _run_alembic(migration_database, "downgrade", PREVIOUS_HEAD_REVISION)

    indexes = asyncio.run(_fetch_indexes(migration_database))
    assert (EXPECTED_INDEXES | BOOKMARK_INDEXES | HOT_QUERY_INDEXES).isdisjoint(indexes)

    delete_rules = asyncio.run(_fetch_fk_delete_rules(migration_database))
    assert set(delete_rules) == EXPECTED_CASCADING_FKS
    assert all(rule == "NO ACTION" for rule in delete_rules.values())

    user_defaults = asyncio.run(
        _fetch_column_defaults(
            migration_database,
            "user",
            ("status", "created_at"),
        )
    )
    assert user_defaults == {
        "status": "'ACTIVE'::account_status",
        "created_at": None,
    }

    article_defaults = asyncio.run(
        _fetch_column_defaults(
            migration_database,
            "article",
            ("created_at", "updated_at"),
        )
    )
    assert article_defaults == {"created_at": None, "updated_at": None}

    _run_alembic(migration_database, "upgrade", "head")
    indexes = asyncio.run(_fetch_indexes(migration_database))
    assert (
        EXPECTED_INDEXES | BOOKMARK_INDEXES | HOT_QUERY_INDEXES | COMMENT_REPLY_INDEXES <= indexes
    )
    delete_rules = asyncio.run(_fetch_fk_delete_rules(migration_database))
    assert all(rule == "CASCADE" for rule in delete_rules.values())


def test_follow_migration_creates_and_drops_table(migration_database):
    _run_alembic(migration_database, "upgrade", "head")
    assert asyncio.run(_table_exists(migration_database, "follow"))
    indexes = asyncio.run(_fetch_indexes(migration_database))
    assert FOLLOW_INDEXES <= indexes
    defaults = asyncio.run(_fetch_column_defaults(migration_database, "follow", ("created_at",)))
    assert "timezone('UTC'" in (defaults["created_at"] or "")
    delete_rules = asyncio.run(_fetch_fk_delete_rules(migration_database))
    assert FOLLOW_CASCADING_FKS <= set(delete_rules)
    assert all(delete_rules[name] == "CASCADE" for name in FOLLOW_CASCADING_FKS)

    _run_alembic(migration_database, "downgrade", FOLLOW_PREVIOUS_REVISION)
    assert not asyncio.run(_table_exists(migration_database, "follow"))
    indexes = asyncio.run(_fetch_indexes(migration_database))
    assert FOLLOW_INDEXES.isdisjoint(indexes)
    delete_rules = asyncio.run(_fetch_fk_delete_rules(migration_database))
    assert FOLLOW_CASCADING_FKS.isdisjoint(set(delete_rules))

    _run_alembic(migration_database, "upgrade", FOLLOW_REVISION)
    assert asyncio.run(_table_exists(migration_database, "follow"))


def test_comment_reply_migration_adds_and_drops_parent_id(migration_database):
    _run_alembic(migration_database, "upgrade", "head")
    columns = asyncio.run(_fetch_columns(migration_database, "comment"))
    assert columns.get("parent_id") == "YES"
    indexes = asyncio.run(_fetch_indexes(migration_database))
    assert COMMENT_REPLY_INDEXES <= indexes
    delete_rules = asyncio.run(_fetch_fk_delete_rules(migration_database))
    assert COMMENT_REPLY_CASCADING_FKS <= set(delete_rules)
    assert all(delete_rules[name] == "CASCADE" for name in COMMENT_REPLY_CASCADING_FKS)

    _run_alembic(migration_database, "downgrade", COMMENT_REPLY_PREVIOUS_REVISION)
    columns = asyncio.run(_fetch_columns(migration_database, "comment"))
    assert "parent_id" not in columns
    indexes = asyncio.run(_fetch_indexes(migration_database))
    assert COMMENT_REPLY_INDEXES.isdisjoint(indexes)
    delete_rules = asyncio.run(_fetch_fk_delete_rules(migration_database))
    assert COMMENT_REPLY_CASCADING_FKS.isdisjoint(set(delete_rules))

    _run_alembic(migration_database, "upgrade", COMMENT_REPLY_REVISION)
    columns = asyncio.run(_fetch_columns(migration_database, "comment"))
    assert columns.get("parent_id") == "YES"


def test_notification_migration_creates_and_drops_table(migration_database):
    _run_alembic(migration_database, "upgrade", "head")
    assert asyncio.run(_table_exists(migration_database, "notification"))
    indexes = asyncio.run(_fetch_indexes(migration_database))
    assert NOTIFICATION_INDEXES <= indexes
    defaults = asyncio.run(
        _fetch_column_defaults(migration_database, "notification", ("created_at",))
    )
    assert "timezone('UTC'" in (defaults["created_at"] or "")
    delete_rules = asyncio.run(_fetch_fk_delete_rules(migration_database))
    assert NOTIFICATION_CASCADING_FKS <= set(delete_rules)
    assert all(delete_rules[name] == "CASCADE" for name in NOTIFICATION_CASCADING_FKS)

    _run_alembic(migration_database, "downgrade", NOTIFICATION_PREVIOUS_REVISION)
    assert not asyncio.run(_table_exists(migration_database, "notification"))
    indexes = asyncio.run(_fetch_indexes(migration_database))
    assert NOTIFICATION_INDEXES.isdisjoint(indexes)
    delete_rules = asyncio.run(_fetch_fk_delete_rules(migration_database))
    assert NOTIFICATION_CASCADING_FKS.isdisjoint(set(delete_rules))

    _run_alembic(migration_database, "upgrade", NOTIFICATION_REVISION)
    assert asyncio.run(_table_exists(migration_database, "notification"))


def test_article_cover_migration_adds_and_drops_nullable_column(migration_database):
    _run_alembic(migration_database, "upgrade", "head")
    columns = asyncio.run(_fetch_columns(migration_database, "article"))
    assert columns.get(ARTICLE_COVER_COLUMN) == "YES"

    _run_alembic(migration_database, "downgrade", ARTICLE_COVER_PREVIOUS_REVISION)
    columns = asyncio.run(_fetch_columns(migration_database, "article"))
    assert ARTICLE_COVER_COLUMN not in columns

    _run_alembic(migration_database, "upgrade", ARTICLE_COVER_REVISION)
    columns = asyncio.run(_fetch_columns(migration_database, "article"))
    assert columns.get(ARTICLE_COVER_COLUMN) == "YES"


def test_downgrade_past_head_restores_status_default_and_reaches_base(
    migration_database,
):
    _run_alembic(migration_database, "upgrade", "head")

    _run_alembic(migration_database, "downgrade", PREVIOUS_HEAD_REVISION)

    defaults = asyncio.run(_fetch_column_defaults(migration_database, "user", ("status",)))
    assert defaults == {"status": "'ACTIVE'::account_status"}

    status = asyncio.run(
        _insert_user_without_status(migration_database, "migration_user_no_status")
    )
    assert status == "ACTIVE"

    _run_alembic(migration_database, "downgrade", "base")


def test_utc_timestamp_defaults_and_downgrade(migration_database):
    _run_alembic(migration_database, "upgrade", "head")

    columns = {
        "user": ("created_at",),
        "article": ("created_at", "updated_at"),
        "comment": ("created_at",),
        "like_article": ("created_at",),
        "like_comment": ("created_at",),
    }
    for table_name, column_names in columns.items():
        defaults = asyncio.run(
            _fetch_column_defaults(migration_database, table_name, column_names)
        )
        for column_name in column_names:
            default = defaults[column_name]
            assert default is not None
            assert "timezone('UTC'" in default

    bookmark_defaults = asyncio.run(
        _fetch_column_defaults(migration_database, "bookmark", ("created_at",))
    )
    bookmark_default = bookmark_defaults["created_at"]
    assert bookmark_default is not None
    assert "timezone('UTC'" in bookmark_default

    _run_alembic(migration_database, "downgrade", TOKEN_VERSION_REVISION)
    for table_name, column_names in columns.items():
        defaults = asyncio.run(
            _fetch_column_defaults(migration_database, table_name, column_names)
        )
        assert all(defaults[name] == "now()" for name in column_names)


def test_bookmark_migration_creates_and_drops_table(migration_database):
    _run_alembic(migration_database, "upgrade", "head")
    assert asyncio.run(_table_exists(migration_database, "bookmark"))

    _run_alembic(migration_database, "downgrade", BOOKMARK_PREVIOUS_REVISION)
    assert not asyncio.run(_table_exists(migration_database, "bookmark"))
    indexes = asyncio.run(_fetch_indexes(migration_database))
    assert BOOKMARK_INDEXES.isdisjoint(indexes)
    delete_rules = asyncio.run(_fetch_fk_delete_rules(migration_database))
    assert set(delete_rules) == EXPECTED_CASCADING_FKS
    assert all(rule == "CASCADE" for rule in delete_rules.values())

    _run_alembic(migration_database, "upgrade", BOOKMARK_REVISION)
    assert asyncio.run(_table_exists(migration_database, "bookmark"))
    indexes = asyncio.run(_fetch_indexes(migration_database))
    assert BOOKMARK_INDEXES <= indexes


def test_auth_session_migration_creates_and_drops_table(migration_database):
    _run_alembic(migration_database, "upgrade", "head")
    assert asyncio.run(_table_exists(migration_database, "auth_session"))

    indexes = asyncio.run(_fetch_indexes(migration_database))
    assert AUTH_SESSION_INDEXES <= indexes

    defaults = asyncio.run(
        _fetch_column_defaults(
            migration_database,
            "auth_session",
            ("created_at", "last_used_at"),
        )
    )
    for column_name in ("created_at", "last_used_at"):
        default = defaults[column_name]
        assert default is not None
        assert "timezone('UTC'" in default

    delete_rules = asyncio.run(_fetch_fk_delete_rules(migration_database))
    assert AUTH_SESSION_CASCADING_FKS <= set(delete_rules)
    assert all(delete_rules[name] == "CASCADE" for name in AUTH_SESSION_CASCADING_FKS)

    _run_alembic(migration_database, "downgrade", AUTH_SESSION_PREVIOUS_REVISION)
    assert not asyncio.run(_table_exists(migration_database, "auth_session"))
    indexes = asyncio.run(_fetch_indexes(migration_database))
    assert AUTH_SESSION_INDEXES.isdisjoint(indexes)
    delete_rules = asyncio.run(_fetch_fk_delete_rules(migration_database))
    assert AUTH_SESSION_CASCADING_FKS.isdisjoint(set(delete_rules))

    _run_alembic(migration_database, "upgrade", AUTH_SESSION_REVISION)
    assert asyncio.run(_table_exists(migration_database, "auth_session"))


@pytest.mark.asyncio
async def test_model_defaults_are_utc_and_naive(get_async_session):
    from datetime import datetime, timezone
    from uuid import uuid4

    from core.models import Article, User

    suffix = uuid4().hex[:8]
    before = datetime.now(timezone.utc).replace(tzinfo=None)
    user = User(
        username=f"utc_user_{suffix}",
        email=f"utc_{suffix}@example.com",
        password=b"hashed-password",
    )
    get_async_session.add(user)
    await get_async_session.flush()

    article = Article(
        title="UTC article",
        content="UTC content",
        user_id=user.id,
    )
    get_async_session.add(article)
    await get_async_session.flush()
    after = datetime.now(timezone.utc).replace(tzinfo=None)

    assert user.created_at.tzinfo is None
    assert before <= user.created_at <= after
    assert article.created_at.tzinfo is None
    assert before <= article.created_at <= after
    assert article.updated_at.tzinfo is None
    assert before <= article.updated_at <= after
    await get_async_session.rollback()


def _run_migrate(
    database: MigrationDatabase,
    *,
    timeout: str | None = None,
) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env.update(
        {
            "POSTGRES_DB": database.name,
            "POSTGRES_USER": database.user,
            "POSTGRES_PASSWORD": database.password,
            "POSTGRES_HOST": database.host,
            "POSTGRES_PORT": str(database.port),
        }
    )
    if timeout is not None:
        env["MIGRATE_TIMEOUT_SECONDS"] = timeout
    return subprocess.run(
        [sys.executable, "scripts/migrate.py"],
        cwd=PROJECT_ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def test_migrate_script_applies_head_and_releases_lock(migration_database):
    from scripts.migrate import MIGRATION_LOCK_ID

    result = _run_migrate(migration_database)
    assert result.returncode == 0, result.stdout + result.stderr

    current = _run_alembic(migration_database, "current")
    assert "(head)" in current.stdout

    async def lock_is_free() -> bool:
        connection = await asyncpg.connect(**migration_database.connect_kwargs())
        try:
            locked = await connection.fetchval(
                "SELECT pg_try_advisory_lock($1)",
                MIGRATION_LOCK_ID,
            )
            return bool(locked)
        finally:
            await connection.close()

    assert asyncio.run(lock_is_free())


@pytest.mark.parametrize("timeout", ["nan", "inf", "-inf", "0", "-1", "abc"])
def test_migrate_script_rejects_non_finite_timeout(timeout: str):
    database = MigrationDatabase(
        name="unused_database",
        host="127.0.0.1",
        port=1,
        user="user",
        password="password",
    )
    result = _run_migrate(database, timeout=timeout)
    assert result.returncode == 2
    assert "Invalid MIGRATE_TIMEOUT_SECONDS" in result.stderr


def test_migrate_script_times_out_when_database_unreachable():
    database = MigrationDatabase(
        name="missing_database",
        host="127.0.0.1",
        port=1,
        user="user",
        password="password",
    )
    result = _run_migrate(database, timeout="1")
    assert result.returncode != 0
    assert "Migration failed" in result.stderr


def test_migrate_script_times_out_when_lock_is_held(migration_database):
    from scripts.migrate import MIGRATION_LOCK_ID

    async def hold_lock_and_migrate() -> subprocess.CompletedProcess[str]:
        connection = await asyncpg.connect(**migration_database.connect_kwargs())
        try:
            locked = await connection.fetchval(
                "SELECT pg_try_advisory_lock($1)",
                MIGRATION_LOCK_ID,
            )
            assert locked
            return _run_migrate(migration_database, timeout="1")
        finally:
            await connection.close()

    result = asyncio.run(hold_lock_and_migrate())
    assert result.returncode != 0
    assert "advisory lock" in result.stderr
