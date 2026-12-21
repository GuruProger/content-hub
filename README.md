# Content Hub

Backend for a blog / article platform: users, articles with tags, comments, likes (for articles and comments), and JWT authentication. The Nuxt 3 frontend is an early scaffold.

## Features

- **Users** — registration, login, profile update (text fields and avatar), deletion, private endpoints.
- **Auth** — JWT (RS256) login, registration, "who am I" check; ownership checks on private endpoints.
- **Articles** — CRUD, tags, listing by user, `GET /articles/suggested/` with filters:
  `count`, `tags`, `start_date`, `end_date`, `user_id`, `include_content`.
- **Comments** — CRUD with ownership checks, listing by article and by user.
- **Likes** — likes for articles and for comments, listing by user.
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
