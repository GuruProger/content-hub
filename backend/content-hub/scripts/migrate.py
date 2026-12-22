"""Run Alembic upgrades on startup after waiting for PostgreSQL.

The advisory lock serializes concurrent replicas so only one of them applies
migrations at a time.
"""

import asyncio
import math
import os
import sys
from pathlib import Path

import asyncpg

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MIGRATION_LOCK_ID = 0x434F4E48  # "CONH"
DEFAULT_TIMEOUT_SECONDS = 60.0
CONNECT_ATTEMPT_TIMEOUT_SECONDS = 5.0


async def _connect_with_retry(timeout: float) -> asyncpg.Connection:
    host = os.environ.get("POSTGRES_HOST", "localhost")
    port = int(os.environ.get("POSTGRES_PORT", "5432"))
    user = os.environ.get("POSTGRES_USER", "")
    password = os.environ.get("POSTGRES_PASSWORD", "")
    database = os.environ.get("POSTGRES_DB", "")
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    last_error: Exception | None = None

    while True:
        remaining = deadline - loop.time()
        if remaining <= 0:
            message = f"PostgreSQL is not available after {timeout:g}s"
            if last_error is not None:
                message = f"{message}: {last_error}"
            raise TimeoutError(message)

        attempt_timeout = max(
            1,
            math.ceil(min(CONNECT_ATTEMPT_TIMEOUT_SECONDS, remaining)),
        )
        try:
            return await asyncpg.connect(
                host=host,
                port=port,
                user=user,
                password=password,
                database=database,
                timeout=attempt_timeout,
            )
        except (OSError, TimeoutError, asyncpg.PostgresError) as exc:
            last_error = exc
            remaining = deadline - loop.time()
            if remaining <= 0:
                continue
            await asyncio.sleep(min(1.0, remaining))


async def _acquire_advisory_lock(
    connection: asyncpg.Connection,
    timeout: float,
) -> None:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout

    while True:
        locked = await connection.fetchval(
            "SELECT pg_try_advisory_lock($1)",
            MIGRATION_LOCK_ID,
        )
        if locked:
            return
        remaining = deadline - loop.time()
        if remaining <= 0:
            raise TimeoutError(
                f"Timed out after {timeout:g}s waiting for the migration advisory lock"
            )
        await asyncio.sleep(min(0.5, remaining))


async def _migrate(timeout: float) -> int:
    connection = await _connect_with_retry(timeout)
    locked = False
    try:
        await _acquire_advisory_lock(connection, timeout)
        locked = True
        process = await asyncio.create_subprocess_exec(
            sys.executable,
            "-m",
            "alembic",
            "upgrade",
            "head",
            cwd=PROJECT_ROOT,
        )
        return await process.wait()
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


def main() -> int:
    raw_timeout = os.environ.get(
        "MIGRATE_TIMEOUT_SECONDS",
        str(DEFAULT_TIMEOUT_SECONDS),
    )
    try:
        timeout = float(raw_timeout)
        if timeout <= 0:
            raise ValueError("timeout must be positive")
    except ValueError as exc:
        print(f"Invalid MIGRATE_TIMEOUT_SECONDS: {exc}", file=sys.stderr)
        return 2

    try:
        return asyncio.run(_migrate(timeout))
    except Exception as exc:
        print(f"Migration failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
