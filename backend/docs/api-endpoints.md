# Content Hub API Reference

Base URL for local development: `http://127.0.0.1:8000`

| Area | Prefix |
|------|--------|
| Health | `/health` |
| RSS feed | `/feed.xml` |
| SEO | `/sitemap.xml`, `/sitemap/{n}.xml`, `/robots.txt` |
| JWT authentication | `/jwt` |
| Users | `/api/v1/users` |
| Articles | `/api/v1/articles` |
| Comments | `/api/v1/comments` |
| Article likes | `/api/v1/like_articles` |
| Comment likes | `/api/v1/like_comments` |
| Tags | `/api/v1/tags` |
| Bookmarks | `/api/v1/bookmarks` |

Request/response bodies are JSON unless a section says otherwise. Timestamps are ISO 8601. Path parameters annotated as integers return `422` when they do not parse as integers (for example `/api/v1/users/abc`); routes with an `int` path converter return `404` when a non-numeric segment does not match the route.

Request bodies are limited to 10 MB. Requests declaring a larger `Content-Length`, or streaming/chunked bodies that exceed 10 MB, are rejected with `413 {"detail": "Request body too large"}` before authentication and body parsing. Avatar uploads keep their separate 5 MB limit.

---

## Conventions

### Authentication

Protected endpoints expect an access token:

```http
Authorization: Bearer <access_token>
```

- A missing `Authorization` header, a non-Bearer scheme, or an empty Bearer value on a protected endpoint returns `403 {"detail": "Not authenticated"}`.
- A malformed, invalid, expired, wrong-type, untyped, or claim-incomplete Bearer token returns `401 {"detail": "Invalid token"}`. Decoding requires both `exp` and `iat`; a signed token missing either claim is rejected as invalid.
- Access tokens embed `sub = str(user.id)` and `ver = user.token_version`. A token whose `ver` no longer matches the user returns `401 {"detail": "Invalid token"}`.
- A token for a non-`active` user (`deleted`/`banned`) returns `401 {"detail": "Inactive user"}`.
- A token whose user no longer exists returns `401 {"detail": "Invalid token"}`.
- The admin endpoint `PATCH /api/v1/users/{user_id}/status` uses optional-token parsing followed by an admin check: a missing `Authorization` header returns `401 {"detail": "Not authenticated"}`, a non-Bearer/malformed header or invalid/inactive token returns the `401` errors above, and an active non-admin user receives `403 {"detail": "Admin access required"}`.
- When `DISABLE_AUTH=true` is enabled in `development`/`test`, requests run as the persisted `dev` user (created on first use if missing). If the persisted `dev` user exists but is not `active`, requests fail closed with `403 {"detail": "Disabled-auth dev user is not active"}` and the user is never reactivated automatically. In any other `APP_ENV` the application refuses to start.

### Rate limiting

- `POST /jwt/login/` and `POST /jwt/register/` are limited per direct client IP (60-second sliding window); `POST /api/v1/comments/` is limited per authenticated user after ownership and content validation.
- Exceeding a limit returns `429 {"detail": "Too many requests"}` with `Retry-After: <seconds>`; the limit resets as old attempts slide out of the 60-second window.
- Limits are configured by `RATE_LIMIT_ENABLED`, `RATE_LIMIT_LOGIN_PER_MINUTE`, `RATE_LIMIT_REGISTER_PER_MINUTE`, and `RATE_LIMIT_COMMENT_PER_MINUTE` (see [Environment variables](#environment-variables)).
- The limiter is in-memory (per process); behind a reverse proxy all requests share the proxy's client IP, and limits are independent per replica.

Some read endpoints use **optional authentication**:

- Articles: `GET /api/v1/articles/suggested/`, `GET /api/v1/articles/user/{user_id}`, `GET /api/v1/articles/{article_id}/related`, `GET /api/v1/articles/{article_id}`
- Comments: `GET /api/v1/comments/article/{article_id}`, `GET /api/v1/comments/user/{user_id}`, `GET /api/v1/comments/{comment_id}`
- Article likes: `GET /api/v1/like_articles/{article_id}/{user_id}`, `GET /api/v1/like_articles/article/{article_id}`, `GET /api/v1/like_articles/user/{user_id}`
- Comment likes: `GET /api/v1/like_comments/{comment_id}/{user_id}`, `GET /api/v1/like_comments/comment/{comment_id}`, `GET /api/v1/like_comments/user/{user_id}`

On these endpoints:

| Request | Behavior |
|---------|----------|
| No `Authorization` header | Anonymous request (`is_liked` and `is_saved` are `false`; drafts are hidden) |
| Valid active access token | Request is evaluated as that user (`is_liked`, `is_saved`, own drafts visible) |
| Any other `Authorization` header (invalid/expired/wrong-type/untyped/non-Bearer token, or a malformed/empty Bearer value) | `401 {"detail": "Invalid token"}` |
| Token for inactive user | `401 {"detail": "Inactive user"}` |
| Token for missing user, or mismatched `ver` | `401 {"detail": "Invalid token"}` |

### Visibility

An article is visible when its author account is `active` **and** either it is published **or** the authenticated viewer is its author. A comment is visible when its author account is `active` **and** its article is visible. A like is visible only when its target article or comment is visible. This rule applies to:

- `GET /api/v1/articles/{article_id}`, article previews, `GET /api/v1/articles/user/{user_id}`, `GET /api/v1/articles/{article_id}/related`, `/feed.xml`, `/sitemap.xml`, tags listing/counts, and bookmark/like listings;
- `GET /api/v1/comments/article/{article_id}`, `GET /api/v1/comments/user/{user_id}`, `GET /api/v1/comments/{comment_id}`, and comment mutations (including creating a comment);
- article-like and comment-like reads, lists, creates, and deletes.

Content authored by banned or soft-deleted accounts is hidden from every public surface: articles disappear from suggested/user/related/feed/sitemap/tags/bookmark/like listings and direct reads; comments disappear from comment listings and direct reads; hidden comments are excluded from article `comment_count`. Hidden content returns the endpoint's normal `404` (`Article not found`, `Comment not found`, or `Like not found`) rather than revealing that it exists. The owner can see and act on their own drafts. See each endpoint for details.

### Pagination and sorting

All list endpoints return a page envelope:

```json
{
  "items": [],
  "total": 0,
  "limit": 20,
  "offset": 0
}
```

| Parameter | Type | Default | Rules |
|-----------|------|---------|-------|
| `limit` | integer | `20` | `1`–`100`; values outside the range return `422` |
| `offset` | integer | `0` | `>= 0`; negative values return `422`. Article list endpoints (`/suggested/` and `/user/{user_id}`) also cap `offset` at `1,000,000` (larger values return `422`) |
| `sort_by` | string | endpoint-specific | Invalid values return `422` |
| `order` | string | endpoint-specific | `asc` or `desc`; anything else returns `422` |

- `total` is the number of rows matching the endpoint's filters before `limit`/`offset` are applied.
- An `offset` beyond the last row returns `"items": []` with the correct `total`.
- Ties on the sort column are broken deterministically by primary key in the same direction (article `id`, comment `id`, or the like composite key).

### Timestamps

- All timestamps are stored as naive UTC timestamps and returned as ISO 8601 strings without an offset (for example `2026-01-15T10:30:00.123456`).
- New rows use UTC defaults in both the ORM and database (`timezone('UTC', now())`), so timestamps do not depend on the database server timezone.

### Errors

| Status | Meaning / examples |
|--------|--------------------|
| `400` | Duplicate like (`Like already exists`), self-ban (`Cannot ban yourself`), invalid tags (`Validation error`), invalid avatar content type/dimensions/decompression bomb or oversized re-encoded avatar (`Avatar file is too large`), article DB integrity error (`Database integrity error`), comment/other DB integrity errors (`Database integrity error`) |
| `401` | Bad credentials, `Invalid token` (including tokens missing `exp`/`iat`), `Invalid refresh token`, `Inactive user`, missing token on the admin status endpoint (`Not authenticated`) |
| `403` | Missing/non-Bearer auth on a protected endpoint (`Not authenticated`), ownership failure (`No access.`), wrong/missing current password on credential change (`Invalid current password`), inactive `dev` user under `DISABLE_AUTH` (`Disabled-auth dev user is not active`), non-admin on the admin status endpoint (`Admin access required`) |
| `404` | Missing resource (`User not found`, `Article not found`, `Comment not found`, `Like not found`), soft-deleted user profile (`User not found`), hidden draft or content authored by a banned/soft-deleted account (`Article not found`/`Comment not found`/`Like not found`), missing related object on create (`Related object not found`), unmatched route or non-numeric path segment on an `int`-converter route (`Not Found`) |
| `409` | Duplicate username/email on `POST /jwt/register/` (`Username or email already exists.`) or `PATCH /api/v1/users/{user_id}` (`{"loc": "username" \| "email", "msg": "..."}`); status change for a deleted user (`Cannot change status of deleted user`) |
| `413` | Request body exceeds the 10 MB request size limit (`{"detail": "Request body too large"}`, checked before authentication/body parsing for both `Content-Length` and chunked bodies), or uploaded avatar file exceeds 5 MB before processing |
| `415` | Avatar has an unsupported/corrupt image format or cannot be decoded as an image |
| `422` | Request validation errors (invalid/missing body, query, or path values; strict-type violations; explicit `null` in article `PATCH`; whitespace-only article `title`/`content`; XML-invalid control characters — C0 controls other than tab/newline/carriage return, `U+FFFE`, `U+FFFF`, and surrogates — in article `title`/`content`/tags; NUL bytes in article `title`/`content`/tags, comment `content`, or query filters (`q`, `tag`, `tags`); whitespace-only comment `content`; invalid username characters or reserved username `dev`/`deleted_*`; password over 72 UTF-8 bytes; out-of-range lengths; `offset` above `1,000,000` on article lists; invalid date format) |
| `429` | Rate limit exceeded on `POST /jwt/login/`, `POST /jwt/register/`, or `POST /api/v1/comments/`: `{"detail": "Too many requests"}` with an integer `Retry-After` header (seconds until the sliding window allows another attempt) |
| `500` | Unexpected server/database failures return a generic response such as `{"detail": "Internal server error"}`; article CRUD maps database failures to `{"detail": "Database error"}` and unhandled failures to `{"detail": "Internal server error"}`. Internal exception details are never returned. |

Standard validation errors use FastAPI's `{"detail": [...]}` format, where each entry contains only `loc`, `msg`, and `type`; request input values, URLs, and error contexts are stripped so rejected values (for example passwords) are never echoed back. Some `422` responses, such as invalid `start_date`/`end_date`, use a string `detail`.

### Logging and unhandled errors

- Every HTTP request is logged once with method, path, status, duration, and `request_id=<id>`; authorization headers, tokens, passwords, and request bodies are not logged.
- Every response carries an `X-Request-ID` header. An inbound `X-Request-ID` matching `[A-Za-z0-9._-]{1,64}` is echoed; a missing or invalid value is replaced with a generated id. Request logs and unhandled-error logs include the same `request_id`, and `500` responses also include the header.
- An unhandled exception is logged once with a single traceback for the root cause and returned as `500 {"detail": "Internal server error"}` without exposing internal details.
- SQLAlchemy bound parameters are hidden in engine logs (`hide_parameters=True`); the async engine also enables `pool_pre_ping` and uses a 10-second connection timeout.
- Logging verbosity is controlled by `LOG_LEVEL` (`DEBUG`, `INFO`, `WARNING`, `ERROR`, or `CRITICAL`, case-insensitive) and the output format by `LOG_FORMAT` (`text`, default; or `json`, case-insensitive); configurable via environment variables described in [CORS and Environment Configuration](#cors-and-environment-configuration). JSON mode emits one JSON object per line with `timestamp`, `level`, `logger`, `message`, `request_id`, and request fields (`method`, `path`, `status`, `duration_ms`; `exception` for tracebacks). The text format is unchanged.
- No Sentry/OTel SDK is bundled; integrate via `X-Request-ID`, JSON logs, and `/metrics` from the log/metrics collector.

---

## Health API

### GET `/health`

Public liveness/readiness check. Does not require authentication and does not inspect the `Authorization` header.

**Responses**

| Code | Description |
|------|-------------|
| `200` | `{"status": "ok"}` — database query succeeded |
| `503` | `{"status": "unavailable"}` — database check failed (failure is logged) |

### GET `/metrics`

Public Prometheus scrape endpoint (`Content-Type: text/plain; version=0.0.4; charset=utf-8`). Does not require authentication and is excluded from its own HTTP metrics. Exposes low-cardinality metrics only:

| Metric | Type | Labels | Description |
|---|---|---|---|
| `content_hub_up` | gauge | — | Always `1` while the API process is serving |
| `content_hub_http_requests_total` | counter | `method`, `route`, `status` | HTTP requests handled |
| `content_hub_http_request_duration_seconds` | histogram | `method`, `route` (+ `le` on buckets) | Request duration; buckets `0.005`–`10` seconds plus `+Inf` |
| `content_hub_db_pool_size` | gauge | — | SQLAlchemy pool size |
| `content_hub_db_pool_checked_out` | gauge | — | Connections currently checked out |
| `content_hub_db_pool_checked_in` | gauge | — | Idle connections in the pool |
| `content_hub_db_pool_overflow` | gauge | — | Connections in use above the base pool size |

`route` is the matched route template (for example `/api/v1/articles/{article_id}`) or `unmatched`; raw request paths are never used as labels, so dynamic IDs and unknown URLs do not inflate cardinality. Unhandled exceptions are recorded with `status="500"`. Database pool gauges are best-effort and read at scrape time.

---

## Feed API

### GET `/feed.xml`

Public RSS 2.0 feed of published articles by active authors, newest first by `created_at` then `id` descending. Does not require authentication and never includes drafts or articles whose author is banned/soft-deleted, even when a valid `Authorization` header is sent. Responses carry `Content-Type: application/rss+xml; charset=utf-8` and `Cache-Control: public, max-age=300`. Article text, tag names, and other XML text are sanitized by dropping XML 1.0-invalid characters from legacy rows so the document always stays well-formed.

**Query parameters**

| Parameter | Type | Default | Rules |
|-----------|------|---------|-------|
| `limit` | integer | `20` | `1`–`50`; values outside the range return `422` |
| `tag` | string | — | Optional tag filter, trimmed and lowercased, matching published articles with that exact tag. Maximum 50 characters; longer values return `422`. A blank/whitespace-only value means no tag filter. Values containing a NUL byte (including percent-encoded `%00`) return `422`. |
| `user_id` | integer | — | Optional author filter (`>= 1`); only that author's published articles are included (drafts are never returned). Values below `1` or non-numeric values return `422`. An unknown id returns `200` with no items. Combines with `tag` (both filters must match). |

**Channel fields**

| Element | Description |
|---------|-------------|
| `title` | `Content Hub` |
| `link` | `SITE_URL` (public frontend origin) |
| `description` | Publication tagline |
| `language` | `en` |
| `lastBuildDate` | RFC 822 GMT date of the newest item, or current UTC time when the feed is empty |
| `atom:link` | `rel="self"` pointing at the requested feed URL (including query string) |

**Item fields**

| Element | Description |
|---------|-------------|
| `title` | Article title |
| `link` | `${SITE_URL}/articles/{article_id}` |
| `guid` | Same URL with `isPermaLink="true"` |
| `pubDate` | Article creation time as RFC 822 GMT (`created_at` is naive UTC) |
| `dc:creator` | Author username |
| `category` | One element per article tag (sorted by name) |
| `description` | Plain-text excerpt of the article content: markdown heading/quote markers and code fences removed, whitespace collapsed, truncated to 280 characters with `…` |

XML special characters (`&`, `<`, `>`, quotes) are escaped by the serializer, and characters forbidden by XML 1.0 (C0 controls other than tab/newline/carriage return, `U+FFFE`, `U+FFFF`, surrogates) are dropped from legacy article/tag text before serialization. Invalid query parameters return `422`; other HTTP methods return `405`.

```xml
<?xml version='1.0' encoding='utf-8'?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom" xmlns:dc="http://purl.org/dc/elements/1.1/">
  <channel>
    <title>Content Hub</title>
    <link>http://localhost:3000</link>
    <description>Independent journal of software craft — engineering, design, and the daily practice of shipping work that lasts.</description>
    <language>en</language>
    <lastBuildDate>Wed, 23 Dec 2026 12:00:00 GMT</lastBuildDate>
    <atom:link href="http://127.0.0.1:8000/feed.xml" rel="self" type="application/rss+xml" />
    <item>
      <title>Rust ownership deep dive</title>
      <link>http://localhost:3000/articles/13</link>
      <guid isPermaLink="true">http://localhost:3000/articles/13</guid>
      <pubDate>Wed, 23 Dec 2026 11:30:00 GMT</pubDate>
      <dc:creator>disco.bob</dc:creator>
      <category>rust</category>
      <description>Rust ownership deep dive — plain-text excerpt…</description>
    </item>
  </channel>
</rss>
```

---

## SEO

### GET `/sitemap.xml`

Public XML sitemap (`Content-Type: application/xml; charset=utf-8`, `Cache-Control: public, max-age=300`) listing indexable frontend URLs built from `SITE_URL`:

- Static pages: `${SITE_URL}/`, `${SITE_URL}/writers`, `${SITE_URL}/about`.
- Published articles by active authors: `${SITE_URL}/articles/{article_id}` with `<lastmod>` set to `updated_at` in W3C datetime format (`YYYY-MM-DDTHH:MM:SSZ`, naive UTC treated as UTC). Drafts and articles by banned/soft-deleted authors are never included.
- Active writer profiles: `${SITE_URL}/users/{user_id}` for users whose status is `active` (soft-deleted and banned accounts are excluded).

URLs are unique and deterministic: static pages in the order `/`, `/writers`, `/about`, then published articles newest-first (`created_at` descending, `id` descending), then active writers ordered by `user_id` ascending. `lastmod` is only emitted for articles. Non-GET methods return `405`.

When the total number of URLs is `<= 50,000` (the sitemap protocol limit per file), `GET /sitemap.xml` returns the single `<urlset>` document (backward-compatible default):

```xml
<?xml version='1.0' encoding='utf-8'?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>http://localhost:3000/</loc></url>
  <url><loc>http://localhost:3000/writers</loc></url>
  <url><loc>http://localhost:3000/about</loc></url>
  <url>
    <loc>http://localhost:3000/articles/13</loc>
    <lastmod>2026-12-23T11:30:00Z</lastmod>
  </url>
  <url><loc>http://localhost:3000/users/1</loc></url>
</urlset>
```

When the total exceeds `50,000`, `GET /sitemap.xml` returns a `<sitemapindex>` listing `ceil(total / 50,000)` chunk sitemaps at `${SITE_URL}/sitemap/{n}.xml` for `n = 1..ceil(total / 50,000)`:

```xml
<?xml version='1.0' encoding='utf-8'?>
<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <sitemap><loc>http://localhost:3000/sitemap/1.xml</loc></sitemap>
  <sitemap><loc>http://localhost:3000/sitemap/2.xml</loc></sitemap>
</sitemapindex>
```

### GET `/sitemap/{n}.xml`

Returns one `<urlset>` chunk of the sitemap in the same deterministic order as above, containing at most `50,000` URLs (`Content-Type: application/xml; charset=utf-8`, `Cache-Control: public, max-age=300`). Chunks partition the ordered URL list without overlap; the union of chunks `1..ceil(total / 50,000)` equals the single-sitemap URL list.

- In single-sitemap mode (`total <= 50,000`), `/sitemap/1.xml` returns the same `<urlset>` document as `/sitemap.xml`; `/sitemap/2.xml` and higher return `404`.
- Invalid chunk identifiers (non-numeric, non-positive, non-canonical such as `01`, or greater than the chunk count) return `404 {"detail": "Sitemap not found"}` rather than `422` or `500`.
- Non-GET methods return `405`.

### GET `/robots.txt`

Public crawler rules (`Content-Type: text/plain; charset=utf-8`, `Cache-Control: public, max-age=300`). Allows public pages, blocks private/authenticated routes and the API, and points at the sitemap on `SITE_URL`:

```text
User-agent: *
Allow: /
Disallow: /login
Disallow: /register
Disallow: /saved
Disallow: /articles/new
Disallow: /api/

Sitemap: http://localhost:3000/sitemap.xml
```

---

## JWT Authentication API

Prefix: `/jwt`

### Token response

`POST /jwt/login/`, `POST /jwt/register/`, and `POST /jwt/refresh/` return the same `Token` schema:

| Field | Type | Description |
|-------|------|-------------|
| `access_token` | string | Signed RS256 access JWT |
| `refresh_token` | string | Signed RS256 refresh JWT |
| `token_type` | string | Always `"Bearer"` |
| `expires_in` | integer | Access-token lifetime in seconds (`ACCESS_TOKEN_EXPIRE_MINUTES * 60`) |

```json
{
  "access_token": "eyJhbGciOiJSUzI1NiIsInR5cCI6IkpXVCJ9...",
  "refresh_token": "eyJhbGciOiJSUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "Bearer",
  "expires_in": 600
}
```

### Token claims and lifetimes

| Token | Claims | Default lifetime |
|-------|--------|------------------|
| Access | `sub` (`str(user.id)`), `ver` (`user.token_version`), `sid` (session ID), `username`, `email`, `type: "access"`, `iat`, `exp` | `ACCESS_TOKEN_EXPIRE_MINUTES=10` |
| Refresh | `sub` (`str(user.id)`), `ver` (`user.token_version`), `sid` (session ID), `jti` (random token ID), `type: "refresh"`, `iat`, `exp` | `REFRESH_TOKEN_EXPIRE_DAYS=7` |

- Tokens without a `type` claim are rejected.
- Access tokens must have `type: "access"`; refresh tokens must have `type: "refresh"`.
- Access and refresh token decoding requires both `exp` and `iat`; a signed token missing either claim is rejected (`401 Invalid token` on protected endpoints, `401 Invalid refresh token` on `/jwt/refresh/`).
- A refresh token cannot be used on protected endpoints, and an access token cannot be used on `/jwt/refresh/`.
- Tokens are bound to the immutable internal user ID in `sub` (not the username), so renaming a user does not invalidate or redirect tokens. Tokens issued before this change with a username in `sub` are rejected (`401 Invalid token`).
- Access and refresh tokens carry `ver = user.token_version`; every authenticated check requires `ver` to equal the current `user.token_version`.
- Login, registration, and refresh issue tokens bound to a per-device `auth_session` row via `sid`. Access tokens are rejected as `401 Invalid token` once their session is revoked (`DELETE /jwt/sessions/{session_id}` or logout); tokens without a `sid` claim are validated by `ver` only.
- `POST /jwt/refresh/` rotates the session's refresh token: the old refresh token becomes invalid immediately and a new access/refresh pair is issued for the same session. Presenting an already-rotated refresh token is treated as reuse: the session is revoked (all tokens for that session stop working) and the request returns `401 Invalid refresh token`.
- `POST /jwt/logout/`, password changes via `PATCH /api/v1/users/{user_id}`, admin status changes, and soft deletion increment `token_version` atomically and revoke all sessions (`revoked_at`), invalidating **all** existing access and refresh tokens for that user.
- Tokens are signed with RS256. The key files default to `keys/jwt-private.pem` and `keys/jwt-public.pem` under `backend/content-hub` and can be overridden with `JWT_PRIVATE_KEY_PATH` / `JWT_PUBLIC_KEY_PATH`; both files are validated at startup and a missing/unreadable key fails startup.
- Non-`active` users (`deleted`, `banned`) cannot log in, refresh, or use existing access tokens.

### POST `/jwt/login/`

Authenticates a user, creates a new per-device session (recording the `User-Agent` header, truncated to 255 characters), and issues a token pair bound to that session.

**Content-Type:** `application/x-www-form-urlencoded`

| Form field | Type | Required | Description |
|------------|------|----------|-------------|
| `username` | string | yes | 2–50 characters; normalized to lowercase for lookup |
| `password` | string | yes | 8–30 characters and at most 72 UTF-8 bytes |

**Responses**

| Code | Description |
|------|-------------|
| `200` | Token pair (`Token`) |
| `401` | `Incorrect username or password` — wrong credentials, unknown username, or credentials failing username/password length or format validation (including >72 UTF-8 bytes) |
| `401` | `Inactive user` — account status is `deleted` or `banned` (checked after password verification) |
| `422` | Missing required form fields |
| `429` | `Too many requests` with `Retry-After` — more than `RATE_LIMIT_LOGIN_PER_MINUTE` attempts from this client IP in the sliding 60-second window |

Unknown usernames still run a bcrypt verification against a dummy hash so response timing does not reveal whether the account exists. Login normalizes `username` to lowercase; usernames are stored lowercase.

```bash
curl -X POST http://127.0.0.1:8000/jwt/login/ \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "username=johndoe&password=securepassword123"
```

### POST `/jwt/register/`

Registers a new active user, creates a per-device session (recording the `User-Agent` header, truncated to 255 characters), and returns a token pair. This is the only public user-creation endpoint; `POST /api/v1/users/` was removed.

**Request body (`application/json`, strict types):**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `username` | string | yes | 2–50 characters; only `[A-Za-z0-9_.-]`; stored lowercase; exact `dev` (case-insensitive) and the `deleted_` prefix are reserved (`422`) |
| `email` | string | yes | Valid email address, max 50 characters; stored lowercase |
| `password` | string | yes | 8–30 characters and at most 72 UTF-8 bytes (multibyte characters count by byte length; over 72 bytes returns `422`) |

**Responses**

| Code | Description |
|------|-------------|
| `201` | User created; returns `Token` |
| `409` | `Username or email already exists.` |
| `422` | Validation error, including username charset/reserved names, email/password length bounds, and password UTF-8 byte limit |
| `429` | `Too many requests` with `Retry-After` — more than `RATE_LIMIT_REGISTER_PER_MINUTE` attempts from this client IP in the sliding 60-second window |

### POST `/jwt/refresh/`

Rotates the refresh token of a per-device session and returns a new access/refresh pair. The presented refresh token is invalidated on success.

**Request body (`application/json`):**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `refresh_token` | string | yes | A refresh JWT issued by login/register/previous refresh |

**Responses**

| Code | Description |
|------|-------------|
| `200` | New token pair (`Token`) bound to the user's current `token_version` and the same session (`sid`); the old refresh token can no longer be used |
| `401` | `Invalid refresh token` — returned for malformed/expired/wrong-type/untyped tokens, tokens missing `exp` or `iat`, tokens without a usable `sub`, missing/invalid/foreign `sid`, missing users, deleted/banned users, a stale `ver` (revoked by logout, password/status change, or deletion), a revoked or expired session, or reuse of an already-rotated refresh token (reuse revokes the session) |
| `422` | Missing or invalid request body |

### POST `/jwt/logout/`

Revokes all access and refresh tokens for the authenticated user by incrementing `token_version` and marking every active session (`auth_session`) of the user as revoked. This is a logout-all-devices operation.

**Authentication:** required (`access_token`).

**Request body:** none — the endpoint takes no body, query, or path parameters.

**Responses**

| Code | Description |
|------|-------------|
| `204` | `user.token_version` incremented and all user sessions revoked atomically; no body. All previously issued access/refresh tokens for this user now fail with `401 Invalid token` / `401 Invalid refresh token`, including the token used for this request. |
| `401` | `Invalid token` / `Inactive user` for an invalid/inactive token |
| `403` | `Not authenticated` for a missing or non-Bearer `Authorization` header |

### GET `/jwt/sessions/`

Lists the authenticated user's active per-device sessions (not revoked and not expired), newest first (`created_at DESC, id DESC`).

**Authentication:** required (`access_token`).

**Query parameters:** standard pagination (`limit` 1–100, default 20; `offset` >= 0, default 0); invalid values return `422`.

**Response `200`:** page envelope (`items`, `total`, `limit`, `offset`) with `AuthSessionOut` items:

| Field | Type | Description |
|-------|------|-------------|
| `id` | integer | Session ID (matches the token's `sid`) |
| `user_agent` | string \| null | `User-Agent` captured at login/register (truncated to 255 chars) |
| `created_at` | string | Session creation timestamp (naive UTC ISO 8601) |
| `last_used_at` | string | Last refresh timestamp (naive UTC ISO 8601) |
| `expires_at` | string | Current refresh expiry (naive UTC ISO 8601) |
| `is_current` | boolean | `true` when the session matches the access token's `sid` |

**Errors:** `401 Invalid token` (including revoked/inactive session), `401 Inactive user`, `403 Not authenticated`, `422` for invalid pagination.

### DELETE `/jwt/sessions/{session_id}`

Revokes a single session owned by the authenticated user. Access and refresh tokens bound to that session (`sid`) stop working immediately.

**Authentication:** required (`access_token`).

**Responses**

| Code | Description |
|------|-------------|
| `204` | Session marked revoked (`revoked_at`); no body |
| `401` | `Invalid token` / `Inactive user` |
| `403` | `Not authenticated` |
| `404` | `Session not found` — session does not exist, belongs to another user, is already revoked or expired, or the path segment is not numeric |

### GET `/jwt/users/me/`

Returns the authenticated user's account information.

**Authentication:** required (`access_token`).

**Response `200`:**

| Field | Type | Description |
|-------|------|-------------|
| `id` | integer | User ID |
| `username` | string | Username |
| `email` | string | Account email |
| `is_admin` | boolean | Whether the user is an administrator (owner-only field; never present in public profiles) |
| `logged_in_at` | integer | Token `iat` value (UNIX timestamp in seconds) |

```json
{
  "id": 1,
  "username": "johndoe",
  "email": "john@example.com",
  "is_admin": false,
  "logged_in_at": 1766395800
}
```

**Errors:** `401 Invalid token` (including signed tokens missing `exp` or `iat`), `401 Inactive user`, `403 Not authenticated` for a missing or non-Bearer `Authorization` header.

---

## Admin API

Prefix: `/api/v1/admin`

All endpoints require an active administrator (`GET /jwt/users/me/` shows `is_admin: true`). Anonymous requests get `401 Not authenticated`; non-admin users get `403 Admin access required`.

### GET `/api/v1/admin/users/`

Returns a page of accounts for moderation, including admins, banned and soft-deleted users.

| Query | Type | Default | Description |
|-------|------|---------|-------------|
| `limit` | integer | `20` | Page size, `1..100` |
| `offset` | integer | `0` | Offset, `0..1000000` |
| `q` | string | — | Case-insensitive substring search in `username` or `email` (max 200 chars; NUL byte returns `422`) |
| `status` | string | — | Optional filter: `active`, `banned`, or `deleted` (other values return `422`) |

Ordering: `created_at` descending, then `id` descending.

Response: `Page[AdminUserSchema]` with `id`, `username`, `email`, `is_admin`, `status` (`active`/`banned`/`deleted`), `bio`, `created_at`, `rating`. Passwords and avatars are never returned. Status changes use `PATCH /api/v1/users/{user_id}/status`.

---

## Users API

Prefix: `/api/v1/users`

The available endpoints are the public writer directory (`GET /`), profile get, update, delete, and admin status management. There is no unauthenticated user-creation endpoint (`POST /api/v1/users/` was removed; register via `POST /jwt/register/`).

### GET `/api/v1/users/`

Anonymous. Returns a page of active writers with their published story counts. Soft-deleted accounts and banned users are omitted.

| Query | Type | Default | Description |
|-------|------|---------|-------------|
| `limit` | integer | `20` | Page size, `1..100` (outside returns `422`) |
| `offset` | integer | `0` | Offset, `>= 0` (`0..1000000`, outside returns `422`) |
| `q` | string | — | Optional case-insensitive substring search in `username` or `bio`; trimmed, blank ignored, max 200 characters (`422` if longer); `%`, `_`, and `\` are matched literally; a NUL byte (including `%00`) returns `422` |

Ordering is `published_article_count` descending, then `username` ascending in deterministic C/byte order, then `id` ascending. `published_article_count` counts only published articles (drafts are excluded).

Response: `Page[WriterSummarySchema]` — `items`, `total`, `limit`, `offset`. Avatars are intentionally omitted from the public writers directory; they are only returned by the profile endpoints (`GET`/`PATCH /api/v1/users/{user_id}`).

| Field | Type | Description |
|-------|------|-------------|
| `id` | integer | User ID |
| `username` | string | Username |
| `bio` | string \| null | Biography |
| `created_at` | string | ISO 8601 UTC timestamp |
| `published_article_count` | integer | Number of published articles by this writer |

```json
{
  "items": [
    {
      "id": 2,
      "username": "disco.bob",
      "bio": "Systems writer",
      "created_at": "2026-12-23T10:15:30.123456",
      "published_article_count": 3
    }
  ],
  "total": 1,
  "limit": 20,
  "offset": 0
}
```

Responses: `200`; `422` for invalid pagination or `q` length. `POST /api/v1/users/` is not supported (`405`).

### User response (`UserPublicSchema`)

All user profile endpoints return the public schema. It never includes `email`, `password`, `is_admin`, or `status`.

| Field | Type | Description |
|-------|------|-------------|
| `id` | integer | User ID |
| `username` | string | Username |
| `bio` | string \| null | Biography |
| `created_at` | string | ISO 8601 UTC timestamp |
| `rating` | integer | User rating (starts at `0`) |
| `avatar` | string \| boolean \| null | See avatar behavior below |

`is_admin` is returned only to the authenticated owner in `GET /jwt/users/me/`. Account `status` is exposed only to admins in the status-change response.

**Avatar behavior:**

- `GET /api/v1/users/{user_id}` returns the avatar as a base64 string, or `null` if none.
- `PATCH /api/v1/users/{user_id}` returns a boolean (`true` when an avatar is stored) or `null` when there is no avatar. A text-only `PATCH` preserves the stored avatar.
- Supported avatar uploads: content types `image/jpeg`, `image/jpg`, `image/png`, `image/webp`, or `image/gif`, at most 5 MB, decoded dimensions at most 2000×2000.
- Processing runs in a threadpool and closes the upload file. Uploaded bytes must decode with Pillow to JPEG, PNG, WEBP, or GIF; EXIF orientation is applied (`ImageOps.exif_transpose`) before re-encoding: images with alpha become PNG, opaque JPEG stays JPEG, and other opaque images become PNG. The re-encoded result must fit within the 5 MB limit; if it does not, opaque images fall back to JPEG, while alpha images (or an opaque fallback that is still too large) return `400 {"detail": "Avatar file is too large"}`. The stored avatar is always one of those safe re-encodings.
- Avatar validation errors return a `detail` object `{"loc": "avatar", "msg": "..."}`:
  - `400` — non-image content type (for example `text/plain`), dimensions above 2000×2000, decompression-bomb protection, or re-encoded avatar exceeds 5 MB (`{"detail": "Avatar file is too large"}`, string detail);
  - `413` — uploaded file larger than 5 MB;
  - `415` — unsupported image content type/format (for example BMP) or bytes that are not a valid image;
  - `422` — other validation errors.

### GET `/api/v1/users/{user_id}`

Returns a public user profile. No authentication required. Soft-deleted users return `404`.

| Code | Description |
|------|-------------|
| `200` | `UserPublicSchema` |
| `404` | `User not found` — user does not exist or is soft-deleted |
| `422` | `user_id` is not an integer |

```json
{
  "id": 1,
  "username": "johndoe",
  "bio": "Backend developer",
  "created_at": "2026-01-15T10:30:00.123456",
  "rating": 0,
  "avatar": "iVBORw0KGgoAAAANSUhEUg..."
}
```

### PATCH `/api/v1/users/{user_id}`

Partially updates the authenticated user's profile. Only the user with `id == user_id` may update it.

**Authentication:** required. A non-owner receives `403 {"detail": "No access."}`. The profile row is locked for update and must still be `active`; if the account was banned or soft-deleted concurrently, the update is rejected with `403 {"detail": "No access."}` before any mutation.

**Content-Type:** `multipart/form-data`. All fields are optional; omitted fields are unchanged.

| Field | Type | Description |
|-------|------|-------------|
| `username` | string | New username (2–50, only `[A-Za-z0-9_.-]`, stored lowercase; reserved `dev`/`deleted_*` -> `422`) |
| `email` | string | New email (max 50, stored lowercase); requires `current_password` |
| `bio` | string | New bio (max 1000) |
| `password` | string | New password (8–30 and at most 72 UTF-8 bytes); requires `current_password`; changing it increments `token_version` and revokes all existing tokens |
| `avatar` | file | Replacement avatar (allowlist, 5 MB / 2000×2000 limit, EXIF orientation applied, re-encoded as described above) |
| `current_password` | string | Required whenever `password` or `email` is supplied; must match the account's current password, otherwise `403 {"detail": "Invalid current password"}` (a missing value is treated the same as a wrong one). Changing only `username`, `bio`, or `avatar` does not require it. |

Returns `UserPublicSchema` with `avatar` as a boolean or `null`.

**Responses:** `200`; `400`/`413`/`415`/`422` for invalid fields or avatar (request bodies over 10 MB return `413 {"detail": "Request body too large"}` before authentication; avatar uploads over 5 MB return a `413` avatar error); `401`/`403` authentication errors, including `403 {"detail": "Invalid current password"}` for a missing/wrong `current_password` on an email/password change; `409` duplicate username/email with `{"detail": {"loc": "username" | "email", "msg": "..."}}`. An email change alone does not revoke existing tokens; a password change does.

### DELETE `/api/v1/users/{user_id}`

Soft-deletes the authenticated user's account and frees its username/email. Only the user with `id == user_id` may delete it.

**Authentication:** required. A token for another user returns `403 {"detail": "No access."}`.

**Responses**

| Code | Description |
|------|-------------|
| `204` | Account soft-deleted; no body |
| `401` | `Invalid token` / `Inactive user` |
| `403` | `No access.` (non-owner or missing auth scheme handled per authentication rules) |

On first deletion the row is kept with `status = deleted`, `token_version` is incremented atomically, and identity/profile fields are anonymized and cleared:

- `username` → `deleted_{user_id}` (or `deleted_{user_id}_{suffix}` if that username is already taken)
- `email` → `deleted_{user_id}@deleted.invalid`
- `bio` → `null`, `avatar` → `null`, `rating` → `0`

The original username/email are immediately available for new registration (the `deleted_` prefix and `dev` are reserved, so they cannot be re-registered directly). Deletion is idempotent: repeating `DELETE` with the same access token that performed the deletion returns `204` (the endpoint recognizes the deleted user at exactly one version behind); no profile is returned, and other stale tokens are rejected. `GET /api/v1/users/{user_id}` for a soft-deleted user returns `404 {"detail": "User not found"}`. Deleted users cannot log in, refresh tokens, use existing tokens, or have their status changed by an admin (`409`).

### PATCH `/api/v1/users/{user_id}/status`

Administrator-only account status change (ban/unban). Requires an active admin access token.

**Authentication:** required admin. Errors:

| Request state | Result |
|---------------|--------|
| No `Authorization` header | `401 {"detail": "Not authenticated"}` |
| Non-Bearer or malformed `Authorization` header | `401 {"detail": "Invalid token"}` |
| Invalid/expired/revoked/untyped token | `401 {"detail": "Invalid token"}` |
| Inactive user token | `401 {"detail": "Inactive user"}` |
| Token for missing user | `401 {"detail": "Invalid token"}` |
| Active non-admin user | `403 {"detail": "Admin access required"}` |

**Request body (`application/json`):**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `status` | string | yes | `"active"` or `"banned"` |

**Response `200`:**

```json
{
  "id": 2,
  "username": "johndoe",
  "status": "banned"
}
```

**Responses**

| Code | Description |
|------|-------------|
| `200` | Updated status (`{"id": int, "username": str, "status": "active" \| "banned"}`) |
| `400` | Admin attempts to ban themselves (`Cannot ban yourself`) |
| `401` | Missing/invalid/inactive authentication (see table above) |
| `403` | Authenticated user is not an admin (`Admin access required`) |
| `404` | Target user does not exist (`User not found`) |
| `409` | Target user is soft-deleted (`Cannot change status of deleted user`), or banning would remove the last active administrator (`Cannot remove the last active administrator`) |
| `422` | Status is missing or not one of `"active"`/`"banned"` |

Any actual status change increments the target user's `token_version`, immediately invalidating their existing access and refresh tokens. Banning blocks login, token use, and refresh until unbanned; after unbanning the user can log in again to obtain fresh tokens (old tokens remain revoked).

Status changes are serialized with a transaction-scoped PostgreSQL advisory lock and re-read the target row `FOR UPDATE`, so concurrent admin bans cannot leave the system without an active administrator. Banning an active administrator is rejected with `409 {"detail": "Cannot remove the last active administrator"}` when no other active administrator remains (for example, when the acting administrator was banned concurrently).

---

## Follows API

Prefix: `/api/v1/follows`

Requires an active authenticated user except the public user relation lists (`401`/`403` auth errors as documented for JWT-protected routes).

| Method | Path | Auth | Description |
|---|---|---|---|
| `POST` | `/{user_id}` | yes | Follow an active user; returns `201` `{follower_id, following_id, created_at}` |
| `DELETE` | `/{user_id}` | yes | Unfollow; `204` |
| `GET` | `/following/` | yes | Current user's followed writers (`Page[WriterSummarySchema]`) |
| `GET` | `/followers/` | yes | Current user's followers (`Page[WriterSummarySchema]`) |
| `GET` | `/user/{user_id}/following/` | optional | Writers followed by a user |
| `GET` | `/user/{user_id}/followers/` | optional | Followers of a user |

All list endpoints accept `limit` `1..100` (default `20`) and `offset` `0..1000000` and return active accounts only, ordered by follow time descending. `WriterSummarySchema` fields: `id`, `username`, `bio`, `created_at`, `published_article_count`, `followers_count`, `is_following`.

Errors: `POST` returns `400 You cannot follow yourself`, `400 Already following`, `404 User not found` (missing or non-active target); `DELETE` returns `404 Follow not found`; public lists return `404 User not found` for missing or soft-deleted users.

The public profile response (`GET /api/v1/users/{user_id}`) and the writers directory (`GET /api/v1/users/`) include `followers_count`, `following_count` (profile only) and `is_following` for the authenticated viewer.

---

## Notifications API

Prefix: `/api/v1/notifications`

All endpoints require an active authenticated user (`403 Not authenticated` otherwise) and only operate on the caller's own notifications.

| Method | Path | Description |
|---|---|---|
| `GET` | `/` | Page of notifications (`limit` `1..100` default `20`, `offset` `0..1000000`, `unread=true` to filter unread). Newest first. |
| `GET` | `/unread-count` | `{"count": int}` for unread notifications |
| `PATCH` | `/{notification_id}/read` | Mark one notification read; returns `NotificationOut` (idempotent, `404 Notification not found` for missing or foreign notifications) |
| `POST` | `/read-all` | Mark all notifications read; returns `{"updated": int}` |

`NotificationOut`: `id`, `type` (`comment`/`reply`/`like_article`/`like_comment`/`follow`), `actor {id, username}`, `article_id`, `article_title`, `comment_id`, `comment_excerpt` (whitespace-normalized, truncated to 160 characters), `created_at`, `read_at`.

Notifications are created automatically for: comments on your article (`comment`), replies to your comment (`reply`; a reply also creates a `comment` notification for the article author when that is a different user), likes on your article (`like_article`) or comment (`like_comment`), and new followers (`follow`). Self-actions are ignored, duplicate notifications for the same actor/type/target are not repeated, and notifications from banned/soft-deleted actors are hidden from the list and unread count. Deleting an article or comment cascades its notifications.

---

## Articles API

Prefix: `/api/v1/articles`

### Response schemas

**Embedded author (`AuthorBriefSchema`):** `{"id": int, "username": string}`

**Tag (`TagReadSchema`):** `{"id": int, "name": string}`

**`ArticleReadSchema`** — returned by `POST /`, `GET /{article_id}`, `PATCH /{article_id}`, and the cover endpoints:

| Field | Type | Description |
|-------|------|-------------|
| `id` | integer | Article ID |
| `title` | string | Title (1–255 characters) |
| `content` | string | Full content (1–100000 characters) |
| `user_id` | integer | Author user ID |
| `author` | object | `{id, username}` |
| `created_at` | string | ISO 8601 UTC timestamp |
| `updated_at` | string | ISO 8601 UTC timestamp |
| `is_published` | boolean | Publication flag |
| `rating` | number | Article rating (separate from likes) |
| `like_count` | integer | Number of article likes |
| `comment_count` | integer | Number of comments on the article authored by active accounts (not viewer-dependent; comments by banned/soft-deleted accounts are excluded) |
| `is_liked` | boolean | Whether the authenticated viewer liked the article; `false` for anonymous |
| `is_saved` | boolean | Whether the authenticated viewer bookmarked the article; `false` for anonymous |
| `tags` | array | `TagReadSchema[]` in persisted tag order |
| `cover` | string \| null | Base64-encoded JPEG/PNG cover image; `null` when the article has no cover |

**`ArticlePreviewSchema`** — returned inside `Page` by `GET /suggested/`, `GET /user/{user_id}`, `GET /following/`, `GET /api/v1/bookmarks/`, and `GET /{article_id}/related`:

Same fields as `ArticleReadSchema` except `content` is omitted from the JSON (`response_model_exclude_none=True`) unless `include_content=true` is requested on `GET /suggested/`. `GET /user/{user_id}` never includes content. Previews omit the `content` key entirely rather than returning `"content": null`; the same applies to `cover` when the article has no cover.

**Behavior notes:**

- `author`, `like_count`, `comment_count`, `is_liked`, and `is_saved` are present on every article response, including create and update. Tag and author loading, like and comment counts, and bookmark flags are batched/eager-loaded rather than lazy-loaded per article.
- `rating` is independent of article likes and `like_count`; it is not computed from likes.
- Client-supplied `rating` is ignored on create/update via the request schemas.
- Tag rules on create/update: each tag is stripped and lowercased; empty/whitespace-only tags are rejected (`400 Validation error`); names longer than 50 characters are rejected (`400 Validation error`); duplicates are removed preserving first-occurrence order; at most 20 unique tags are allowed. Tag names containing XML-invalid control characters or NUL bytes are rejected with `422`. Tag order is persisted (`article_tag.position`) and returned in the same order on all article responses.
- `POST` creates any missing tag rows using an upsert (`INSERT ... ON CONFLICT DO NOTHING`, then re-select), which is safe for concurrent creation of the same tag. `PATCH` with `tags` replaces the article's tag links, preserves/reorders the order of existing and newly attached tags to match the supplied list, and deletes any detached tag rows that became unused (single scoped `DELETE ... WHERE NOT EXISTS` over the detached ids). `DELETE` also deletes tag rows detached by that article if they became unused.
- `PATCH` rejects explicit `null` for `title`, `content`, `is_published`, and `tags` with `422`; omitted fields are unchanged. `title` and `content` that are empty or whitespace-only, contain NUL bytes, or contain XML-invalid control characters are rejected with `422` on create and `PATCH`; supplied text is stored verbatim (it is not stripped), while tab, newline, carriage return, and Unicode/emoji characters remain valid.
- Article CRUD maps `ValueError` to `400 Validation error`, `IntegrityError` to `400 Database integrity error`, other `SQLAlchemyError` to `500 Database error`, and unexpected exceptions to `500 Internal server error`.

### POST `/api/v1/articles/`

Creates an article as the authenticated user.

**Authentication:** required. `user_id` must equal the authenticated user's ID; otherwise `403 {"detail": "No access."}`.

**Request body (`application/json`):**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `title` | string | yes | 1–255 characters; whitespace-only values, NUL bytes, and XML-invalid control characters are rejected (`422`); stored verbatim |
| `content` | string | yes | 1–100000 characters; whitespace-only values, NUL bytes, and XML-invalid control characters are rejected (`422`); stored verbatim |
| `user_id` | integer | yes | Author ID (must be the authenticated user) |
| `is_published` | boolean | no | Default `false` |
| `tags` | string[] | no | Default `[]`; normalized, deduplicated, max 20 unique names, each non-empty and ≤50 characters; NUL bytes or XML-invalid control characters return `422`; order is persisted |

**Responses**

| Code | Description |
|------|-------------|
| `201` | `ArticleReadSchema` with `author`, `like_count: 0`, `comment_count: 0`, `is_liked: false`, `is_saved: false` |
| `400` | Tag validation error (`Validation error`) or database integrity error |
| `401` | `Invalid token` / `Inactive user` |
| `403` | `No access.` or `Not authenticated` (authentication errors) |
| `422` | Validation error (title/content blanks, NUL bytes, or XML-invalid control characters; bounds, or types; tags types, NUL bytes, or XML-invalid tag characters) |
| `500` | `Database error` / `Internal server error` |

### GET `/api/v1/articles/following/`

Authenticated. Returns published articles by active authors the viewer follows (`Page[ArticlePreviewSchema]`, no content). Supports `limit` (`1..100`, default `20`), `offset` (`0..1000000`), `sort_by` (`created_at`, `updated_at`, `rating`, `like_count`) and `order` (`asc`, `desc`). Drafts, disabled authors and non-followed authors are excluded. Anonymous requests are rejected (`403 Not authenticated`).

### GET `/api/v1/articles/suggested/`

Returns a page of **published** articles by **active** authors only (`is_published = true`; banned/soft-deleted authors are excluded). Optional authentication affects `is_liked`.

> Pagination uses `limit` and `offset`; the legacy query parameter is no longer accepted.

**Query parameters:**

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `limit` | integer | `20` | 1–100 |
| `offset` | integer | `0` | `>= 0` and `<= 1,000,000` (larger values return `422`) |
| `sort_by` | string | `created_at` | `created_at`, `updated_at`, `rating`, or `like_count` |
| `order` | string | `desc` | `asc` or `desc` |
| `tags` | string[] | none | Repeat parameter (`?tags=python&tags=fastapi`); article must have all listed tags. At most 20 values; each value is trimmed, must be 1–50 characters, must not be empty/blank and must not contain NUL bytes, otherwise `422`. Duplicates are removed preserving first-occurrence order. Values are matched case-sensitively as stored (stored lowercase) |
| `q` | string | none | Case-insensitive search in `title` and `content` (max 200 characters); wildcard characters `%`, `_`, and `\` match literally; blank values are ignored; values containing a NUL byte return `422` |
| `start_date` | string | none | `yyyy-mm-dd`; includes articles created on/after `00:00:00` |
| `end_date` | string | none | `yyyy-mm-dd`; inclusive day boundary — matches `created_at < end_date + 1 day`, so timestamps through `23:59:59.999999` are included. `9999-12-31` is rejected with `422` because adding one day would overflow; the latest accepted date is `9999-12-30` |
| `user_id` | integer | none | Filter by author ID |
| `include_content` | boolean | `false` | Include `content` in each preview item |

Tag names are matched as stored (stored lowercase). Invalid dates (including out-of-range `end_date`) return `422` with messages such as `Invalid start_date format. Use yyyy-mm-dd (e.g., 2022-02-22)`.

**Responses**

| Code | Description |
|------|-------------|
| `200` | `Page[ArticlePreviewSchema]` with `content` key omitted unless `include_content=true` |
| `401` | Invalid/expired/inactive optional-auth token |
| `422` | Invalid pagination, sort, filter, or date parameter (including more than 20 `tags`, empty/blank or over-50-character tag filters) |

The canonical path includes the trailing slash. `GET /api/v1/articles/suggested` redirects (`307`) to `/api/v1/articles/suggested/`.

```json
{
  "items": [
    {
      "id": 10,
      "title": "My First Article",
      "user_id": 1,
      "author": {"id": 1, "username": "johndoe"},
      "created_at": "2026-01-15T10:30:00.123456",
      "updated_at": "2026-01-15T10:30:00.123456",
      "is_published": true,
      "rating": 0.0,
      "like_count": 3,
      "comment_count": 2,
      "is_liked": false,
      "is_saved": false,
      "tags": [
        {"id": 1, "name": "python"},
        {"id": 2, "name": "fastapi"}
      ]
    }
  ],
  "total": 1,
  "limit": 20,
  "offset": 0
}
```

### GET `/api/v1/articles/user/{user_id}`

Returns a page of a user's articles. Optional authentication. Each item is an `ArticlePreviewSchema` **without** the `content` key. Unknown `user_id` values, and users who are banned or soft-deleted, return an empty page (`total: 0`).

**Visibility rules (`published` query parameter):**

| Viewer | `published` omitted | `published=true` | `published=false` |
|--------|---------------------|------------------|-------------------|
| Owner (`viewer.id == user_id`) | All articles (published + drafts) | Published only | Drafts only |
| Another user or anonymous | Published only | Published only | `403 {"detail": "No access."}` |

**Query parameters:** `published` (boolean, optional), plus `limit` (`1`–`100`, default `20`), `offset` (`0`–`1,000,000`, default `0`; values above return `422`), `sort_by` (`created_at`/`updated_at`/`rating`/`like_count`, default `created_at`), `order` (`asc`/`desc`, default `desc`).

**Responses**

| Code | Description |
|------|-------------|
| `200` | `Page[ArticlePreviewSchema]` (no `content` key) |
| `401` | Invalid/expired/inactive optional-auth token |
| `403` | `No access.` (non-owner/anonymous requests `published=false`) |
| `422` | Invalid query parameters |

### GET `/api/v1/articles/{article_id}/related`

Returns published stories that share at least one tag with the target article (the frontend "More like this" section). Optional authentication affects `is_liked` and `is_saved`.

**Query parameters:**

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `limit` | integer | `4` | `1`–`10`; values outside the range or non-numeric values return `422` |

**Ranking and rules:**

- Only **published** articles by **active** authors are candidates; the target article itself, drafts, articles by banned/soft-deleted authors, and articles with no shared tags are excluded.
- Ordering: number of shared tags descending, then `created_at` descending, then `id` descending.
- A missing target, a target by a banned/soft-deleted author, or a draft target requested by anyone other than its author returns `404 {"detail": "Article not found"}`. The owner can request related stories for their own draft.
- An article with no tags returns `200` with `total: 0` and `items: []`.
- Each item is an `ArticlePreviewSchema` without the `content` key, with `comment_count` and viewer-dependent `like_count`, `is_liked`, and `is_saved`.
- `total` is the number of published candidates sharing at least one tag (before `limit`); `offset` is always `0`.

**Responses**

| Code | Description |
|------|-------------|
| `200` | `Page[ArticlePreviewSchema]` (no `content` key) |
| `401` | Invalid/expired/inactive optional-auth token |
| `404` | Missing article or hidden draft (`Article not found`) |
| `422` | Invalid `limit` |

Non-GET methods (for example `POST`) return `405`.

```json
{
  "items": [
    {
      "id": 12,
      "title": "Async patterns in Python",
      "user_id": 1,
      "author": {"id": 1, "username": "johndoe"},
      "created_at": "2026-02-02T12:00:00.123456",
      "updated_at": "2026-02-02T12:00:00.123456",
      "is_published": true,
      "rating": 0.0,
      "like_count": 2,
      "comment_count": 1,
      "is_liked": false,
      "is_saved": false,
      "tags": [
        {"id": 3, "name": "python"},
        {"id": 4, "name": "asyncio"}
      ]
    }
  ],
  "total": 4,
  "limit": 4,
  "offset": 0
}
```

### GET `/api/v1/articles/{article_id}`

Returns one article. Optional authentication.

| Article state | Viewer | Result |
|---------------|--------|--------|
| Published, active author | Anyone | `200 ArticleReadSchema` |
| Draft, active author | Authenticated owner | `200 ArticleReadSchema` |
| Draft, active author | Anonymous or another user | `404 {"detail": "Article not found"}` |
| Published or draft, banned/soft-deleted author | Anyone | `404 {"detail": "Article not found"}` |
| Missing | Anyone | `404 {"detail": "Article not found"}` |

Invalid/expired optional-auth tokens return `401 Invalid token`.

```json
{
  "id": 10,
  "title": "My First Article",
  "content": "This is the content of the article.",
  "user_id": 1,
  "author": {"id": 1, "username": "johndoe"},
  "created_at": "2026-01-15T10:30:00.123456",
  "updated_at": "2026-01-15T10:30:00.123456",
  "is_published": true,
  "rating": 0.0,
  "like_count": 3,
  "comment_count": 2,
  "is_liked": true,
  "is_saved": true,
  "tags": [
    {"id": 1, "name": "programming"},
    {"id": 2, "name": "python"}
  ]
}
```

### PATCH `/api/v1/articles/{article_id}`

Partially updates an article. Only the author may update it. Visibility is checked first: a missing article, another user's draft, or an article by a banned/soft-deleted author returns `404 {"detail": "Article not found"}`; a visible article owned by another user returns `403 {"detail": "No access."}`.

**Authentication:** required.

**Request body (`application/json`), all fields optional; omitted fields are unchanged:**

| Field | Type | Description |
|-------|------|-------------|
| `title` | string | 1–255 characters; whitespace-only values, NUL bytes, and XML-invalid control characters are rejected (`422`); stored verbatim |
| `content` | string | 1–100000 characters; whitespace-only values, NUL bytes, and XML-invalid control characters are rejected (`422`); stored verbatim |
| `is_published` | boolean | New publication status |
| `tags` | string[] | Replacement tag list (normalized, deduplicated, max 20; `[]` clears tags; NUL bytes or XML-invalid tag characters return `422`; persisted order follows this list and can reorder existing tags) |

Explicit `null` for `title`, `content`, `is_published`, or `tags` returns `422` (`Field cannot be null`). `rating` and `user_id` are not accepted schema fields and client-supplied values are ignored.

A `PATCH` that changes the article's tags set or order (including a tags-only update) refreshes `updated_at` (and therefore the sitemap `lastmod`). A `PATCH` whose normalized tags match the current names and order leaves `updated_at` unchanged.

**Responses**

| Code | Description |
|------|-------------|
| `200` | Updated `ArticleReadSchema` (with author and like stats) |
| `400` | Tag validation error (`Validation error`) or database integrity error |
| `401` | `Invalid token` / `Inactive user` |
| `403` | `No access.` (visible article owned by another user) or `Not authenticated` |
| `404` | `Article not found` (missing, hidden draft, or article by a banned/soft-deleted author) |
| `422` | Validation error (including explicit `null`, whitespace-only/NUL/XML-invalid `title`/`content`, NUL/XML-invalid tags, bounds, or wrong types) |
| `500` | `Database error` / `Internal server error` |

### DELETE `/api/v1/articles/{article_id}`

Deletes an article and removes any tags that become unused. Only the author may delete it. Visibility is checked first: a missing article, another user's draft, or an article by a banned/soft-deleted author returns `404 {"detail": "Article not found"}`; a visible article owned by another user returns `403 {"detail": "No access."}`. Child comments, article likes, comment likes, and bookmarks are removed through database `ON DELETE CASCADE` (ORM relationships use `passive_deletes=True`).

**Authentication:** required.

| Code | Description |
|------|-------------|
| `204` | Deleted; no body |
| `401` | `Invalid token` / `Inactive user` |
| `403` | `No access.` (visible article owned by another user) / `Not authenticated` |
| `404` | `Article not found` (missing, hidden draft, or article by a banned/soft-deleted author) |

### PUT `/api/v1/articles/{article_id}/cover`

Uploads or replaces the article cover image. Only the author may change it. Visibility is checked first: a missing article, another user's draft, or an article by a banned/soft-deleted author returns `404 {"detail": "Article not found"}`; a visible article owned by another user returns `403 {"detail": "No access."}`.

**Authentication:** required.

**Request body (`multipart/form-data`):**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `cover` | file | yes | Image upload (JPEG/PNG/WEBP/GIF content type, max 5 MB, dimensions max 2000×2000). EXIF orientation is applied; the image is re-encoded as PNG when it has alpha, otherwise JPEG for JPEG uploads and PNG for PNG/WEBP/GIF uploads |

**Responses**

| Code | Description |
|------|-------------|
| `200` | Updated `ArticleReadSchema` with `cover` set to the base64-encoded processed image |
| `400` | Non-image content type (`File must be an image`), dimensions above 2000×2000, decompression bomb, or re-encoded file above 5 MB; validation errors use `detail: {"loc": "cover", "msg": "..."}` |
| `401` | `Invalid token` / `Inactive user` |
| `403` | `No access.` (visible article owned by another user) / `Not authenticated` |
| `404` | `Article not found` (missing, hidden draft, or article by a banned/soft-deleted author) |
| `413` | Uploaded file exceeds 5 MB (`detail: {"loc": "cover", "msg": "File size exceeds maximum allowed 5MB"}`) |
| `415` | Unsupported content type/format or invalid image bytes (`Uploaded file is not a valid image`) |
| `422` | Missing `cover` field or malformed multipart request |

### DELETE `/api/v1/articles/{article_id}/cover`

Removes the article cover. Only the author may remove it; visibility and ownership errors match `PUT`. Idempotent when the article has no cover.

**Authentication:** required.

**Responses**

| Code | Description |
|------|-------------|
| `200` | Updated `ArticleReadSchema` with `cover: null` |
| `401` | `Invalid token` / `Inactive user` |
| `403` | `No access.` (visible article owned by another user) / `Not authenticated` |
| `404` | `Article not found` (missing, hidden draft, or article by a banned/soft-deleted author) |

---

## Comments API

Prefix: `/api/v1/comments`

### `CommentOut` schema

Every comment-returning endpoint returns this shape:

| Field | Type | Description |
|-------|------|-------------|
| `id` | integer | Comment ID |
| `content` | string | Comment text (1–10000 characters) |
| `article_id` | integer | Commented article ID |
| `article_title` | string | Current title of the commented article, loaded in a batched lookup so renames are reflected immediately (empty string only if the article row is missing) |
| `user_id` | integer | Author user ID |
| `author` | object | `{id, username}` |
| `parent_id` | integer \| null | Parent root comment ID for a one-level reply; `null` for root comments |
| `reply_count` | integer | Number of visible one-level replies nested under this root (`0` for replies and comments returned without nesting) |
| `replies` | array | Visible one-level replies (`CommentOut[]`), ascending by creation time; populated on root comments returned by `GET /article/{id}`, `GET /{id}` and `PUT /{id}`, empty otherwise |
| `created_at` | string | ISO 8601 UTC timestamp |
| `like_count` | integer | Number of comment likes |
| `is_liked` | boolean | Whether the authenticated viewer liked it; `false` for anonymous |

```json
{
  "id": 7,
  "content": "Great article, thanks!",
  "article_id": 10,
  "article_title": "My First Article",
  "user_id": 1,
  "author": {"id": 1, "username": "johndoe"},
  "parent_id": null,
  "reply_count": 1,
  "replies": [
    {
      "id": 8,
      "content": "Good point!",
      "article_id": 10,
      "article_title": "My First Article",
      "user_id": 2,
      "author": {"id": 2, "username": "janedoe"},
      "parent_id": 7,
      "reply_count": 0,
      "replies": [],
      "created_at": "2026-01-15T11:05:00.123456",
      "like_count": 0,
      "is_liked": false
    }
  ],
  "created_at": "2026-01-15T11:00:00.123456",
  "like_count": 2,
  "is_liked": false
}
```

### Comment list parameters

`GET /article/{article_id}` and `GET /user/{user_id}` use optional authentication and accept:

| Parameter | Type | Default | Rules |
|-----------|------|---------|-------|
| `limit` | integer | `20` | 1–100 |
| `offset` | integer | `0` | `>= 0` |
| `sort_by` | string | `created_at` | Only `created_at` is accepted |
| `order` | string | `asc` | `asc` or `desc` |

Both return `Page[CommentOut]`. Invalid query params return `422`; paths use `{...:int}` converters, so a non-numeric path segment (for example `/api/v1/comments/abc`) returns `404 {"detail": "Not Found"}`; invalid/expired/non-Bearer optional-auth tokens return `401 Invalid token`. Comment list endpoints do not apply an upper cap to `offset` (only `>= 0`).

Draft visibility for comments:

- Comments on a draft are visible only to the draft's author.
- Comments authored by banned or soft-deleted accounts are not visible anywhere (listings, direct reads, or mutation visibility checks) and are excluded from article `comment_count`.
- `GET /article/{article_id}` returns `404 {"detail": "Article not found"}` if the article is missing, is a draft hidden from the viewer (including anonymous viewers), or has a banned/soft-deleted author.
- `GET /user/{user_id}` returns only comments by active authors attached to visible articles (published, or the viewer's own drafts) and returns an empty page (`total: 0`) for unknown user IDs or banned/soft-deleted authors.

### GET `/api/v1/comments/article/{article_id}`

Lists root comments for a visible article, oldest first by default. Optional authentication. Replies are nested inside each root comment's `replies` array, ascending by creation time; `total` counts root threads only and pagination applies to roots. Banned/soft-deleted reply authors are omitted from `replies` and `reply_count`.

**Responses:** `200 Page[CommentOut]`, `401 Invalid token` (bad optional token), `404 Article not found` (missing or hidden draft) or `404 Not Found` (non-integer path segment), `422` invalid query values.

### GET `/api/v1/comments/user/{user_id}`

Lists comments authored by a user on visible articles, oldest first by default. Optional authentication; comments on hidden drafts and comments by banned/soft-deleted authors are filtered out. Each item includes the current `article_title`, which the frontend profile "Comments" tab uses to link back to the discussion (`order=desc` shows the newest activity first).

**Responses:** `200 Page[CommentOut]`, `401 Invalid token`, `404 Not Found` (non-integer path segment), `422` invalid query values.

### GET `/api/v1/comments/{comment_id}`

Returns one comment on a visible article. Optional authentication. Root comments include their nested replies and `reply_count`; replies include `parent_id` and an empty `replies` array.

| Code | Description |
|------|-------------|
| `200` | `CommentOut` |
| `401` | Invalid optional-auth token |
| `404` | `Comment not found` (missing comment or hidden draft); `Not Found` when `comment_id` is not an integer because the route uses `/{comment_id:int}` (for example `/api/v1/comments/abc` returns `404`, not `422`) |

### POST `/api/v1/comments/`

Creates a comment as the authenticated user.

**Authentication:** required. Ownership is checked first: if `user_id` does not equal the authenticated user's ID, the response is `403 {"detail": "No access."}`.

**Request body (`application/json`, strict types):**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `content` | string | yes | 1–10000 characters; whitespace-only content or content containing a NUL byte (`\x00`) returns `422`; stored verbatim |
| `article_id` | integer | yes | Target article ID |
| `user_id` | integer | yes | Author ID (must be the authenticated user) |
| `parent_id` | integer \| null | no | Root comment ID to reply to; omit or `null` for a root comment. Replies are limited to one level: a visible parent must belong to the same article, and replying to a reply returns `422 Replies can only be one level deep` |

The target article must be visible to the author: published articles and the author's own drafts are allowed; another user's draft or a missing article returns `404 {"detail": "Article not found"}`.

**Responses**

| Code | Description |
|------|-------------|
| `201` | `CommentOut` (for a reply, `parent_id` is set and `replies` is empty) |
| `400` | `Database integrity error` for integrity failures other than foreign-key races |
| `401` | `Invalid token` / `Inactive user` |
| `403` | `No access.` or `Not authenticated` |
| `404` | `Article not found` (missing or hidden draft); `Parent comment not found` (missing or invisible parent); `Related object not found` for a foreign-key race (SQLSTATE `23503`) |
| `422` | Validation error (including content bounds, strict type violations, whitespace-only content, and NUL bytes); `Parent comment must belong to the same article`; `Replies can only be one level deep` |
| `429` | `Too many requests` with `Retry-After` — more than `RATE_LIMIT_COMMENT_PER_MINUTE` comments from this user in the sliding 60-second window (checked after ownership and content validation) |

### PUT `/api/v1/comments/{comment_id}`

Updates a comment's text. Only the comment author may update it.

**Authentication:** required. Visibility/existence is checked first (a missing comment, or one on a hidden draft, returns `404 Comment not found`), then ownership (`403 No access.`).

**Request body (`application/json`):** `{"content": "string"}` (required, 1–10000 characters; whitespace-only content or content containing a NUL byte returns `422`; stored verbatim).

| Code | Description |
|------|-------------|
| `200` | Updated `CommentOut` |
| `401` | `Invalid token` / `Inactive user` |
| `403` | `No access.` or `Not authenticated` |
| `404` | `Comment not found` (missing or hidden draft) |
| `422` | Validation error (including whitespace-only content and NUL bytes) |

### DELETE `/api/v1/comments/{comment_id}`

Deletes a comment. Only the comment author may delete it. Visibility/existence is checked before ownership: a missing comment or hidden draft returns `404 Comment not found`, and a visible comment owned by another user returns `403 No access.`. Deletion executes a single SQL `DELETE` by primary key; a concurrent double-delete reports `404 Comment not found` rather than `500`. Child comment likes and nested replies (with their likes) are removed through database `ON DELETE CASCADE`.

**Authentication:** required.

| Code | Description |
|------|-------------|
| `204` | Deleted; no body |
| `401` | `Invalid token` / `Inactive user` |
| `403` | `No access.` / `Not authenticated` |
| `404` | `Comment not found` (missing comment, hidden draft, or already deleted by a concurrent request) |

---

## Likes API

Prefixes:

- Article likes: `/api/v1/like_articles`
- Comment likes: `/api/v1/like_comments`

A like is uniquely identified by its composite primary key: `(article_id, user_id)` for article likes and `(comment_id, user_id)` for comment likes. Each user can like a target at most once.

Visibility rules apply to likes: likes and like counts on a draft are visible only to the draft author, and creating a like requires the target to be visible to the current user. This also hides comments and comment likes attached to drafts or authored by banned/soft-deleted accounts, and hides likes on articles by banned/soft-deleted authors, from other viewers and public listings.

### Schemas

**`LikeOut` (article like responses):**

| Field | Type | Description |
|-------|------|-------------|
| `article_id` | integer | Liked article ID |
| `user_id` | integer | User who liked it |
| `created_at` | string | ISO 8601 UTC timestamp |

**`LikeCommentOut` (all comment-like responses, including `POST /api/v1/like_comments/`):**

| Field | Type | Description |
|-------|------|-------------|
| `comment_id` | integer | Liked comment ID |
| `user_id` | integer | User who liked it |
| `created_at` | string | ISO 8601 UTC timestamp |

Like creation maps database integrity errors via PostgreSQL SQLSTATE: duplicate primary key (`23505`) → `400 {"detail": "Like already exists"}`, foreign-key failure (`23503`) → `404 {"detail": "Related object not found"}`, and other integrity failures → `400 {"detail": "Database integrity error"}`. Endpoints also pre-check duplicates and target visibility.

### Like list parameters

All four list endpoints return `Page[...]` and accept:

| Parameter | Type | Default | Rules |
|-----------|------|---------|-------|
| `limit` | integer | `20` | 1–100 |
| `offset` | integer | `0` | `>= 0` (no upper cap) |
| `sort_by` | string | `created_at` | Only `created_at` is accepted |
| `order` | string | `desc` | `asc` or `desc` |

Tie-breaking uses the like composite key in the same direction (`article_id`, `user_id` or `comment_id`, `user_id`). All like read/list endpoints use **optional authentication** (see [Authentication](#authentication)): bad/malformed optional tokens return `401 Invalid token`, and a valid token exposes the viewer's own draft targets. Invalid query params return `422`; paths use `{...:int}` converters, so non-numeric path segments return `404 Not Found`.

### Article likes

#### GET `/api/v1/like_articles/{article_id}/{user_id}`

Optional authentication. Returns `200 LikeOut`. A missing article/draft hidden from the viewer returns `404 {"detail": "Like not found"}`, as does a missing like.

#### POST `/api/v1/like_articles/`

Creates a like for the authenticated user.

**Authentication:** required. Ownership is checked first: `user_id` must equal the authenticated user's ID, otherwise `403 {"detail": "No access."}`. Then the target article must be visible to the current user: a missing article or another user's draft returns `404 {"detail": "Article not found"}` (the author may like their own draft).

**Request body (`application/json`, strict types):** `{"article_id": int, "user_id": int}`

| Code | Description |
|------|-------------|
| `201` | `LikeOut` |
| `400` | `Like already exists` (pre-check or SQLSTATE `23505`); `Database integrity error` for other integrity failures |
| `401` | `Invalid token` / `Inactive user` |
| `403` | `No access.` or `Not authenticated` |
| `404` | `Article not found` (missing or hidden draft); `Related object not found` (FK race / SQLSTATE `23503`) |
| `422` | Validation error |

#### DELETE `/api/v1/like_articles/{article_id}/{user_id}`

Deletes a like. Requires authentication; `user_id` must equal the authenticated user's ID.

Ownership (`user_id == current_user.id`) is checked first (`403 No access.`), then target visibility/like existence (missing/hidden target or missing like → `404 Like not found`). The delete runs as a single SQL `DELETE` by primary key, so a concurrent double-delete returns `404 Like not found` instead of `500`.

| Code | Description |
|------|-------------|
| `204` | Deleted; no body |
| `401` | `Invalid token` / `Inactive user` |
| `403` | `No access.` / `Not authenticated` |
| `404` | `Like not found` (missing like, hidden/missing article, or already deleted by a concurrent request) |

#### GET `/api/v1/like_articles/article/{article_id}`

Optional authentication. Lists likes for a visible article, newest first by default.

**Responses:** `200 Page[LikeOut]`; `401 Invalid token` (bad optional token); `404 Article not found` (missing or hidden draft) or `404 Not Found` (non-integer path segment); `422` invalid query values.

#### GET `/api/v1/like_articles/user/{user_id}`

Optional authentication. Lists likes created by a user on articles visible to the viewer (hidden drafts are filtered out). Unknown `user_id` returns an empty page with `total: 0`.

**Responses:** `200 Page[LikeOut]`; `401 Invalid token`; `404 Not Found` (non-integer path segment); `422` invalid query values.

### Comment likes

#### GET `/api/v1/like_comments/{comment_id}/{user_id}`

Optional authentication. Returns `200 LikeCommentOut`. A missing comment, a comment on a hidden draft, or a missing like returns `404 {"detail": "Like not found"}`.

#### POST `/api/v1/like_comments/`

Creates a like on a comment for the authenticated user.

**Authentication:** required. Ownership is checked first: `user_id` must equal the authenticated user's ID, otherwise `403 {"detail": "No access."}`. Then the target comment must be visible to the current user: a missing comment or one on a hidden draft returns `404 {"detail": "Comment not found"}` (the draft author may like comments on their own draft).

**Request body (`application/json`, strict types):** `{"comment_id": int, "user_id": int}`

| Code | Description |
|------|-------------|
| `201` | `LikeCommentOut` (includes `created_at`) |
| `400` | `Like already exists` (pre-check or SQLSTATE `23505`); `Database integrity error` for other integrity failures |
| `401` | `Invalid token` / `Inactive user` |
| `403` | `No access.` or `Not authenticated` |
| `404` | `Comment not found` (missing or hidden draft); `Related object not found` (FK race / SQLSTATE `23503`) |
| `422` | Validation error |

#### DELETE `/api/v1/like_comments/{comment_id}/{user_id}`

Deletes a like. Requires authentication; `user_id` must equal the authenticated user's ID.

Ownership (`user_id == current_user.id`) is checked first (`403 No access.`), then target visibility and existence (missing/hidden target or missing like → `404 Like not found`). The delete runs as a single SQL `DELETE` by primary key, so a concurrent double-delete returns `404 Like not found` instead of `500`.

| Code | Description |
|------|-------------|
| `204` | Deleted; no body |
| `401` | `Invalid token` / `Inactive user` |
| `403` | `No access.` / `Not authenticated` |
| `404` | `Like not found` (missing like, hidden/missing comment, or already deleted by a concurrent request) |

#### GET `/api/v1/like_comments/comment/{comment_id}`

Optional authentication. Lists likes for a visible comment, newest first by default.

**Responses:** `200 Page[LikeCommentOut]`; `401 Invalid token` (bad optional token); `404 Comment not found` (missing comment or hidden draft) or `404 Not Found` (non-integer path segment); `422` invalid query values.

#### GET `/api/v1/like_comments/user/{user_id}`

Optional authentication. Lists likes created by a user on comments attached to visible articles (likes on hidden drafts are filtered out). Unknown `user_id` returns an empty page with `total: 0`.

**Responses:** `200 Page[LikeCommentOut]`; `401 Invalid token`; `404 Not Found` (non-integer path segment); `422` invalid query values.

```json
{
  "items": [
    {
      "comment_id": 7,
      "user_id": 2,
      "created_at": "2026-01-15T12:00:00.000000"
    }
  ],
  "total": 1,
  "limit": 20,
  "offset": 0
}
```

---

## Tags API

Prefix: `/api/v1/tags`

### `TagSummarySchema`

| Field | Type | Description |
|-------|------|-------------|
| `id` | integer | Tag ID |
| `name` | string | Stored tag name |
| `article_count` | integer | Number of published articles attached to the tag |

### GET `/api/v1/tags/`

Anonymous. Returns tags attached to at least one **published** article by an **active** author (tags used only by drafts or by banned/soft-deleted authors are omitted), ordered by `article_count` descending, then `name` ascending in deterministic C/byte order (independent of database locale). Counts only include published articles by active authors.

**Query parameters:**

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `limit` | integer | `20` | 1–100 |
| `offset` | integer | `0` | `>= 0` and `<= 1,000,000` |

**Responses**

| Code | Description |
|------|-------------|
| `200` | `Page[TagSummarySchema]` |
| `422` | Invalid pagination parameters |

```json
{
  "items": [
    {"id": 2, "name": "python", "article_count": 12},
    {"id": 5, "name": "fastapi", "article_count": 8}
  ],
  "total": 2,
  "limit": 20,
  "offset": 0
}
```

---

## Bookmarks API

Prefix: `/api/v1/bookmarks`

Bookmarks are private per-user saved articles. A user can bookmark an article at most once; both foreign keys (`article.id`, `user.id`) cascade on delete.

### `BookmarkOut` schema

| Field | Type | Description |
|-------|------|-------------|
| `article_id` | integer | Bookmarked article ID |
| `user_id` | integer | Owner of the bookmark |
| `created_at` | string | ISO 8601 UTC timestamp of when the article was saved |

### GET `/api/v1/bookmarks/`

Returns the authenticated user's saved stories as `Page[ArticlePreviewSchema]` (`content` key omitted), ordered by bookmark creation time descending with `article_id` as tie-breaker. Articles the user can no longer see (for example, a draft that belongs to someone else, or an article authored by a banned/soft-deleted account) are excluded; the user's own drafts remain visible.

**Authentication:** required.

**Query parameters:**

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `limit` | integer | `20` | 1–100 |
| `offset` | integer | `0` | `>= 0` and `<= 1,000,000` |

**Responses**

| Code | Description |
|------|-------------|
| `200` | `Page[ArticlePreviewSchema]` with `is_saved: true` on each item |
| `401` | `Invalid token` / `Inactive user` |
| `403` | `Not authenticated` |
| `422` | Invalid pagination parameters |

### POST `/api/v1/bookmarks/`

Saves an article for the authenticated user.

**Authentication:** required. `user_id` must equal the authenticated user's ID; otherwise `403 {"detail": "No access."}`.

**Request body (`application/json`):**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `article_id` | integer | yes | Visible article ID (published or own draft) |
| `user_id` | integer | yes | Authenticated user's ID |

**Responses**

| Code | Description |
|------|-------------|
| `201` | `BookmarkOut` |
| `400` | `Bookmark already exists` (duplicate bookmark) |
| `401` | `Invalid token` / `Inactive user` |
| `403` | `No access.` or `Not authenticated` |
| `404` | `Article not found` (missing or invisible article) |
| `422` | Validation error (missing fields or wrong types) |

### DELETE `/api/v1/bookmarks/{article_id}`

Removes the authenticated user's bookmark for the article.

**Authentication:** required.

**Responses**

| Code | Description |
|------|-------------|
| `204` | Deleted; no body |
| `401` | `Invalid token` / `Inactive user` |
| `403` | `Not authenticated` |
| `404` | `Bookmark not found` (no bookmark, or the article is not visible to the caller) |

## CORS and Environment Configuration

### Environment variables

| Variable | Default | Description |
|----------|---------|-------------|
| `APP_ENV` | `production` | `development`, `test`, or `production`; controls the `DISABLE_AUTH` safety guard and affects startup behavior. `python main.py` enables uvicorn reload only when `APP_ENV=development`. |
| `BACKEND_HOST` | `0.0.0.0` | Bind address used by `python main.py` (`uvicorn.run`) |
| `BACKEND_PORT` | `8000` | Host port published by Docker Compose (`${BACKEND_PORT:-8000}:8000`). Valid range `1`–`65535`. The container always listens on internal port `8000` and its healthcheck uses `8000`. |
| `LOG_LEVEL` | `INFO` | Logging level; case-insensitive, validated to `DEBUG`, `INFO`, `WARNING`, `ERROR`, or `CRITICAL` (other values fail configuration loading at startup) |
| `LOG_FORMAT` | `text` | Log output format: `text` (default human-readable) or `json` (structured single-line JSON with `request_id` and request fields); case-insensitive, other values fail configuration loading at startup |
| `DISABLE_AUTH` | `false` | Development/test auth bypass; **startup fails** when `true` and `APP_ENV` is not `development`/`test`. Requests run as the persisted `dev` user; if that user is not `active`, requests fail closed with `403 Disabled-auth dev user is not active`. |
| `CORS_ORIGINS` | `http://localhost:3000,http://127.0.0.1:3000` | Comma-separated allowed CORS origins. Each entry is trimmed and empty entries ignored; an entry equal to `*` is rejected at configuration load (credentials are enabled, so explicit origins are required). |
| `SITE_URL` | `http://localhost:3000` | Public frontend bare origin used to build links in the RSS feed (`GET /feed.xml`), sitemap (`GET /sitemap.xml`, `GET /sitemap/{n}.xml`), and robots file (`GET /robots.txt`). Must be an `http` or `https` origin (`scheme://host[:port]`) with a host, no credentials, no path other than an optional `/`, no query, no fragment, and no whitespace; it is normalized to the origin without a trailing slash at configuration load. |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `10` | Access-token lifetime in minutes; must be `> 0` and `<= 43200` (30 days) |
| `REFRESH_TOKEN_EXPIRE_DAYS` | `7` | Refresh-token lifetime in days; must be `> 0` and `<= 3650` (10 years) |
| `RATE_LIMIT_ENABLED` | `true` | Enables per-minute rate limiting on login, registration, and comment creation; set `false` to disable the checks entirely |
| `RATE_LIMIT_LOGIN_PER_MINUTE` | `10` | Maximum `POST /jwt/login/` attempts per client IP in a 60-second sliding window; must be `> 0` and `<= 10000` |
| `RATE_LIMIT_REGISTER_PER_MINUTE` | `5` | Maximum `POST /jwt/register/` attempts per client IP in a 60-second sliding window; must be `> 0` and `<= 10000` |
| `RATE_LIMIT_COMMENT_PER_MINUTE` | `20` | Maximum `POST /api/v1/comments/` requests per authenticated user in a 60-second sliding window; must be `> 0` and `<= 10000` |
| `POSTGRES_HOST` | `localhost` | Application database host |
| `POSTGRES_PORT` | `5432` | Application database port; valid range `1`–`65535` |
| `POSTGRES_DB` | — (required) | Application database name |
| `POSTGRES_USER` | — (required) | Application database user |
| `POSTGRES_PASSWORD` | — (required) | Application database password |
| `POOL_SIZE` | `10` | SQLAlchemy connection pool size; must be `> 0` (zero or negative values fail configuration loading) |
| `MAX_OVERFLOW` | `20` | Maximum overflow connections above `POOL_SIZE`; must be `> 0` (zero or negative values fail configuration loading) |
| `TEST_POSTGRES_HOST` | none | Test database host (`TEST_POSTGRES_*` are optional for the app and required by the test suite) |
| `TEST_POSTGRES_PORT` | none | Test database port; valid range `1`–`65535` when set |
| `TEST_POSTGRES_DB` | none | Test database name; must differ from `POSTGRES_DB` (tests also fail fast when host/port/database resolve to the same target as the application database; hostnames are lowercased and loopback aliases such as `localhost`, `127.0.0.0/8`, `::1`, `0.0.0.0`, and `::` are normalized to the same local target, so `localhost` vs `127.0.0.1` with the same port and database is rejected) |
| `TEST_POSTGRES_USER` | none | Test database user |
| `TEST_POSTGRES_PASSWORD` | none | Test database password |
| `JWT_PRIVATE_KEY_PATH` | `keys/jwt-private.pem` (under `backend/content-hub`) | RS256 private key path; relative paths are resolved against `backend/content-hub` and `~` is expanded. Missing/unreadable keys raise `RuntimeError` at startup/import. |
| `JWT_PUBLIC_KEY_PATH` | `keys/jwt-public.pem` (under `backend/content-hub`) | RS256 public key path; same relative-path and validation rules as `JWT_PRIVATE_KEY_PATH` |
| `MIGRATE_TIMEOUT_SECONDS` | `60` | Timeout (in seconds) for `scripts/migrate.py`/the Docker entrypoint while waiting for PostgreSQL, acquiring the advisory lock, and running migrations. Read through Settings from `backend/.env` or the process environment (process environment wins); must be a finite number `> 0`. Invalid values make the script print `Invalid MIGRATE_TIMEOUT_SECONDS` and exit with code `2`; migration failures/timeouts exit non-zero. |
| `ADMIN_PASSWORD` | — (unset) | CLI-only password source for `scripts/create_admin.py`, read through Settings from the process environment or `backend/.env` (process environment wins); never passed in argv and not used by the API. The template ships it commented out. |

All settings can be provided entirely through environment variables — `backend/.env` is optional and only loaded when present. If both are present, environment variables take precedence. This includes `POOL_SIZE`, `MAX_OVERFLOW`, `BACKEND_HOST`, `JWT_PRIVATE_KEY_PATH`/`JWT_PUBLIC_KEY_PATH`, `MIGRATE_TIMEOUT_SECONDS`, and `ADMIN_PASSWORD`, so key paths, CLI password, and migration timeout configured in `.env` are honored. Database URLs are built with proper URL escaping for credentials containing special characters. Configuration is validated at startup: invalid ports, non-positive or over-limit token TTLs, invalid `LOG_LEVEL`/`LOG_FORMAT`, `CORS_ORIGINS` wildcard entries, non-bare-origin `SITE_URL` (path, credentials, query, fragment), non-positive pool sizes (`POOL_SIZE`/`MAX_OVERFLOW`), or non-positive/non-finite `MIGRATE_TIMEOUT_SECONDS` fail loading. Database pool settings default to `pool_size=10`, `max_overflow=20`; the async engine sets `pool_pre_ping=True`, `hide_parameters=True`, and a 10-second connection timeout.

The test suite refuses to run against the application database: `tests/conftest.py` defers database validation and engine creation to fixtures (not import/collection time), calls `ensure_test_database_isolated` on first database use, requires all `TEST_POSTGRES_*` values and a distinct `(host, port, database)` target after normalizing host case and loopback aliases (`localhost`, `127.0.0.0/8`, `::1`, `0.0.0.0`, `::`), drops and recreates the schema once per session, and truncates every table with `RESTART IDENTITY CASCADE` after each database-using test so tests start from an empty database and never depend on prior rows.

Docker startup: `backend/entrypoint.sh` runs `python scripts/migrate.py` before uvicorn. The script waits for PostgreSQL, acquires a PostgreSQL advisory lock (serializing concurrent replicas), runs `alembic upgrade head`, releases the lock, and exits non-zero on timeout or failure. Uvicorn always binds container port `8000`; `BACKEND_PORT` only changes the host-published port. The Compose backend service uses `restart: always`. Compose requires `--env-file ./backend/.env` and fails fast without it: the PostgreSQL service receives only `POSTGRES_DB`, `POSTGRES_USER`, and `POSTGRES_PASSWORD` via required `${VAR:?}` interpolation (no `env_file`). Published host ports bind to loopback only (`127.0.0.1:${POSTGRES_PORT:-5432}`, `127.0.0.1:${BACKEND_PORT:-8000}`, `127.0.0.1:3000`); the frontend waits for the backend healthcheck, sets `NUXT_API_INTERNAL_BASE=http://backend:8000` for its Nitro `/robots.txt` and `/sitemap.xml` proxies, and has its own HTTP healthcheck. The backend image contains only application sources (no `fake_data.py`, `pyrightconfig.json`, tests, or docs); `.dockerignore` excludes `.env`, `.env.example`, keys, `**/*.pem`, `.venv`, and caches. Its `HEALTHCHECK` uses `/health` with `--start-period=90s` to cover the DB wait and migrations.

Migration `9b4e7c2a6d18` lowercases existing usernames and emails and fails if normalization would create duplicates; its downgrade is intentionally a no-op because the normalization is irreversible. Migration `c3d5e7f9a1b2` drops single-column foreign-key indexes covered by the composite indexes added in `4f1c8b7d2e90` (downgrade recreates them); current head is `8a2c4e6f9b10`, which adds the `auth_session` table (`fk_auth_session_user_id_user` cascading FK, `ix_auth_session_user_id`, UTC defaults).

Admin CLI: `scripts/create_admin.py` never accepts a password in argv. It reads the password from `--password-stdin` (first line of stdin, highest precedence), then `ADMIN_PASSWORD` via Settings (process environment overrides `backend/.env`), then an interactive TTY prompt; otherwise it exits non-zero. `ADMIN_PASSWORD` is part of Settings but is consumed only by the CLI, not by the API.

`CORS_ORIGINS` parsing rules:

- Values are split on commas; leading/trailing whitespace is stripped.
- Empty entries and entries containing only whitespace are ignored.
- An empty value produces an empty allow-list, so no cross-origin browser access is allowed.
- The parsed list configures `CORSMiddleware` with credentials enabled and all methods/headers allowed.

Allowed origins are echoed in `Access-Control-Allow-Origin` (including for `OPTIONS` preflight requests); disallowed origins receive no CORS allow header. See `backend/.env.example` for the full environment template (database and test database with distinct `TEST_POSTGRES_DB=content-hub-test`, `POOL_SIZE`/`MAX_OVERFLOW`, `BACKEND_HOST`/`BACKEND_PORT`, `SITE_URL`, JWT key paths, `MIGRATE_TIMEOUT_SECONDS=60`, the variables above, and a commented `# ADMIN_PASSWORD=` placeholder).

### Authentication and revocation notes

- `expires_in` in `Token` equals `ACCESS_TOKEN_EXPIRE_MINUTES * 60`.
- Access and refresh tokens are signed with RS256 and verified against the public key.
- Each token includes `sub = str(user.id)` and `ver = user.token_version`; authenticated access and refresh checks require `ver` to equal the user's current `token_version`. Session-bound tokens also carry `sid`; access checks reject a revoked session and refresh checks require an active, unexpired session whose stored sha256 hash matches the presented refresh token.
- Refresh tokens are single-use: `POST /jwt/refresh/` rotates the token for the same session (`jti` makes each token unique), and reusing a rotated token revokes the session (`revoked_at`) and returns `401 Invalid refresh token`. Rate limiting can be disabled with `RATE_LIMIT_ENABLED=false`; limits apply per direct client IP (login/register) and per authenticated user (comment creation).
- `POST /jwt/logout/`, password changes, admin status changes, and soft deletion increment `token_version` and revoke all active sessions, revoking all existing access and refresh tokens for the user. `GET /jwt/sessions/` lists active sessions; `DELETE /jwt/sessions/{session_id}` revokes one device's session. The rate limiter is in-memory per process (single-instance only).
