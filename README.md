# Content Hub

Backend for a blog / article platform: users, articles with tags, comments, likes (for articles and comments), and JWT authentication. The Nuxt 3 frontend is an early scaffold.

## Features

- **Users** — profile creation with optional avatar, public profile lookup (no email), owner-only profile update, soft delete.
- **Auth** — JWT (RS256) login and registration returning an `access_token` + `refresh_token` pair (`token_type`, `expires_in`), stateless `POST /jwt/refresh/`, current-user lookup via `GET /jwt/users/me/` (includes `id` and `email`), inactive-account rejection, and ownership checks on private endpoints.
- **Articles** — CRUD, tags, paginated lists (`limit`/`offset` with `total`) and sorting (`created_at`, `updated_at`, `rating`; `asc`/`desc`), published/draft visibility (drafts are 404 to non-owners; owners can filter their user list by `published`), and `GET /api/v1/articles/suggested/` with `tags`, `start_date`, `end_date`, `user_id`, and `include_content` filters. Article responses include `author {id, username}`, `like_count`, and `is_liked`; `rating` remains a separate field.
- **Comments** — CRUD with ownership checks, paginated and sortable lists by article and by user, plus `author` and like aggregates (`like_count`, `is_liked`) on every comment response.
- **Likes** — likes for articles and for comments, with paginated/sortable lists by target and by user.
- **CORS** — allowed origins configured from the `CORS_ORIGINS` environment variable.
- **Test suite** — pytest + httpx against a real PostgreSQL database.
- **CI** — GitHub Actions runs the test suite on pushes to `main` and on pull requests.

## Tech stack

Python 3.12, FastAPI, SQLAlchemy 2 (async) + asyncpg, Alembic, Pydantic v2, PyJWT (RS256), bcrypt, Pillow, PostgreSQL, Docker Compose.
Frontend scaffold: Nuxt 3, Vue 3, PrimeVue.

## Project structure

```
backend/
  Dockerfile
  requirements.txt, requirements-dev.txt
  .env.example
  docs/api-endpoints.md          # full API reference
  content-hub/
    main.py                      # FastAPI app entry point
    alembic.ini, alembic/        # database migrations
    api/                         # auth + v1 routers (users, articles, comments, likes)
    core/                        # config, models, schemas
    crud/                        # database access layer
    utils/
    keys/                        # JWT keys (gitignored, generate locally)
    tests/
    fake_data.py                 # Faker-based data generator
frontend/                        # Nuxt 3 scaffold (no pages/components yet)
docker-compose.yml
```

## Quick start (Docker)

1. Copy the env template and fill it in:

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
   docker compose --env-file ./backend/.env up
   ```

   Backend is available at `http://localhost:${BACKEND_PORT}` (default `8000`).

## Local development

```bash
python3.12 -m venv backend/content-hub/.venv
source backend/content-hub/.venv/bin/activate
pip install -r backend/requirements.txt -r backend/requirements-dev.txt
```

Create `backend/.env` (see `backend/.env.example`), generate the JWT keys as shown above, then apply migrations:

```bash
cd backend/content-hub
alembic upgrade head
```

Run the app:

```bash
python main.py
```

Or with uvicorn: `uvicorn main:app --reload`.

## Environment variables

All backend settings live in `backend/.env` (copy `backend/.env.example`). In addition to the PostgreSQL and test-database variables, the key application settings are:

| Variable | Default | Description |
|----------|---------|-------------|
| `CORS_ORIGINS` | `http://localhost:3000,http://127.0.0.1:3000` | Comma-separated allowed CORS origins; whitespace/empty entries are ignored, and an empty value disables cross-origin access |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `10` | Access-token lifetime in minutes (`expires_in` in token responses is this value in seconds) |
| `REFRESH_TOKEN_EXPIRE_DAYS` | `7` | Refresh-token lifetime in days |

The template also contains `BACKEND_PORT`, `DISABLE_AUTH`, and the database variables. Refresh tokens are stateless (no logout/revocation); see the API reference for details.

## Tests

Tests require a running PostgreSQL database configured via the `TEST_POSTGRES_*` variables in `backend/.env`.

```bash
cd backend/content-hub
pytest -q
```

The test suite creates and drops its tables itself (`tests/conftest.py`).

## API documentation

Full endpoint reference: [`backend/docs/api-endpoints.md`](backend/docs/api-endpoints.md).

## Frontend

The frontend in `frontend/` is a Nuxt 3 scaffold (no `pages/` or `components/` yet). To run it:

```bash
cd frontend
yarn install
yarn dev
```

## CI

GitHub Actions workflow `.github/workflows/ci.yml` starts a PostgreSQL service, generates JWT keys, and runs `pytest` for the backend.
