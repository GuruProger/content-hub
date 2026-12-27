# Local development

[← Back to README](../README.md)

## Backend setup

```bash
python3.12 -m venv backend/content-hub/.venv
source backend/content-hub/.venv/bin/activate
pip install -r backend/requirements.txt -r backend/requirements-dev.txt
```

Configuration is **env-only friendly**: `backend/.env` is optional and loaded only when present. Create it from `backend/.env.example` or export the variables directly, generate the JWT keys (or point `JWT_PRIVATE_KEY_PATH`/`JWT_PUBLIC_KEY_PATH` at existing ones — both files are validated at startup), then apply migrations:

```bash
cd backend/content-hub
alembic upgrade head
```

Run the app:

```bash
python main.py
```

`python main.py` enables uvicorn reload only when `APP_ENV=development`. Or run uvicorn directly with an explicit reload flag: `uvicorn main:app --reload`.

Environment-only example (no `.env` file):

```bash
export POSTGRES_DB=content_hub POSTGRES_USER=content_hub POSTGRES_PASSWORD='p@ss:word'
export POSTGRES_HOST=localhost POSTGRES_PORT=5432
export APP_ENV=development
cd backend/content-hub
alembic upgrade head
python main.py
```

Database URLs are built with proper escaping, so special characters in passwords (`@`, `:`, `/`, etc.) are supported. `TEST_POSTGRES_*` variables are only required when running the test suite; accessing the test URL without them raises a validation error instead of failing at import time. The test suite additionally fails fast before creating its engine unless all `TEST_POSTGRES_*` values are set and resolve to a different `(host, port, database)` target than the application database.

## Admin CLI

There is no public endpoint for the admin flag. Create an active administrator from the command line (uses the same username/email/password validation rules as registration).

The password is never accepted as a command-line argument because argv is visible in process listings and shell history. Supply it through `--password-stdin` (first line of stdin), `ADMIN_PASSWORD` via `Settings` (process environment overrides `backend/.env`), or an interactive prompt when stdin is a TTY (`--password-stdin` takes precedence over `ADMIN_PASSWORD`):

```bash
cd backend/content-hub
ADMIN_PASSWORD='change-me-8-to-30-chars' \
  python scripts/create_admin.py --username admin --email admin@example.com

printf '%s\n' 'change-me-8-to-30-chars' | \
  python scripts/create_admin.py --username admin --email admin@example.com --password-stdin
```

In Docker:

```bash
docker compose --env-file ./backend/.env exec \
  -e ADMIN_PASSWORD='change-me-8-to-30-chars' backend \
  python scripts/create_admin.py --username admin --email admin@example.com

printf '%s\n' 'change-me-8-to-30-chars' | docker compose --env-file ./backend/.env exec -T backend \
  python scripts/create_admin.py --username admin --email admin@example.com --password-stdin
```

The command exits non-zero when no password is available (non-interactive stdin without `ADMIN_PASSWORD` or `--password-stdin`, or an empty value), on invalid data, or if the username/email is already taken. `--password` is not a supported option. The admin can then ban/unban users via `PATCH /api/v1/users/{user_id}/status`.

## Quality checks

Ruff (lint + formatting) and Pyright are pinned in `backend/requirements-dev.txt` and run in CI:

```bash
cd backend/content-hub
ruff format --check .
ruff check .
pyright
```

Ruff configuration lives in `backend/content-hub/pyproject.toml` (target Python 3.12, line length 99, rules `E4,E7,E9,F,I`; generated Alembic revisions are excluded). Pyright includes application modules, tests, scripts, and migrations via `pyrightconfig.json` with zero errors enforced.

The frontend enforces Prettier formatting and ESLint (flat config via `@nuxt/eslint`, with formatting rules delegated to Prettier) in CI:

```bash
cd frontend
corepack yarn format:check
corepack yarn lint
```

Dependency audits are also part of the tooling (`pip-audit` is pinned in `backend/requirements-dev.txt`):

```bash
pip-audit -r backend/requirements.txt
cd frontend && corepack yarn audit
```

CI runs both audits as blocking gates: `pip-audit` fails on any new advisory (with an explicit temporary ignore for `CVE-2026-137940` in Pillow, which has no fixed release yet), and the frontend audit fails on any reported advisory (the current Nuxt 4 dependency tree has none). `black` was removed from `backend/requirements-dev.txt`; `ruff format --check .` and Ruff lint are the enforced Python checks.

The frontend keeps three forced Yarn `resolutions` (`glob`, `minimatch`, `tar`) on patched transitive versions; without them the Nuxt/Nitro dependency tree reports moderate/high advisories, so the strict `yarn audit` gate depends on them. Revisit them when upstream Nuxt/Nitro raises its minimum versions. PrimeVue stays pinned to the MIT-licensed 4.x line: PrimeVue 5 is published under the PrimeUI License, which requires a license key and displays an "Invalid PrimeUI License" notice without one (the PrimeUI License recommends the MIT line for open-source projects; if you adopt v5 with a key, pass it through `NUXT_PUBLIC_PRIMEUI_LICENSE`). Dependabot ignores major updates for `primevue`, `@primevue/nuxt-module`, and `@primeuix/themes`. Dependency updates are automated weekly via `.github/dependabot.yml` (pip, npm, Docker Compose/Dockerfiles, and GitHub Actions, with minor/patch grouped); major upgrades and the temporary Pillow ignore are handled manually.

## Tests

Tests require a running PostgreSQL 17 database configured via the `TEST_POSTGRES_*` variables in `backend/.env` (or the environment). The migration tests additionally connect to the `postgres` maintenance database to create and drop temporary databases; no temporary databases remain afterward.

```bash
cd backend/content-hub
TEST_POSTGRES_PORT=5432 POSTGRES_PORT=5432 python -m pytest -q
```

CI runs the same suite with coverage gates: `python -m pytest -q --cov=api --cov=core --cov=crud --cov=utils --cov=scripts --cov=main --cov-fail-under=78` (the current baseline is ~80% statements; `pytest-cov` is pinned in `backend/requirements-dev.txt`).

If PostgreSQL listens on a custom port, adjust `TEST_POSTGRES_PORT`/`POSTGRES_PORT`. `tests/conftest.py` defers database validation and engine creation to fixtures (none of the static tests open a connection), requires all `TEST_POSTGRES_*` values and a target (`host`, `port`, `database`) different from the application database after normalizing host case and loopback aliases (`localhost`/`127.0.0.0/8`/`::1`/`0.0.0.0`/`::`), drops and recreates the schema once per session, and truncates every table with `RESTART IDENTITY CASCADE` after each database-using test so tests are isolated and order-independent. `tests/test_docs_env_drift.py` statically checks that `backend/.env.example` and the API docs advertise the same environment variables and that the template uses a distinct `TEST_POSTGRES_DB`. `tests/test_migrations.py` verifies upgrade/downgrade on a clean database and on a database populated at revision `2cea66e32356`, including downgrade back to base, checks schema defaults/indexes/cascading foreign keys, UTC timestamp defaults, hot-query indexes, the redundant single-column index drop, the `auth_session` table, runs `alembic check`, and exercises `scripts/migrate.py` (temporary database, advisory-lock contention, invalid timeout values, and unreachable-database timeout). Migration `9b4e7c2a6d18` lowercases existing usernames/emails; its downgrade is intentionally a no-op because the normalization is irreversible. Additional hardening coverage includes draft visibility, hidden banned/deleted content, refresh rotation/reuse detection and per-device sessions, rate limiting, missing `exp`/`iat` rejection, JWT key validation, soft-delete/profile hardening, avatar hardening, previews/validation/limits, bookmarks, related stories, writers directory, RSS/sitemap/robots, request-size limits, likes error mapping, and the admin CLI (all tests use real PostgreSQL).
