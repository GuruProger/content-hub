"""Keep the environment template and the API documentation in sync.

Pure file parsing plus ``Settings.model_fields`` inspection: these tests never
open a database connection or touch the network, so they stay fast and run
without requesting PostgreSQL fixtures. ``tests/conftest.py`` defers database
validation and engine creation to fixtures, so collecting and running these
tests does not connect to the database. They fail when
``backend/.env.example`` stops advertising a documented setting, when
``backend/docs/api-endpoints.md`` forgets a variable the template exposes, or
when the test database stops being isolated from the application database.
"""

import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
ENV_EXAMPLE_PATH = REPO_ROOT / "backend" / ".env.example"
API_DOCS_PATH = REPO_ROOT / "backend" / "docs" / "api-endpoints.md"

# Variables the template and the docs must agree on. ``ADMIN_PASSWORD`` is a
# CLI-only setting, so the template ships it commented out on purpose.
EXPECTED_ENV_VARS = (
    "APP_ENV",
    "BACKEND_HOST",
    "LOG_LEVEL",
    "DISABLE_AUTH",
    "CORS_ORIGINS",
    "BACKEND_PORT",
    "POOL_SIZE",
    "MAX_OVERFLOW",
    "MIGRATE_TIMEOUT_SECONDS",
    "JWT_PRIVATE_KEY_PATH",
    "JWT_PUBLIC_KEY_PATH",
    "ACCESS_TOKEN_EXPIRE_MINUTES",
    "REFRESH_TOKEN_EXPIRE_DAYS",
    "POSTGRES_HOST",
    "POSTGRES_PORT",
    "POSTGRES_DB",
    "POSTGRES_USER",
    "POSTGRES_PASSWORD",
    "TEST_POSTGRES_HOST",
    "TEST_POSTGRES_PORT",
    "TEST_POSTGRES_DB",
    "TEST_POSTGRES_USER",
    "TEST_POSTGRES_PASSWORD",
    "ADMIN_PASSWORD",
)

NESTED_SETTINGS_FIELDS = {"api", "auth_jwt", "article"}

ASSIGNMENT_PATTERN = re.compile(r"^(?P<key>[A-Za-z_][A-Za-z0-9_]*)\s*=(?P<value>.*)$")


def _read(path: Path) -> str:
    assert path.is_file(), f"expected file to exist: {path}"
    return path.read_text(encoding="utf-8")


def _parse_assignments(text: str) -> dict[str, str]:
    """Return active ``KEY=VALUE`` pairs from an env file, skipping comments."""
    assignments: dict[str, str] = {}
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        match = ASSIGNMENT_PATTERN.match(line)
        if match is None:
            continue
        assignments[match.group("key")] = match.group("value").strip()
    return assignments


def _parse_declared_keys(text: str) -> set[str]:
    """Return every key declared in an env file, including commented entries."""
    keys: set[str] = set()
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if line.startswith("#"):
            line = line.lstrip("#").strip()
        if not line:
            continue
        match = ASSIGNMENT_PATTERN.match(line)
        if match is None:
            continue
        keys.add(match.group("key"))
    return keys


def test_env_example_exists_and_declares_expected_keys():
    declared_keys = _parse_declared_keys(_read(ENV_EXAMPLE_PATH))
    missing = sorted(set(EXPECTED_ENV_VARS) - declared_keys)
    assert not missing, (
        f"{ENV_EXAMPLE_PATH.relative_to(REPO_ROOT)} does not declare: {missing}"
    )


@pytest.mark.parametrize("variable", EXPECTED_ENV_VARS)
def test_api_docs_mention_documented_variable(variable: str):
    docs = _read(API_DOCS_PATH)
    # Word boundaries keep ``POSTGRES_DB`` from matching inside
    # ``TEST_POSTGRES_DB`` (and the same for the other POSTGRES_* pairs).
    pattern = re.compile(rf"\b{re.escape(variable)}\b")
    assert pattern.search(docs) is not None, (
        f"{API_DOCS_PATH.relative_to(REPO_ROOT)} does not mention {variable}"
    )


def test_env_example_and_docs_cover_all_settings_fields():
    from core.config import Settings

    expected = {
        name.upper()
        for name in Settings.model_fields
        if name not in NESTED_SETTINGS_FIELDS
    }
    expected.add("ADMIN_PASSWORD")

    declared_keys = _parse_declared_keys(_read(ENV_EXAMPLE_PATH))
    missing_env = sorted(expected - declared_keys)
    assert not missing_env, (
        f"{ENV_EXAMPLE_PATH.relative_to(REPO_ROOT)} does not declare Settings "
        f"fields: {missing_env}"
    )

    docs = _read(API_DOCS_PATH)
    missing_docs = sorted(
        variable
        for variable in expected
        if re.search(rf"\b{re.escape(variable)}\b", docs) is None
    )
    assert not missing_docs, (
        f"{API_DOCS_PATH.relative_to(REPO_ROOT)} does not mention Settings "
        f"fields: {missing_docs}"
    )


def test_env_example_uses_distinct_test_database():
    assignments = _parse_assignments(_read(ENV_EXAMPLE_PATH))
    app_db = assignments.get("POSTGRES_DB", "")
    test_db = assignments.get("TEST_POSTGRES_DB", "")
    assert app_db, "backend/.env.example must set POSTGRES_DB"
    assert test_db, "backend/.env.example must set TEST_POSTGRES_DB"
    assert test_db != app_db, (
        "TEST_POSTGRES_DB must differ from POSTGRES_DB so tests never wipe the "
        f"application database (both are {app_db!r})"
    )
