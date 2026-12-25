# Content Hub

**A full-stack publishing platform for long-form software writing.** Content Hub pairs a FastAPI + PostgreSQL backend — users, articles with tags, comments, likes (on articles and comments), bookmarks, RSS/sitemap/robots, and RS256 JWT authentication — with a Nuxt 4 + PrimeVue 4 single-page frontend styled as an editorial print journal ("Grid & Ink") covering auth, discovery, articles, comments, likes, saves and profiles.

![Content Hub home feed with the featured story](docs/screenshots/home.png)

## Contents

- [Screenshots](#screenshots)
- [Features](#features)
- [Tech stack](#tech-stack)
- [Project structure](#project-structure)
- [Quick start (Docker)](#quick-start-docker)
- [Admin CLI](#admin-cli)
- [Local development](#local-development)
- [Environment variables](#environment-variables)
- [Quality checks](#quality-checks)
- [Tests](#tests)
- [API documentation](#api-documentation)
- [Frontend](#frontend)
- [CI](#ci)

## Screenshots

Captured from the production frontend build with sample content:

| Article reader | Writers directory |
| --- | --- |
| ![Article page with table of contents, reading progress and comments](docs/screenshots/article.png) | ![Writers directory with search and contributor list](docs/screenshots/writers.png) |

| Profile | Saved stories |
| --- | --- |
| ![Author profile with published stories](docs/screenshots/profile.png) | ![Saved stories reading list](docs/screenshots/saved.png) |

| Story editor | Sign in |
| --- | --- |
| ![New story editor with Write and Preview tabs](docs/screenshots/editor.png) | ![Sign in page](docs/screenshots/login.png) |

## Features

- **Users** — creation via `POST /jwt/register/` (username charset/length and reserved-name rules, lowercase storage, password 8–30 chars and ≤72 UTF-8 bytes), public profile lookup (`id`, `username`, `bio`, `created_at`, `rating`, `avatar` — no `email`, `is_admin`, or `status`; soft-deleted users return `404`), public writers directory (`GET /api/v1/users/`: active writers with published-story counts, `q` search over username/bio, pagination), owner-only profile update (email/password changes require `current_password`; hardened avatar uploads with EXIF orientation, allowlist, 5 MB / 2000×2000 limits, threadpool re-encoding), idempotent soft delete that anonymizes and frees username/email, and admin-only account status management (ban/unban, with at least one active admin preserved).
- **Auth** — JWT (RS256) login and registration returning an `access_token` + `refresh_token` pair (`token_type`, `expires_in`), refresh via `POST /jwt/refresh/`, token revocation via per-user `token_version` and `POST /jwt/logout/`, current-user lookup via `GET /jwt/users/me/` (includes `id`, `email`, and `is_admin`), inactive-account rejection, and ownership checks on private endpoints. Tokens are bound to the immutable user `id` in `sub` plus the current `ver`; both `exp` and `iat` are required. JWT key paths are configurable (`JWT_PRIVATE_KEY_PATH`/`JWT_PUBLIC_KEY_PATH`) and validated at startup. `DISABLE_AUTH` fails closed if the persisted `dev` user is not active.
- **Articles** — CRUD, tags (normalized/deduplicated, order persisted via `ArticleTag.position`, concurrently safe tag upsert, scoped unused-tag cleanup, public tag directory `GET /api/v1/tags/`), paginated lists (`limit`/`offset` with `total`; article lists cap `offset` at `1,000,000`) and sorting (`created_at`, `updated_at`, `rating`, `like_count`; `asc`/`desc`), published/draft visibility (drafts are 404 to non-owners; owners can filter their user list by `published`), blank/whitespace-only title/content rejection (`422`), and `GET /api/v1/articles/suggested/` with `tags`, `q` search (title/content, escaped literals), `start_date`, `end_date` (half-open day boundary, inclusive through `23:59:59.999999`), `user_id` and `include_content` filters. `GET /api/v1/articles/{id}/related` returns published stories sharing tags (`limit` 1–10, default 4). Article responses include `author {id, username}`, `like_count`, `comment_count`, `is_liked`, and `is_saved`; `rating` remains a separate field.
- **Bookmarks** — authenticated saved stories at `/api/v1/bookmarks/`: idempotent-safe create/delete semantics (`403 No access.` for another user's `user_id`, `400 Bookmark already exists`, `404` for invisible targets) and a paginated list ordered by save time, excluding content hidden by banned/deleted authors.
- **Comments** — CRUD with draft visibility, ownership checks, 1–10000 character content (whitespace-only/NUL rejected with `422`), SQLSTATE-based duplicate/FK error mapping, database-cascaded cleanup (`passive_deletes=True`), rowcount-based idempotent delete (concurrent double-delete → `404`), paginated/sortable lists by article and by user, article `comment_count`, and `author` plus like aggregates (`like_count`, `is_liked`) on every comment response; user comment lists include `article_title` for navigation.
- **Likes** — likes for articles and for comments with draft visibility, SQLSTATE-based duplicate/FK error mapping, `created_at` on all like responses, rowcount-based idempotent delete (concurrent double-delete → `404`), and paginated/sortable lists by target and by user.
- **Feeds & SEO** — public RSS 2.0 feed at `/feed.xml` (`limit` 1–50, `tag` and `user_id` filters, `Cache-Control: public, max-age=300`), XML sitemap at `/sitemap.xml` (switching to a `<sitemapindex>` with `/sitemap/{n}.xml` chunks, 50,000 URLs per file, once the URL count exceeds the protocol limit), and crawler rules at `/robots.txt`; all links are built from the validated bare-origin `SITE_URL`. Content from banned/soft-deleted authors is hidden from every public surface.
- **Operations** — `GET /health` liveness/readiness check, wait-and-advisory-lock migrations before uvicorn, fixed container port `8000` with Compose `BACKEND_PORT` host mapping, 10 MiB request-body limit returning `413` before auth/parsing (plus a separate 5 MB avatar limit), structured request logging with `X-Request-ID` propagation/correlation and one traceback per unhandled error, hidden SQL bind parameters, pool pre-ping/10-second connect timeout, generic `500 Internal server error` responses, and a reduced single-column foreign-key index set (composite hot-query indexes cover those lookups).
- **CORS** — allowed origins configured from the `CORS_ORIGINS` environment variable; wildcard `*` entries are rejected.
- **Test suite** — pytest + httpx against a real PostgreSQL database, including migration tests on temporary databases and static docs/env drift checks. Tests defer database connection to fixtures, require a test target distinct from the application database (loopback aliases normalized), drop/recreate their own schema once per session, and truncate all tables after each database test for order-independent runs. Frontend unit tests (Vitest) and Playwright smoke tests cover the SPA.
- **Quality gates** — Ruff lint/import checks and formatting (`ruff format --check`), Pyright type checking, ESLint + Prettier checks, Vitest, production build and Playwright smoke tests run in CI alongside the backend suite; dependency audits (`pip-audit` and `yarn audit`) are blocking (the frontend lockfile is advisory-free; Python ignores only the unpatched Pillow CVE explicitly). Dependabot (`.github/dependabot.yml`) tracks pip, npm, Docker, and GitHub Actions updates weekly.

## Tech stack

Python 3.12, FastAPI, SQLAlchemy 2 (async) + asyncpg, Alembic, Pydantic v2, PyJWT (RS256), bcrypt, Pillow, PostgreSQL, Docker Compose.
Frontend: Nuxt 4 (SPA, `ssr: false`), Vue 3, PrimeVue 4 (`@primevue/nuxt-module`, custom Grid & Ink preset, MIT), TypeScript, Vitest, Playwright, Yarn 1 via Corepack.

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
    api/                          # auth, health, feed/sitemap/robots + v1 routers
                                  # (users/writers, articles, comments, likes, tags, bookmarks)
    core/                         # config, logging, middleware, models, schemas
    crud/                         # database access layer
    scripts/create_admin.py       # admin CLI
    scripts/migrate.py            # wait-for-DB + advisory-lock Alembic runner
    utils/
    keys/                         # JWT keys (gitignored, generate locally)
    tests/                        # pytest suite + migration tests (temp databases)
    fake_data.py                  # Faker-based data generator (idempotent tags/users)
frontend/                         # Nuxt 4 + PrimeVue 4 SPA (Grid & Ink design)
  nuxt.config.ts                  # runtime config, PrimeVue module options
  app/                            # Nuxt app source directory (~ alias)
    app.vue, error.vue
    theme/grid-ink.ts             # PrimeVue preset
    assets/css/main.css           # Grid & Ink layout and components
    composables/, middleware/, plugins/ # auth store, API client, route guards
    pages/, components/, utils/, types/ # routes, UI, helpers, API types
  server/routes/, server/utils/   # Nitro proxies for /robots.txt, /sitemap.xml, /sitemap/{n}.xml
  e2e/                            # Playwright smoke suite
  Dockerfile                      # multi-stage production image (:3000)
docker-compose.yml
.github/workflows/ci.yml
.github/dependabot.yml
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

   Backend is available at `http://localhost:${BACKEND_PORT:-8000}` and the frontend at `http://localhost:3000`. Compose overrides `POSTGRES_HOST=postgres_db` and `POSTGRES_PORT=5432` inside the backend container; the PostgreSQL, backend and frontend ports are published on loopback only (`127.0.0.1:${POSTGRES_PORT:-5432}`, `127.0.0.1:${BACKEND_PORT:-8000}`, `127.0.0.1:3000`), so they are not exposed on other network interfaces. The backend container always listens on port `8000`; `BACKEND_PORT` only changes the published host port (for example `BACKEND_PORT=9000 docker compose --env-file ./backend/.env up --build` publishes `127.0.0.1:9000:8000` and passes `NUXT_PUBLIC_API_BASE=http://localhost:9000` to the frontend container, so the browser calls the right backend port). Keep `SITE_URL` in `backend/.env` (default `http://localhost:3000`) aligned with the public frontend origin, since the RSS feed, sitemap and robots file embed it.

Docker notes:

- The backend image runs as non-root UID/GID `1000` (matching the default Linux host user so read-only key mounts remain readable). Only application sources are copied; development files (`fake_data.py`, `pyrightconfig.json`, tests, docs) are excluded. The bind-mounted JWT keys must be readable by UID `1000` inside the container; if your host user has another UID or restrictive permissions and the backend exits with a missing/unreadable key error, grant local read access to the key files/group or override the container user (CI makes its throwaway keys `chmod 644` for this reason).
- `backend/.env`, `backend/.env.example`, and JWT keys are **not** copied into the image (`.dockerignore` excludes them along with `**/*.pem`, `.venv`, and caches). Secrets arrive via env vars, and keys are mounted read-only at `/app/content-hub/keys`.
- The Compose PostgreSQL service (`postgres:17`, digest-pinned) receives only `POSTGRES_DB`, `POSTGRES_USER`, and `POSTGRES_PASSWORD`, each required through `${VAR:?...}` interpolation; it has no `env_file`. Starting Compose without `--env-file ./backend/.env` fails fast. The backend service reads `backend/.env` via `env_file` and overrides `POSTGRES_HOST=postgres_db`/`POSTGRES_PORT=5432` internally. All three services use `restart: always`; PostgreSQL has a `pg_isready` healthcheck and the backend starts only after it is healthy.
- `backend/entrypoint.sh` runs `python scripts/migrate.py` before starting uvicorn (no reload in the container). The script waits for PostgreSQL, takes a PostgreSQL advisory lock so concurrent replicas apply migrations one at a time, runs `alembic upgrade head`, releases the lock, and exits non-zero on timeout or failure. `MIGRATE_TIMEOUT_SECONDS` (default `60`, read through `Settings`) sets the deadline; an invalid value prints `Invalid MIGRATE_TIMEOUT_SECONDS` and exits with code `2`.
- The backend image defines a `HEALTHCHECK` against `GET http://127.0.0.1:8000/health` with `--start-period=90s` to cover the DB wait and migrations; verify manually with `curl http://localhost:${BACKEND_PORT:-8000}/health` → `{"status":"ok"}`.
- The Compose `frontend` service builds `frontend/Dockerfile` (digest-pinned Node base image), publishes `127.0.0.1:3000`, waits for the backend to become healthy (`depends_on: condition: service_healthy`), and has its own HTTP healthcheck (`GET /`). It receives `NUXT_PUBLIC_API_BASE`, defaulting to `http://localhost:${BACKEND_PORT:-8000}` for browser requests, and `NUXT_API_INTERNAL_BASE=http://backend:8000` so its Nitro server routes proxy `/robots.txt`, `/sitemap.xml`, and `/sitemap/{n}.xml` to the backend over the Compose network. Override `NUXT_PUBLIC_API_BASE` (shell env or Compose override) when the browser reaches the backend at a different address, e.g. from another host.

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

## Local development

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

## Environment variables

All backend settings come from environment variables, optionally loaded from `backend/.env` (copy `backend/.env.example`). Environment variables take precedence over the file. Key application settings:

| Variable | Default | Description |
|----------|---------|-------------|
| `APP_ENV` | `production` | `development`, `test`, or `production`; required guard for `DISABLE_AUTH` and enables `python main.py` reload only in `development` |
| `BACKEND_PORT` | `8000` | HTTP port for local/Docker runs (Compose publishes `127.0.0.1:${BACKEND_PORT:-8000}:8000`); valid range `1`–`65535` |
| `LOG_LEVEL` | `INFO` | Logging level; case-insensitive, restricted to `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` |
| `DISABLE_AUTH` | `false` | Development/test auth bypass; requests run as the persisted `dev` user. If that user exists but is not `active`, requests return `403 Disabled-auth dev user is not active` (no auto-reactivation). |
| `CORS_ORIGINS` | `http://localhost:3000,http://127.0.0.1:3000` | Comma-separated allowed CORS origins; whitespace/empty entries are ignored, an empty value disables cross-origin access, and a `*` entry is rejected at configuration load |
| `SITE_URL` | `http://localhost:3000` | Public frontend bare origin (`scheme://host[:port]`) embedded in `/feed.xml`, `/sitemap.xml` and `/robots.txt` links; validated at load (http/https, no credentials/path/query/fragment/whitespace) and normalized without a trailing slash |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `10` | Access-token lifetime in minutes (`expires_in` in token responses is this value in seconds); `> 0` and `<= 43200` (30 days) |
| `REFRESH_TOKEN_EXPIRE_DAYS` | `7` | Refresh-token lifetime in days; `> 0` and `<= 3650` (10 years) |
| `POOL_SIZE` | `10` | SQLAlchemy connection pool size; must be `> 0` |
| `MAX_OVERFLOW` | `20` | Maximum overflow connections above `POOL_SIZE`; must be `> 0` |
| `MIGRATE_TIMEOUT_SECONDS` | `60` | Deadline in seconds for `scripts/migrate.py`/the container entrypoint while waiting for PostgreSQL, taking the advisory lock and running migrations; finite and `> 0`, read through `Settings` (process environment overrides `backend/.env`); invalid values exit with code `2` |
| `JWT_PRIVATE_KEY_PATH` | `keys/jwt-private.pem` under `backend/content-hub` | RS256 private key path; relative paths resolve against `backend/content-hub`, `~` is expanded; missing/unreadable fails startup |
| `JWT_PUBLIC_KEY_PATH` | `keys/jwt-public.pem` under `backend/content-hub` | RS256 public key path; same rules as the private key |
| `ADMIN_PASSWORD` | — (unset) | Optional CLI-only password for `scripts/create_admin.py`, read through `Settings` (process environment overrides `backend/.env`); the template ships it commented out, and it is not used by the API |

The template also contains the PostgreSQL and test-database variables (`POSTGRES_*` with placeholder DB/user/password and `TEST_POSTGRES_*`), sets `TEST_POSTGRES_DB=content-hub-test` (distinct from `POSTGRES_DB`), includes `MIGRATE_TIMEOUT_SECONDS=60`, and ships `# ADMIN_PASSWORD=` commented out. Ports must be within `1`–`65535`; pool sizing settings (`POOL_SIZE`/`MAX_OVERFLOW`) must be `> 0`. `ADMIN_PASSWORD` is consumed only by `scripts/create_admin.py` (prefer `--password-stdin` or an interactive prompt outside Docker). Invalid configuration (bad ports, non-positive/over-limit token TTLs, invalid `LOG_LEVEL`, wildcard CORS entry, non-bare-origin `SITE_URL`, non-positive pool sizes, non-positive/non-finite `MIGRATE_TIMEOUT_SECONDS`, invalid key files) fails at startup (migration script failures for invalid timeout exit with code `2`).

Frontend runtime variables (Nuxt only; not read by the backend):

| Variable | Default | Description |
|----------|---------|-------------|
| `NUXT_PUBLIC_API_BASE` | `http://localhost:8000` | Browser-facing API base URL exposed through `runtimeConfig.public.apiBase`; Compose sets it to `http://localhost:${BACKEND_PORT:-8000}` |
| `NUXT_API_INTERNAL_BASE` | `http://localhost:8000` | Server-side (Nitro) upstream origin used by the `/robots.txt`, `/sitemap.xml`, and `/sitemap/{n}.xml` proxy routes; Compose sets it to `http://backend:8000` |

> **Security:** `DISABLE_AUTH=true` is accepted only when `APP_ENV` is `development` or `test`. With any other `APP_ENV` (including the default `production`), `create_app()` raises `RuntimeError` and the app refuses to start. Both access and refresh tokens embed the user's `token_version` (`ver`) and are revoked together by `POST /jwt/logout/`, password changes, status changes, and account deletion; tokens are also rejected if `exp`/`iat` are missing or the key files cannot be loaded. See the API reference for details.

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

If PostgreSQL listens on a custom port, adjust `TEST_POSTGRES_PORT`/`POSTGRES_PORT`. `tests/conftest.py` defers database validation and engine creation to fixtures (none of the static tests open a connection), requires all `TEST_POSTGRES_*` values and a target (`host`, `port`, `database`) different from the application database after normalizing host case and loopback aliases (`localhost`/`127.0.0.0/8`/`::1`/`0.0.0.0`/`::`), drops and recreates the schema once per session, and truncates every table with `RESTART IDENTITY CASCADE` after each database-using test so tests are isolated and order-independent. `tests/test_docs_env_drift.py` statically checks that `backend/.env.example` and the API docs advertise the same environment variables and that the template uses a distinct `TEST_POSTGRES_DB`. `tests/test_migrations.py` verifies upgrade/downgrade on a clean database and on a database populated at revision `2cea66e32356`, including downgrade back to base, checks schema defaults/indexes/cascading foreign keys, UTC timestamp defaults, hot-query indexes, the redundant single-column index drop, runs `alembic check`, and exercises `scripts/migrate.py` (temporary database, advisory-lock contention, invalid timeout values, and unreachable-database timeout). Migration `9b4e7c2a6d18` lowercases existing usernames/emails; its downgrade is intentionally a no-op because the normalization is irreversible. Additional hardening coverage includes draft visibility, hidden banned/deleted content, refresh/logout revocation, missing `exp`/`iat` rejection, JWT key validation, soft-delete/profile hardening, avatar hardening, previews/validation/limits, bookmarks, related stories, writers directory, RSS/sitemap/robots, request-size limits, likes error mapping, and the admin CLI (all tests use real PostgreSQL).

## API documentation

Full endpoint reference: [`backend/docs/api-endpoints.md`](backend/docs/api-endpoints.md) (includes `/health`, admin status management, registration validation/`409`, logging/error behavior, and environment variables).

## Frontend

The frontend in `frontend/` is a Nuxt 4 SPA (client-side rendering, `ssr: false`) styled with the Grid & Ink editorial design system (paper/ink/signal red, 12-column grid, PrimeVue 4 components with a custom preset). Its source lives in `frontend/app/` (Nuxt's default `app/` directory, aliased as `~`); Nitro routes stay in `frontend/server/`. It covers:

- **Auth** — sign in, registration with client validation, logout (refresh+retry if the access token expired, with unsaved-draft confirm), persisted session in `localStorage`, single-flight refresh-token rotation on `401`, resilient init/refresh that preserves the session on network/5xx errors, and route guards for private pages.
- **Feed & discovery** — featured story, latest list, pagination, tag filter (`/?tag=…`), full-text search (`?q=`), sorting (new/top/updated), server-backed topics (tag directory) with fallback, RSS alternate link and topic/author feed links, and honest empty/error/out-of-range-page states.
- **Articles** — view (safe text rendering for paragraphs, `##` headings, `>` quotes and fenced code; no `v-html`), table of contents with unique anchored headings, reading-progress bar, copy-link button with clipboard fallback, related stories section, comment counts, create/edit in an editor with live Write/Preview tabs, local draft autosave/restore and unsaved-changes guard, publish/unpublish, delete with confirmation, drafts visible only to the owner.
- **Likes, comments & saved** — like/unlike articles and comments with reconciled state, comment sort toggle (Oldest/Newest), create/edit/delete comments with pagination, Save/Saved bookmark controls on cards and the article page, and a protected `/saved` list with pagination and removal.
- **Profile** — public profile with avatar (base64 data URI or initials, with fallback badges in the writers directory), published stories, comments tab, owner tabs for all/published/drafts, and settings for username, bio, avatar upload, email and password changes (both require `current_password`), logout and soft account deletion.
- **Writers directory** — searchable `/writers` page with active writers, published-story counts, pagination and initials badges.
- **SEO routes** — the Nuxt/Nitro server proxies `/robots.txt`, `/sitemap.xml`, and `/sitemap/{n}.xml` chunks from the backend (`frontend/server/routes/robots.txt.ts`, `sitemap.xml.ts`, `sitemap/[chunk].ts` via `proxyUpstreamText`), preserving `Content-Type`/`Cache-Control` (invalid chunk names return `404`) and returning `502` when the backend is unreachable. In Compose `NUXT_API_INTERNAL_BASE=http://backend:8000` points these routes at the API container.
- **Other pages** — `/about`, `/login`, `/register`, and a styled 404/error page.

Routes: `/`, `/writers`, `/saved`, `/login`, `/register`, `/articles/new`, `/articles/:id`, `/articles/:id/edit`, `/users/:id`, `/about`.

The frontend expects the backend at `http://localhost:8000` by default (allowed by the backend CORS defaults for `http://localhost:3000`). Override with `NUXT_PUBLIC_API_BASE` (read at runtime through Nuxt `runtimeConfig.public.apiBase`; Nuxt Nitro honors the `NUXT_PUBLIC_API_BASE` runtime env var without a rebuild) and set `NUXT_API_INTERNAL_BASE` for the Nitro SEO proxies when the server-side backend origin differs from `http://localhost:8000` (Compose uses `http://backend:8000`).

```bash
cd frontend
corepack yarn install     # Yarn 1.22.22 is pinned via packageManager; corepack enables it
corepack yarn dev         # http://localhost:3000
corepack yarn typecheck   # nuxt typecheck (vue-tsc)
corepack yarn lint        # eslint .
corepack yarn format:check  # prettier --check .
corepack yarn test        # vitest run
corepack yarn test:e2e:install  # install Playwright Chromium locally (CI uses --with-deps)
corepack yarn test:e2e    # Playwright smoke tests (needs a reachable stack at E2E_BASE_URL)
corepack yarn build       # production build to .output/
node .output/server/index.mjs   # serve the production build on :3000
```

The Playwright smoke suite lives in `frontend/e2e/` and targets `E2E_BASE_URL` (default `http://localhost:3000`); it exercises registration, publishing an article with TOC anchors, comments, likes, saves, local draft restore, logout confirmation, the writers directory, and the frontend `/robots.txt`/`/sitemap.xml` proxies (including `/sitemap/1.xml` and a `404` for invalid chunk ids). CI runs it against the full Compose stack.

In Docker Compose the `frontend` service builds `frontend/Dockerfile` (multi-stage with a digest-pinned `node:22-alpine`: build then `node .output/server/index.mjs` on port `3000` as non-root `node`), publishes `127.0.0.1:3000`, sets `NUXT_PUBLIC_API_BASE` to `http://localhost:${BACKEND_PORT:-8000}` by default so the browser calls the published backend host port (for example `http://localhost:9000` with `BACKEND_PORT=9000`), and sets `NUXT_API_INTERNAL_BASE=http://backend:8000` for the server-side SEO proxies. It waits for `backend` to be healthy and exposes a Node-based HTTP healthcheck against `http://127.0.0.1:3000/`. Override `NUXT_PUBLIC_API_BASE` (shell env or Compose override) when the browser reaches the backend at a different address, e.g. from another host; the backend port still has to be reachable from the browser.

## CI

GitHub Actions workflow `.github/workflows/ci.yml` runs four jobs on pushes to `main`, pull requests, and manual dispatch. The workflow is read-only (`permissions: contents: read`); third-party actions (`actions/checkout@v4`, `actions/setup-python@v5`, `actions/setup-node@v4`) are pinned to commit SHAs, dependency caches use `frontend/yarn.lock`/`backend/requirements*.txt`, and the PostgreSQL image and Dockerfile base images are digest-pinned:

- **quality** — installs dependencies, runs `ruff format --check .`, `ruff check .`, and `pyright` in `backend/content-hub`, and runs the blocking `pip-audit -r requirements.txt --ignore-vuln CVE-2026-137940` step.
- **tests** — starts a digest-pinned PostgreSQL 17 service, creates `backend/.env` with distinct `POSTGRES_DB=content-hub` and `TEST_POSTGRES_DB=content-hub-test`, generates JWT keys, and runs `pytest -q` (including migration tests).
- **frontend** — enables Corepack, installs with `yarn install --frozen-lockfile`, runs a blocking `yarn audit` gate that fails on any reported advisory, then runs `yarn format:check`, `yarn lint`, `yarn typecheck`, `yarn test`, and `yarn build` in `frontend/`.
- **docker** — builds and starts the full Compose stack (backend, PostgreSQL, frontend) with `--env-file ./backend/.env` (`SITE_URL=http://localhost:3000`), verifies Compose fails fast without it, waits for backend `/health`, confirms Alembic is at head, checks `/feed.xml` (`<rss`), `/sitemap.xml` (`<urlset`) and `/robots.txt` (`Sitemap:` line), waits for the frontend to return HTTP 200 on `http://127.0.0.1:3000/`, checks the frontend container's `NUXT_PUBLIC_API_BASE` is `http://localhost:8000`, verifies the frontend `/robots.txt` (`text/plain`), `/sitemap.xml` (`application/xml`), and `/sitemap/1.xml` chunk proxies, then installs Chromium and runs the Playwright smoke suite (`yarn test:e2e`). The stack is always torn down with `docker compose ... down -v` (`if: always()`).
