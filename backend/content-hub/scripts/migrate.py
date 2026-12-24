"""Run Alembic upgrades on startup after waiting for PostgreSQL.

The advisory lock serializes concurrent replicas so only one of them applies
migrations at a time. A single absolute deadline (``MIGRATE_TIMEOUT_SECONDS``
from Settings) bounds the whole sequence: waiting for PostgreSQL, acquiring
the advisory lock and running ``alembic upgrade head``.
"""

import asyncio
import math
import sys
from pathlib import Path
from typing import TYPE_CHECKING, TypedDict

import asyncpg
from pydantic import ValidationError
from sqlalchemy.engine import make_url

if TYPE_CHECKING:
    from core.config import Settings

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    # Allow ``python scripts/migrate.py`` to import the application package.
    sys.path.insert(0, str(PROJECT_ROOT))

MIGRATION_LOCK_ID = 0x434F4E48  # "CONH"
CONNECT_ATTEMPT_TIMEOUT_SECONDS = 5.0


def _load_settings() -> "Settings":
    """Import the application settings lazily so config errors are reportable."""
    from core.config import settings

    return settings


def _loop_time() -> float:
    return asyncio.get_running_loop().time()


class _ConnectParams(TypedDict):
    host: str
    port: int
    user: str
    password: str
    database: str


def _connect_kwargs() -> _ConnectParams:
    """Build asyncpg connection arguments from the shared settings object.

    This mirrors Alembic's configuration so ``backend/.env`` and the process
    environment resolve the same way (process environment wins).
    """
    parsed = make_url(str(_load_settings().db.url))
    return {
        "host": parsed.host or "localhost",
        "port": parsed.port or 5432,
        "user": parsed.username or "",
        "password": parsed.password or "",
        "database": parsed.database or "",
    }


async def _connect_with_retry(deadline: float) -> asyncpg.Connection:
    kwargs = _connect_kwargs()
    last_error: Exception | None = None

    while True:
        remaining = deadline - _loop_time()
        if remaining <= 0:
            message = "PostgreSQL is not available before the migration deadline"
            if last_error is not None:
                message = f"{message}: {last_error}"
            raise TimeoutError(message)

        attempt_timeout = max(
            1,
            math.ceil(min(CONNECT_ATTEMPT_TIMEOUT_SECONDS, remaining)),
        )
        try:
            return await asyncpg.connect(timeout=attempt_timeout, **kwargs)
        except (OSError, TimeoutError, asyncpg.PostgresError) as exc:
            last_error = exc
            remaining = deadline - _loop_time()
            if remaining <= 0:
                continue
            await asyncio.sleep(min(1.0, remaining))


async def _acquire_advisory_lock(
    connection: asyncpg.Connection,
    deadline: float,
) -> None:
    while True:
        locked = await connection.fetchval(
            "SELECT pg_try_advisory_lock($1)",
            MIGRATION_LOCK_ID,
        )
        if locked:
            return
        remaining = deadline - _loop_time()
        if remaining <= 0:
            raise TimeoutError(
                "Timed out before the migration deadline waiting for the "
                "migration advisory lock"
            )
        await asyncio.sleep(min(0.5, remaining))


async def _run_alembic_upgrade(deadline: float) -> int:
    remaining = deadline - _loop_time()
    if remaining <= 0:
        raise TimeoutError("No time left to run alembic upgrade before the deadline")

    process = await asyncio.create_subprocess_exec(
        sys.executable,
        "-m",
        "alembic",
        "upgrade",
        "head",
        cwd=PROJECT_ROOT,
    )
    try:
        return await asyncio.wait_for(process.wait(), timeout=remaining)
    except TimeoutError:
        process.kill()
        await process.wait()
        raise TimeoutError(
            "alembic upgrade head did not finish before the migration deadline; "
            "the process was killed"
        ) from None


async def _migrate(timeout: float) -> int:
    deadline = _loop_time() + timeout
    connection = await _connect_with_retry(deadline)
    locked = False
    try:
        await _acquire_advisory_lock(connection, deadline)
        locked = True
        return await _run_alembic_upgrade(deadline)
    finally:
        if locked:
            try:
                await connection.execute(
                    "SELECT pg_advisory_unlock($1)",
                    MIGRATION_LOCK_ID,
                )
            except Exception as exc:  # pragma: no cover - best-effort unlock
                print(f"Failed to release migration lock: {exc}", file=sys.stderr)
        await connection.close()


def _report_settings_error(exc: ValidationError) -> int:
    errors = exc.errors(include_input=False, include_url=False)
    if any(
        error["loc"] and error["loc"][0] == "migrate_timeout_seconds"
        for error in errors
    ):
        print(
            "Invalid MIGRATE_TIMEOUT_SECONDS: timeout must be a finite positive number",
            file=sys.stderr,
        )
        return 2
    details = "; ".join(
        f"{'.'.join(str(part) for part in error['loc']) or 'config'}: "
        f"{error['msg']}"
        for error in errors
    )
    print(f"Migration failed: invalid configuration ({details})", file=sys.stderr)
    return 1


def main() -> int:
    try:
        app_settings = _load_settings()
    except ValidationError as exc:
        return _report_settings_error(exc)

    timeout = app_settings.migrate_timeout_seconds
    try:
        return asyncio.run(_migrate(timeout))
    except Exception as exc:
        print(f"Migration failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
