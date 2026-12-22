# Content Hub

Backend for a blog / article platform: users, articles with tags, comments, likes (for articles and comments), and JWT authentication. The Nuxt 3 frontend is an early scaffold.

## Features

- **Users** — creation via `POST /jwt/register/`, public profile lookup (`id`, `username`, `bio`, `created_at`, `rating`, `avatar` — no `email`, `is_admin`, or `status`), owner-only profile update with hardened avatar uploads (allowlist, 5 MB / 2000×2000 limits, threadpool re-encoding), idempotent soft delete that anonymizes and frees username/email, and admin-only account status management (ban/unban).
- **Auth** — JWT (RS256) login and registration returning an `access_token` + `refresh_token` pair (`token_type`, `expires_in`), refresh via `POST /jwt/refresh/`, token revocation via per-user `token_version` and `POST /jwt/logout/`, current-user lookup via `GET /jwt/users/me/` (includes `id`, `email`, and `is_admin`), inactive-account rejection, and ownership checks on private endpoints. Tokens are bound to the immutable user `id` in `sub` plus the current `ver`.
- **Articles** — CRUD, tags, paginated lists (`limit`/`offset` with `total`) and sorting (`created_at`, `updated_at`, `rating`; `asc`/`desc`), published/draft visibility (drafts are 404 to non-owners; owners can filter their user list by `published`), and `GET /api/v1/articles/suggested/` with `tags`, `start_date`, `end_date`, `user_id`, and `include_content` filters. Article responses include `author {id, username}`, `like_count`, and `is_liked`; `rating` remains a separate field.
- **Comments** — CRUD with draft visibility, ownership checks, 1–10000 character content, paginated/sortable lists by article and by user, and `author` plus like aggregates (`like_count`, `is_liked`) on every comment response.
- **Likes** — likes for articles and for comments with draft visibility, SQLSTATE-based duplicate/FK error mapping, `created_at` on all like responses, and paginated/sortable lists by target and by user.
- **Operations** — `GET /health` liveness/readiness check, wait-and-advisory-lock migrations before uvicorn, fixed container port `8000` with Compose `BACKEND_PORT` host mapping, structured request logging with one traceback per unhandled error, and generic `500 Internal server error` responses.
- **CORS** — allowed origins configured from the `CORS_ORIGINS` environment variable.
- **Test suite** — pytest + httpx against a real PostgreSQL database, including migration tests on temporary databases.
- **Quality gates** — Ruff lint/import checks and Pyright type checking, run in CI alongside the test suite.

## Tech stack

Python 3.12, FastAPI, SQLAlchemy 2 (async) + asyncpg, Alembic, Pydantic v2, PyJWT (RS256), bcrypt, Pillow, PostgreSQL, Docker Compose.
Frontend scaffold: Nuxt 3, Vue 3, PrimeVue.

## Project structure

```
backend/
  Dockerfile, entrypoint.sh       # non-root image; entrypoint runs migrate.py then uvicorn on :8000
  requirements.txt, requirements-dev.txt
  .env.example
  docs/api-endpoints.md           # full API reference
  content-hub/
    main.py                       # FastAPI app entry point / create_app()
    pyproject.toml, pyrightconfig.json
    alembic.ini, alembic/         # database migrations
    api/                          # auth, health + v1 routers (users, articles, comments, likes)
    core/                         # config, logging, models, schemas
    crud/                         # database access layer
    scripts/create_admin.py       # admin CLI
    utils/
    keys/                         # JWT keys (gitignored, generate locally)
    tests/                        # pytest suite + migration tests (temp databases)
    fake_data.py                  # Faker-based data generator (idempotent tags/users)
frontend/                         # Nuxt 3 scaffold (no pages/components yet)
docker-compose.yml
```

## Quick start (Docker)

1. Copy the env template and fill it in (`APP_ENV=development` is set in the template):

   ```bash
   cp backend/.env.example backend/.env
   ```

2. Generate JWT keys in `backend/content-hub/keys/`:

   ```bash
   mkdir -p backend/content-hub/keys
   openssl genpkey -algorithm RSA -out backend/content-hub/keys/jwt-private.pem -pkeyopt rsa_keygen_bits:2048
   openssl rsa -pubout -in backend/content-hub/keys/jwt-private.pem -out backend/content-hub/keys/jwt-public.pem
   ```

3. Start the stack:

   ```bash
   docker compose --env-file ./backend/.env up --build
   ```

   Backend is available at `http://localhost:${BACKEND_PORT:-8000}`. Compose overrides `POSTGRES_HOST=postgres_db` and `POSTGRES_PORT=5432` inside the backend container; the PostgreSQL and backend ports are published on the host using `POSTGRES_PORT` and `BACKEND_PORT` (defaults `5432` and `8000`). The backend container always listens on port `8000`; `BACKEND_PORT` only changes the published host port (for example `BACKEND_PORT=9000 docker compose --env-file ./backend/.env up --build` publishes `9000:8000`).

Docker notes:

- The backend image runs as non-root UID/GID `1000` (matching the default Linux host user so read-only key mounts remain readable).
- `backend/.env` and JWT keys are **not** copied into the image (`.dockerignore` excludes them). Secrets arrive via env vars, and keys are mounted read-only at `/app/content-hub/keys`.
- The Compose PostgreSQL service (`postgres:17`) and backend both use `restart: always`; PostgreSQL has a `pg_isready` healthcheck and the backend starts only after it is healthy.
- `backend/entrypoint.sh` runs `python scripts/migrate.py` before starting uvicorn (no reload in the container). The script waits for PostgreSQL (default timeout `60` seconds, override with `MIGRATE_TIMEOUT_SECONDS`), takes a PostgreSQL advisory lock so concurrent replicas apply migrations one at a time, runs `alembic upgrade head`, releases the lock, and exits non-zero on timeout or failure.
- The backend image defines a `HEALTHCHECK` against `GET http://127.0.0.1:8000/health`; verify manually with `curl http://localhost:${BACKEND_PORT:-8000}/health` → `{"status":"ok"}`.

## Admin CLI

There is no public endpoint for the admin flag. Create an active administrator from the command line (uses the same username/email/password validation rules as registration).

The password is never accepted as a command-line argument because argv is visible in process listings and shell history. Supply it through `ADMIN_PASSWORD`, `--password-stdin` (first line of stdin), or an interactive prompt when stdin is a TTY (`--password-stdin` takes precedence over `ADMIN_PASSWORD`):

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

## Local development

```bash
python3.12 -m venv backend/content-hub/.venv
source backend/content-hub/.venv/bin/activate
pip install -r backend/requirements.txt -r backend/requirements-dev.txt
```

Configuration is **env-only friendly**: `backend/.env` is optional and loaded only when present. Create it from `backend/.env.example` or export the variables directly, generate the JWT keys as shown above, then apply migrations:

```bash
cd backend/content-hub
alembic upgrade head
```

Run the app:

```bash
python main.py
```

Or with uvicorn: `uvicorn main:app --reload`.

Environment-only example (no `.env` file):

```bash
export POSTGRES_DB=content_hub POSTGRES_USER=content_hub POSTGRES_PASSWORD='p@ss:word'
export POSTGRES_HOST=localhost POSTGRES_PORT=5432
export APP_ENV=development
cd backend/content-hub
alembic upgrade head
python main.py
```

Database URLs are built with proper escaping, so special characters in passwords (`@`, `:`, `/`, etc.) are supported. `TEST_POSTGRES_*` variables are only required when running the test suite; accessing the test URL without them raises a validation error instead of failing at import time.

## Environment variables

All backend settings come from environment variables, optionally loaded from `backend/.env` (copy `backend/.env.example`). Environment variables take precedence over the file. Key application settings:

| Variable | Default | Description |
|----------|---------|-------------|
| `APP_ENV` | `production` | `development`, `test`, or `production`; required guard for `DISABLE_AUTH` |
| `LOG_LEVEL` | `INFO` | Logging level (for example `DEBUG`, `INFO`, `WARNING`) |
| `DISABLE_AUTH` | `false` | Development/test auth bypass; requests run as the persisted `dev` user |
| `BACKEND_PORT` | `8000` | HTTP port for local/Docker runs (Compose publishes `${BACKEND_PORT:-8000}`) |
| `CORS_ORIGINS` | `http://localhost:3000,http://127.0.0.1:3000` | Comma-separated allowed CORS origins; whitespace/empty entries are ignored, and an empty value disables cross-origin access |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `10` | Access-token lifetime in minutes (`expires_in` in token responses is this value in seconds) |
| `REFRESH_TOKEN_EXPIRE_DAYS` | `7` | Refresh-token lifetime in days |

The template also contains the PostgreSQL and test-database variables (`POSTGRES_*`, `TEST_POSTGRES_*`). `MIGRATE_TIMEOUT_SECONDS` (default `60`) controls how long `scripts/migrate.py`/the container entrypoint waits for PostgreSQL and the migration advisory lock. `ADMIN_PASSWORD` is read only by `scripts/create_admin.py` (prefer `--password-stdin` or an interactive prompt outside Docker).

> **Security:** `DISABLE_AUTH=true` is accepted only when `APP_ENV` is `development` or `test`. With any other `APP_ENV` (including the default `production`), `create_app()` raises `RuntimeError` and the app refuses to start. Both access and refresh tokens embed the user's `token_version` (`ver`) and are revoked together by `POST /jwt/logout/`, password changes, status changes, and account deletion. See the API reference for details.

## Quality checks

Ruff and Pyright are pinned in `backend/requirements-dev.txt` and run in CI:

```bash
cd backend/content-hub
ruff check .
pyright
```

Ruff configuration lives in `backend/content-hub/pyproject.toml` (target Python 3.12, line length 99, rules `E4,E7,E9,F,I`; generated Alembic revisions are excluded). Pyright includes application modules, tests, scripts, and migrations via `pyrightconfig.json` with zero errors enforced.

## Tests

Tests require a running PostgreSQL 17 database configured via the `TEST_POSTGRES_*` variables in `backend/.env` (or the environment). The migration tests additionally connect to the `postgres` maintenance database to create and drop temporary databases; no temporary databases remain afterward.

```bash
cd backend/content-hub
TEST_POSTGRES_PORT=5432 POSTGRES_PORT=5432 python -m pytest -q
```

If PostgreSQL listens on a custom port, adjust `TEST_POSTGRES_PORT`/`POSTGRES_PORT`. The main test suite creates and drops its tables itself (`tests/conftest.py`); creating tests use unique usernames/emails so a second run against a non-empty database stays green. `tests/test_migrations.py` verifies upgrade/downgrade on a clean database and on a database populated at revision `2cea66e32356`, checks schema defaults/indexes/cascading foreign keys, UTC timestamp defaults, runs `alembic check`, and exercises `scripts/migrate.py` (temporary database, advisory-lock contention, and unreachable-database timeout). Additional hardening coverage includes draft visibility, refresh/logout revocation, avatar hardening, previews/validation/limits, likes error mapping, and the admin CLI (all tests use real PostgreSQL).

## API documentation

Full endpoint reference: [`backend/docs/api-endpoints.md`](backend/docs/api-endpoints.md) (includes `/health`, admin status management, registration validation/`409`, logging/error behavior, and environment variables).

## Frontend

The frontend in `frontend/` is a Nuxt 3 scaffold (no `pages/` or `components/` yet). To run it:

```bash
cd frontend
yarn install
yarn dev
```

## CI

GitHub Actions workflow `.github/workflows/ci.yml` runs two jobs on pushes to `main`, pull requests, and manual dispatch:

- **quality** — installs dependencies and runs `ruff check .` and `pyright` in `backend/content-hub`.
- **tests** — starts a PostgreSQL 17 service, generates JWT keys, creates `backend/.env`, and runs `pytest -q` (including migration tests).
