# Content Hub

**A full-stack publishing platform for long-form software writing.** Content Hub pairs a FastAPI + PostgreSQL backend — users, articles with tags, comments, likes (on articles and comments), bookmarks, RSS/sitemap/robots, and RS256 JWT authentication — with a Nuxt 4 + PrimeVue 4 single-page frontend styled as an editorial print journal ("Grid & Ink") covering auth, discovery, articles, comments, likes, saves and profiles.

![Content Hub home feed with the featured story](docs/screenshots/home.png)

## Contents

- [Screenshots](#screenshots)
- [Features](#features)
- [Tech stack](#tech-stack)
- [Project structure](#project-structure)
- [Quick start (Docker)](#quick-start-docker)
- [Documentation](#documentation)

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

- **Users & auth** — registration/login with validation, public profiles and writers directory, owner-only updates (hardened avatar uploads, `current_password` for email/password changes), soft deletion, and admin ban/unban; RS256 JWT access/refresh tokens with `token_version` revocation, configurable key paths, and a fail-closed `DISABLE_AUTH` guard.
- **Articles & discovery** — CRUD, drafts, normalized tags with a public tag directory, pagination and sorting, search/date/user/tag filters, suggested and related stories, and `author`/`like_count`/`comment_count`/`is_liked`/`is_saved` on responses.
- **Comments, likes & bookmarks** — comment CRUD with ownership checks and pagination, likes on articles and comments, and saved stories with idempotent-safe semantics and paginated lists.
- **Feeds & SEO** — public RSS 2.0 `/feed.xml` (`limit`, `tag`, `user_id` filters, caching), `/sitemap.xml` (chunked `<sitemapindex>` past the protocol limit), and `/robots.txt` built from `SITE_URL`, with content from banned/deleted authors hidden everywhere.
- **Operations & security** — `GET /health`, advisory-lock migrations, request-body and avatar limits, structured logging with `X-Request-ID`, hidden SQL bind parameters, hardened error responses, and configurable CORS origins (wildcard rejected).
- **Tests & quality gates** — pytest + httpx against real PostgreSQL (including migrations and docs/env drift checks), Vitest and Playwright for the SPA, Ruff/Pyright/ESLint/Prettier, blocking dependency audits, and weekly Dependabot updates.

Full feature details: [docs/features.md](docs/features.md). API reference: [backend/docs/api-endpoints.md](backend/docs/api-endpoints.md).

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
docs/                             # detailed guides (features, configuration, docker, development, frontend, ci) + screenshots/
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

Backend is available at `http://localhost:${BACKEND_PORT:-8000}` and the frontend at `http://localhost:3000`. Compose overrides `POSTGRES_HOST=postgres_db` and `POSTGRES_PORT=5432` inside the backend container; the PostgreSQL, backend and frontend ports are published on loopback only (`127.0.0.1:${POSTGRES_PORT:-5432}`, `127.0.0.1:${BACKEND_PORT:-8000}`, `127.0.0.1:3000`), so they are not exposed on other network interfaces. The backend container always listens on port `8000`; `BACKEND_PORT` only changes the published host port and passes `NUXT_PUBLIC_API_BASE=http://localhost:${BACKEND_PORT:-8000}` to the frontend container (for example `BACKEND_PORT=9000 docker compose --env-file ./backend/.env up --build` publishes `127.0.0.1:9000:8000` and the browser calls `http://localhost:9000`). Keep `SITE_URL` in `backend/.env` (default `http://localhost:3000`) aligned with the public frontend origin, since the RSS feed, sitemap and robots file embed it.

Docker image, Compose service, entrypoint, healthcheck, and frontend container details: [docs/docker.md](docs/docker.md).

## Documentation

| Guide | Description |
|-------|-------------|
| [Backend API reference](backend/docs/api-endpoints.md) | Full endpoint reference (includes `/health`, admin status management, registration validation/`409`, logging/error behavior, and environment variables). |
| [Feature details](docs/features.md) | Full backend, frontend, operations, and quality capabilities. |
| [Configuration](docs/configuration.md) | Backend and frontend environment variables, defaults, validation rules, and security notes. |
| [Docker & operations](docs/docker.md) | Images, Compose services, migrations, healthchecks, port/URL wiring, and the frontend container. |
| [Local development](docs/development.md) | Local setup, Admin CLI, quality checks, and the test suite. |
| [Frontend](docs/frontend.md) | Nuxt 4 SPA features, routes, commands, and Playwright smoke suite. |
| [CI](docs/ci.md) | GitHub Actions jobs, quality gates, and integration checks. |

## License

Released under the [MIT License](LICENSE).
