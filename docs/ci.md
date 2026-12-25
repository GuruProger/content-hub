# CI

[← Back to README](../README.md)

GitHub Actions workflow `.github/workflows/ci.yml` runs four jobs on pushes to `main`, pull requests, and manual dispatch. The workflow is read-only (`permissions: contents: read`); third-party actions (`actions/checkout@v4`, `actions/setup-python@v5`, `actions/setup-node@v4`) are pinned to commit SHAs, dependency caches use `frontend/yarn.lock`/`backend/requirements*.txt`, and the PostgreSQL image and Dockerfile base images are digest-pinned:

- **quality** — installs dependencies, runs `ruff format --check .`, `ruff check .`, and `pyright` in `backend/content-hub`, and runs the blocking `pip-audit -r requirements.txt --ignore-vuln CVE-2026-137940` step.
- **tests** — starts a digest-pinned PostgreSQL 17 service, creates `backend/.env` with distinct `POSTGRES_DB=content-hub` and `TEST_POSTGRES_DB=content-hub-test`, generates JWT keys, and runs `pytest -q` (including migration tests).
- **frontend** — enables Corepack, installs with `yarn install --frozen-lockfile`, runs a blocking `yarn audit` gate that fails on any reported advisory, then runs `yarn format:check`, `yarn lint`, `yarn typecheck`, `yarn test`, and `yarn build` in `frontend/`.
- **docker** — builds and starts the full Compose stack (backend, PostgreSQL, frontend) with `--env-file ./backend/.env` (`SITE_URL=http://localhost:3000`), verifies Compose fails fast without it, waits for backend `/health`, confirms Alembic is at head, checks `/feed.xml` (`<rss`), `/sitemap.xml` (`<urlset`) and `/robots.txt` (`Sitemap:` line), waits for the frontend to return HTTP 200 on `http://127.0.0.1:3000/`, checks the frontend container's `NUXT_PUBLIC_API_BASE` is `http://localhost:8000`, verifies the frontend `/robots.txt` (`text/plain`), `/sitemap.xml` (`application/xml`), and `/sitemap/1.xml` chunk proxies, then installs Chromium and runs the Playwright smoke suite (`yarn test:e2e`). The stack is always torn down with `docker compose ... down -v` (`if: always()`).
