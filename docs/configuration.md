# Configuration

[← Back to README](../README.md)

All backend settings come from environment variables, optionally loaded from `backend/.env` (copy `backend/.env.example`). Environment variables take precedence over the file. Key application settings:

| Variable | Default | Description |
|----------|---------|-------------|
| `APP_ENV` | `production` | `development`, `test`, or `production`; required guard for `DISABLE_AUTH` and enables `python main.py` reload only in `development` |
| `BACKEND_PORT` | `8000` | HTTP port for local/Docker runs (Compose publishes `127.0.0.1:${BACKEND_PORT:-8000}:8000`); valid range `1`–`65535` |
| `LOG_LEVEL` | `INFO` | Logging level; case-insensitive, restricted to `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` |
| `LOG_FORMAT` | `text` | Log output format: `text` (default) or `json` (single-line JSON records with `request_id` plus request method/path/status/duration_ms and exception fields when present); case-insensitive, other values fail startup |
| `DISABLE_AUTH` | `false` | Development/test auth bypass; requests run as the persisted `dev` user. If that user exists but is not `active`, requests return `403 Disabled-auth dev user is not active` (no auto-reactivation). |
| `CORS_ORIGINS` | `http://localhost:3000,http://127.0.0.1:3000` | Comma-separated allowed CORS origins; whitespace/empty entries are ignored, an empty value disables cross-origin access, and a `*` entry is rejected at configuration load |
| `SITE_URL` | `http://localhost:3000` | Public frontend bare origin (`scheme://host[:port]`) embedded in `/feed.xml`, `/sitemap.xml` and `/robots.txt` links; validated at load (http/https, no credentials/path/query/fragment/whitespace) and normalized without a trailing slash |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `10` | Access-token lifetime in minutes (`expires_in` in token responses is this value in seconds); `> 0` and `<= 43200` (30 days) |
| `REFRESH_TOKEN_EXPIRE_DAYS` | `7` | Refresh-token lifetime in days; `> 0` and `<= 3650` (10 years) |
| `RATE_LIMIT_ENABLED` | `true` | Toggle per-minute rate limiting on login/register (per client IP) and comment creation (per user); set `false` to disable |
| `RATE_LIMIT_LOGIN_PER_MINUTE` | `10` | `POST /jwt/login/` attempts per client IP per 60-second sliding window; `> 0` and `<= 10000` |
| `RATE_LIMIT_REGISTER_PER_MINUTE` | `5` | `POST /jwt/register/` attempts per client IP per 60-second sliding window; `> 0` and `<= 10000` |
| `RATE_LIMIT_COMMENT_PER_MINUTE` | `20` | `POST /api/v1/comments/` requests per authenticated user per 60-second sliding window; `> 0` and `<= 10000` |
| `POOL_SIZE` | `10` | SQLAlchemy connection pool size; must be `> 0` |
| `MAX_OVERFLOW` | `20` | Maximum overflow connections above `POOL_SIZE`; must be `> 0` |
| `MIGRATE_TIMEOUT_SECONDS` | `60` | Deadline in seconds for `scripts/migrate.py`/the container entrypoint while waiting for PostgreSQL, taking the advisory lock and running migrations; finite and `> 0`, read through `Settings` (process environment overrides `backend/.env`); invalid values exit with code `2` |
| `JWT_PRIVATE_KEY_PATH` | `keys/jwt-private.pem` under `backend/content-hub` | RS256 private key path; relative paths resolve against `backend/content-hub`, `~` is expanded; missing/unreadable fails startup |
| `JWT_PUBLIC_KEY_PATH` | `keys/jwt-public.pem` under `backend/content-hub` | RS256 public key path; same rules as the private key |
| `ADMIN_PASSWORD` | — (unset) | Optional CLI-only password for `scripts/create_admin.py`, read through `Settings` (process environment overrides `backend/.env`); the template ships it commented out, and it is not used by the API |

The template also contains the PostgreSQL and test-database variables (`POSTGRES_*` with placeholder DB/user/password and `TEST_POSTGRES_*`), sets `TEST_POSTGRES_DB=content-hub-test` (distinct from `POSTGRES_DB`), includes `MIGRATE_TIMEOUT_SECONDS=60`, and ships `# ADMIN_PASSWORD=` commented out. Ports must be within `1`–`65535`; pool sizing settings (`POOL_SIZE`/`MAX_OVERFLOW`) must be `> 0`. `ADMIN_PASSWORD` is consumed only by `scripts/create_admin.py` (prefer `--password-stdin` or an interactive prompt outside Docker). Invalid configuration (bad ports, non-positive/over-limit token TTLs, invalid `LOG_LEVEL`/`LOG_FORMAT`, wildcard CORS entry, non-bare-origin `SITE_URL`, non-positive pool sizes, non-positive/non-finite `MIGRATE_TIMEOUT_SECONDS`, invalid key files) fails at startup (migration script failures for invalid timeout exit with code `2`).

Frontend runtime variables (Nuxt only; not read by the backend):

| Variable | Default | Description |
|----------|---------|-------------|
| `NUXT_PUBLIC_API_BASE` | `http://localhost:8000` | Browser-facing API base URL exposed through `runtimeConfig.public.apiBase`; Compose sets it to `http://localhost:${BACKEND_PORT:-8000}` |
| `NUXT_API_INTERNAL_BASE` | `http://localhost:8000` | Server-side (Nitro) upstream origin used by the `/robots.txt`, `/sitemap.xml`, and `/sitemap/{n}.xml` proxy routes; Compose sets it to `http://backend:8000` |

> **Security:** `DISABLE_AUTH=true` is accepted only when `APP_ENV` is `development` or `test`. With any other `APP_ENV` (including the default `production`), `create_app()` raises `RuntimeError` and the app refuses to start. Access and refresh tokens embed the user's `token_version` (`ver`) and, for session-bound tokens, the session ID (`sid`); refresh tokens rotate on every exchange and reusing a rotated token revokes the session. Logout, password changes, status changes, and account deletion revoke all sessions and tokens; tokens are also rejected if `exp`/`iat` are missing or the key files cannot be loaded. Login/register/comment creation are rate limited (`429` + `Retry-After`). See the API reference for details.

Observability: every response carries `X-Request-ID`; set `LOG_FORMAT=json` for structured logs and scrape `GET /metrics` for Prometheus counters/histograms plus database-pool gauges. `/metrics` is public and low-cardinality (matched route templates or `unmatched`). No Sentry/OTel SDK is bundled in this iteration; configure the log/metrics collector to enrich records with `X-Request-ID` and forward exceptions from the JSON logs.

Full endpoint reference and environment rules: [`backend/docs/api-endpoints.md`](../backend/docs/api-endpoints.md).
