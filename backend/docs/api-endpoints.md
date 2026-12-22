# Content Hub API Reference

Base URL for local development: `http://127.0.0.1:8000`

| Area | Prefix |
|------|--------|
| Health | `/health` |
| JWT authentication | `/jwt` |
| Users | `/api/v1/users` |
| Articles | `/api/v1/articles` |
| Comments | `/api/v1/comments` |
| Article likes | `/api/v1/like_articles` |
| Comment likes | `/api/v1/like_comments` |

Request/response bodies are JSON unless a section says otherwise. Timestamps are ISO 8601. Path parameters annotated as integers return `422` when they do not parse as integers (for example `/api/v1/users/abc`); routes with an `int` path converter return `404` when a non-numeric segment does not match the route.

---

## Conventions

### Authentication

Protected endpoints expect an access token:

```http
Authorization: Bearer <access_token>
```

- A missing (or non-Bearer) `Authorization` header on a protected endpoint returns `403 {"detail": "Not authenticated"}`.
- An invalid, expired, wrong-type, or untyped token returns `401 {"detail": "Invalid token"}`.
- A token for a non-`active` user (deleted/banned) returns `401 {"detail": "Inactive user"}`.
- A token whose user no longer exists returns `401 {"detail": "Invalid token"}`.
- The admin endpoint `PATCH /api/v1/users/{user_id}/status` uses optional-token parsing so that a missing `Authorization` header returns `401 {"detail": "Not authenticated"}`; an invalid/expired/inactive token still returns the `401` errors above, and an active non-admin user receives `403 {"detail": "Admin access required"}`.
- When `DISABLE_AUTH=true` is enabled in `development`/`test`, requests run as the persisted `dev` user (created on first use if missing); in any other `APP_ENV` the application refuses to start.

Some public read endpoints use **optional authentication**:

- Articles: `GET /api/v1/articles/suggested/`, `GET /api/v1/articles/user/{user_id}`, `GET /api/v1/articles/{article_id}`
- Comments: `GET /api/v1/comments/article/{article_id}`, `GET /api/v1/comments/user/{user_id}`, `GET /api/v1/comments/{comment_id}`

On these endpoints:

| Request | Behavior |
|---------|----------|
| No `Authorization` header | Anonymous request (`is_liked` is `false`, draft visibility is non-owner) |
| Valid access token | Request is evaluated as that user (`is_liked`, own drafts) |
| Invalid/expired/wrong-type/untyped Bearer token, or a non-Bearer `Authorization` header | `401 {"detail": "Invalid token"}` |
| Token for inactive user | `401 {"detail": "Inactive user"}` |
| Token for missing user | `401 {"detail": "Invalid token"}` |

Like read endpoints (`GET /api/v1/like_articles/...`, `GET /api/v1/like_comments/...`) are public and do not inspect `Authorization`.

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
| `offset` | integer | `0` | `>= 0`; negative values return `422` |
| `sort_by` | string | endpoint-specific | Invalid values return `422` |
| `order` | string | endpoint-specific | `asc` or `desc`; anything else returns `422` |

- `total` is the number of rows matching the endpoint's filters before `limit`/`offset` are applied.
- An `offset` beyond the last row returns `"items": []` with the correct `total`.
- Ties on the sort column are broken deterministically by primary key in the same direction (article `id`, comment `id`, or the like composite key).

### Errors

| Status | Meaning / examples |
|--------|--------------------|
| `400` | Duplicate like (`Like already exists`), self-ban (`Cannot ban yourself`), invalid tag list (`Validation error`), invalid avatar type/dimensions |
| `401` | Bad credentials, `Invalid token`, `Invalid refresh token`, `Inactive user`, missing token on the admin status endpoint (`Not authenticated`) |
| `403` | Missing auth on a protected endpoint (`Not authenticated`), ownership failure (`No access.`), non-admin on the admin status endpoint (`Admin access required`) |
| `404` | Missing resource (`User not found`, `Article not found`, `Comment not found`, `Like not found`), missing related object on create (`Related object not found`), hidden draft (`Article not found`), unmatched route (`Not Found`) |
| `409` | Duplicate username/email on `POST /jwt/register/` (`Username or email already exists.`) and `POST /api/v1/users/` (detail includes `loc` and `msg`); status change for a deleted user (`Cannot change status of deleted user`) |
| `413` | Avatar file exceeds 5 MB |
| `415` | Avatar is not a valid image |
| `422` | Request validation errors (invalid/missing body, query, or path values; strict-type violations; invalid date format) |
| `500` | Unexpected server/database failures return a generic response such as `{"detail": "Internal server error"}` (some CRUD paths use `{"detail": "Database error"}`); internal exception details are never returned |

Standard validation errors use FastAPI's `{"detail": [...]}` format. Some `422` responses, such as invalid `start_date`/`end_date`, use a string `detail`.

### Logging and unhandled errors

- Every HTTP request is logged with method, path, status, and duration; authorization headers, tokens, passwords, and request bodies are not logged.
- Unhandled exceptions are logged with a traceback and returned as `500 {"detail": "Internal server error"}` without exposing internal details.
- Logging verbosity is controlled by `LOG_LEVEL`; configurable via environment variables described in [CORS and Environment Configuration](#cors-and-environment-configuration).

---

## Health API

### GET `/health`

Public liveness/readiness check. Does not require authentication and does not inspect the `Authorization` header.

**Responses**

| Code | Description |
|------|-------------|
| `200` | `{"status": "ok"}` — database query succeeded |
| `503` | `{"status": "unavailable"}` — database check failed (failure is logged) |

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
| Access | `sub` (username), `username`, `email`, `type: "access"`, `iat`, `exp` | `ACCESS_TOKEN_EXPIRE_MINUTES=10` |
| Refresh | `sub` (username), `type: "refresh"`, `iat`, `exp` | `REFRESH_TOKEN_EXPIRE_DAYS=7` |

- Tokens without a `type` claim are rejected.
- Access tokens must have `type: "access"`; refresh tokens must have `type: "refresh"`.
- A refresh token cannot be used on protected endpoints, and an access token cannot be used on `/jwt/refresh/`.
- Refresh tokens are **stateless**: there is no token table, revocation, or rotation. A refresh token remains valid until it expires, even after being exchanged for a new pair.
- Non-`active` users (`deleted`, `banned`) cannot log in, refresh, or use existing tokens.

### POST `/jwt/login/`

Authenticates a user and issues a token pair.

**Content-Type:** `application/x-www-form-urlencoded`

| Form field | Type | Required | Description |
|------------|------|----------|-------------|
| `username` | string | yes | 2–50 characters |
| `password` | string | yes | 8–30 characters |

**Responses**

| Code | Description |
|------|-------------|
| `200` | Token pair |
| `401` | `Incorrect username or password` (wrong credentials or credentials failing length validation) |
| `401` | `Inactive user` (account status is not `active`) |
| `422` | Missing required form fields |

```bash
curl -X POST http://127.0.0.1:8000/jwt/login/ \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "username=johndoe&password=securepassword123"
```

### POST `/jwt/register/`

Registers a new active user and returns a token pair.

**Request body (`application/json`, strict types):**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `username` | string | yes | 2–50 characters |
| `email` | string | yes | Valid email address, max 50 characters |
| `password` | string | yes | 8–30 characters |

**Responses**

| Code | Description |
|------|-------------|
| `201` | User created; returns `Token` |
| `409` | `Username or email already exists.` |
| `422` | Validation error, including username/email/password length bounds |

### POST `/jwt/refresh/`

Exchanges a refresh token for a new access/refresh pair.

**Request body (`application/json`):**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `refresh_token` | string | yes | A refresh JWT |

**Responses**

| Code | Description |
|------|-------------|
| `200` | New token pair (`Token`) |
| `401` | `Invalid refresh token` — returned for malformed/expired/wrong-type/untyped tokens, tokens without a usable subject, and missing or inactive users |
| `422` | Missing or invalid request body |

### GET `/jwt/users/me/`

Returns the authenticated user's account information.

**Authentication:** required (`access_token`).

**Response `200`:**

| Field | Type | Description |
|-------|------|-------------|
| `id` | integer | User ID |
| `username` | string | Username |
| `email` | string | Account email |
| `logged_in_at` | integer | Token `iat` value (UNIX timestamp in seconds) |

```json
{
  "id": 1,
  "username": "johndoe",
  "email": "john@example.com",
  "logged_in_at": 1766395800
}
```

**Errors:** `401 Invalid token`, `401 Inactive user`, `403 Not authenticated`, `400 token missing 'iat' field` for a signed token that has no `iat` claim.

---

## Users API

Prefix: `/api/v1/users`

There is no user-list endpoint. The available endpoints are create, get, update, delete, and admin status management.

### User response (`UserPublicSchema`)

All user endpoints return the public schema. It never includes `email` or `password`.

| Field | Type | Description |
|-------|------|-------------|
| `id` | integer | User ID |
| `username` | string | Username |
| `bio` | string \| null | Biography |
| `created_at` | string | ISO 8601 timestamp |
| `rating` | integer | User rating (starts at `0`) |
| `is_admin` | boolean | Admin flag (new users are `false`) |
| `avatar` | string \| boolean \| null | See avatar behavior below |
| `status` | string | `active`, `deleted`, or `banned` |

**Avatar behavior:**

- `GET /api/v1/users/{user_id}` returns the avatar as a base64 string, or `null` if none.
- `POST /api/v1/users/` and `PATCH /api/v1/users/{user_id}` return a boolean (`true` when an avatar is stored) or `null` when there is no avatar.

### POST `/api/v1/users/`

Creates a user profile without authentication.

**Content-Type:** `multipart/form-data`

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `username` | string | yes | 2–50 characters |
| `email` | string | yes | Valid email, max 50 characters |
| `password` | string | yes | 8–30 characters |
| `bio` | string | no | Max 1000 characters |
| `avatar` | file | no | Optional image upload |

Avatar uploads must be an `image/*` content type, at most 5 MB, with dimensions at most 2000×2000.

**Responses**

| Code | Description |
|------|-------------|
| `201` | Created; returns `UserPublicSchema` |
| `400` | Invalid avatar content type or dimensions |
| `409` | Username or email already exists (detail contains `loc` and `msg`) |
| `413` | Avatar larger than 5 MB |
| `415` | Avatar is not a valid image |
| `422` | Validation or image-processing error |

### GET `/api/v1/users/{user_id}`

Returns a public user profile. No authentication required.

| Code | Description |
|------|-------------|
| `200` | `UserPublicSchema` |
| `404` | `User not found` |
| `422` | `user_id` is not an integer |

```json
{
  "id": 1,
  "username": "johndoe",
  "bio": "Backend developer",
  "created_at": "2026-01-15T10:30:00.123456",
  "rating": 0,
  "is_admin": false,
  "avatar": "iVBORw0KGgoAAAANSUhEUg...",
  "status": "active"
}
```

### PATCH `/api/v1/users/{user_id}`

Partially updates the authenticated user's profile. Only the user with `id == user_id` may update it.

**Authentication:** required. A non-owner receives `403 {"detail": "No access."}`.

**Content-Type:** `multipart/form-data`. All fields are optional; omitted fields are unchanged.

| Field | Type | Description |
|-------|------|-------------|
| `username` | string | New username (2–50) |
| `email` | string | New email (max 50) |
| `bio` | string | New bio (max 1000) |
| `password` | string | New password (8–30) |
| `avatar` | file | Replacement avatar (same rules as create) |

Returns `UserPublicSchema` with `avatar` as a boolean or `null`. A text-only PATCH preserves the stored avatar.

**Responses:** `200`, `403 No access.`, `404 User not found` (if the target user is missing), `409` duplicate username/email, `400`/`413`/`415`/`422` for invalid fields or avatar.

### DELETE `/api/v1/users/{user_id}`

Soft-deletes the authenticated user's account. Only the user with `id == user_id` may delete it.

**Authentication:** required. Non-owner: `403 {"detail": "No access."}`.

**Responses**

| Code | Description |
|------|-------------|
| `204` | User status set to `deleted`; no body |
| `403` | `No access.` |
| `404` | `User not found` (if the target user is missing) |

The row is preserved: `GET /api/v1/users/{user_id}` still returns the profile with `"status": "deleted"`. Deleted users cannot log in, refresh tokens, or use existing tokens.

### PATCH `/api/v1/users/{user_id}/status`

Administrator-only account status change (ban/unban). Requires an active admin access token.

**Authentication:** required admin. Errors:

| Request state | Result |
|---------------|--------|
| No `Authorization` header | `401 {"detail": "Not authenticated"}` |
| Invalid/expired/untyped token | `401 {"detail": "Invalid token"}` |
| Inactive or missing user | `401 {"detail": "Inactive user"}` / `401 {"detail": "Invalid token"}` |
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
| `409` | Target user is soft-deleted (`Cannot change status of deleted user`) |
| `422` | Status is missing or not one of `"active"`/`"banned"` |

Banning immediately blocks login, access-token use, and refresh-token exchange for the target user; setting the status back to `active` restores access.

---

## Articles API

Prefix: `/api/v1/articles`

### Response schemas

**Embedded author (`AuthorBriefSchema`):** `{"id": int, "username": string}`

**Tag (`TagReadSchema`):** `{"id": int, "name": string}`

**`ArticleReadSchema`** — returned by `POST /`, `GET /{article_id}`, and `PATCH /{article_id}`:

| Field | Type | Description |
|-------|------|-------------|
| `id` | integer | Article ID |
| `title` | string | Title |
| `content` | string | Full content |
| `user_id` | integer | Author user ID |
| `author` | object | `{id, username}` |
| `created_at` | string | ISO 8601 |
| `updated_at` | string | ISO 8601 |
| `is_published` | boolean | Publication flag |
| `rating` | number | Article rating (separate from likes) |
| `like_count` | integer | Number of article likes |
| `is_liked` | boolean | Whether the authenticated viewer liked the article; `false` for anonymous |
| `tags` | array | `TagReadSchema[]` |

**`ArticlePreviewSchema`** — returned inside `Page` by `GET /suggested/` and `GET /user/{user_id}`:

Same fields as `ArticleReadSchema` except `content` is omitted unless `include_content=true` is requested on `GET /suggested/`. User-article lists never include content.

**Behavior notes:**

- `author`, `like_count`, and `is_liked` are present on every article response, including create and update.
- `rating` is independent of article likes and `like_count`; it is not computed from likes.
- Client-supplied `rating` is ignored on create/update via the request schemas.
- Tag names in create/update are stripped, lowercased, and limited to 20 per article; empty tag names are rejected with `400 Validation error`.
- `PATCH` with `tags` replaces the article's tag links (new tags are created as needed). Deleting an article removes tag records that are no longer attached to any article; `PATCH` itself only detaches removed tags from the article.

### POST `/api/v1/articles/`

Creates an article as the authenticated user.

**Authentication:** required. `user_id` must equal the authenticated user's ID; otherwise `403 {"detail": "No access."}`.

**Request body (`application/json`):**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `title` | string | yes | Max 255 characters |
| `content` | string | yes | Article text |
| `user_id` | integer | yes | Author ID (must be the authenticated user) |
| `is_published` | boolean | no | Default `false` |
| `tags` | string[] | no | Default `[]`; max 20 names |

**Responses**

| Code | Description |
|------|-------------|
| `201` | `ArticleReadSchema` with `author`, `like_count: 0`, `is_liked: false` |
| `400` | Tag validation error (`Validation error`) |
| `403` | `No access.` |
| `422` | Validation error |
| `401`/`403` | Authentication errors |

### GET `/api/v1/articles/suggested/`

Returns a page of **published** articles only (`is_published = true`). Optional authentication.

> Breaking change: the old `count` parameter was removed. Use `limit` and `offset`.

**Query parameters:**

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `limit` | integer | `20` | 1–100 |
| `offset` | integer | `0` | `>= 0` |
| `sort_by` | string | `created_at` | `created_at`, `updated_at`, or `rating` |
| `order` | string | `desc` | `asc` or `desc` |
| `tags` | string[] | none | Repeat parameter (`?tags=python&tags=fastapi`); article must have all listed tags |
| `start_date` | string | none | `yyyy-mm-dd`; includes articles created on/after `00:00:00` |
| `end_date` | string | none | `yyyy-mm-dd`; includes articles created through `23:59:59` |
| `user_id` | integer | none | Filter by author ID |
| `include_content` | boolean | `false` | Include `content` in each preview item |

Tag names are matched as stored (stored lowercase). Invalid dates return `422` with messages such as `Invalid start_date format. Use yyyy-mm-dd (e.g., 2022-02-22)`.

**Responses**

| Code | Description |
|------|-------------|
| `200` | `Page[ArticlePreviewSchema]` |
| `401` | Invalid/expired/inactive optional-auth token |
| `422` | Invalid pagination, sort, filter, or date parameter |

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
      "is_liked": false,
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

Returns a page of a user's articles. Optional authentication.

**Visibility rules (`published` query parameter):**

| Viewer | `published` omitted | `published=true` | `published=false` |
|--------|---------------------|------------------|-------------------|
| Owner (`viewer.id == user_id`) | All articles (published + drafts) | Published only | Drafts only |
| Another user or anonymous | Published only | Published only | `403 {"detail": "No access."}` |

**Query parameters:** `published` (boolean, optional), plus `limit`, `offset`, `sort_by` (`created_at`/`updated_at`/`rating`, default `created_at`), `order` (`asc`/`desc`, default `desc`).

**Responses**

| Code | Description |
|------|-------------|
| `200` | `Page[ArticlePreviewSchema]` (no `content`) |
| `401` | Invalid/expired/inactive optional-auth token |
| `403` | `No access.` (non-owner/anonymous requests `published=false`) |
| `422` | Invalid query parameters |

### GET `/api/v1/articles/{article_id}`

Returns one article. Optional authentication.

| Article state | Viewer | Result |
|---------------|--------|--------|
| Published | Anyone | `200 ArticleReadSchema` |
| Draft | Authenticated owner | `200 ArticleReadSchema` |
| Draft | Anonymous or another user | `404 {"detail": "Article not found"}` |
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
  "is_liked": true,
  "tags": [
    {"id": 1, "name": "programming"},
    {"id": 2, "name": "python"}
  ]
}
```

### PATCH `/api/v1/articles/{article_id}`

Partially updates an article. Only the author may update it.

**Authentication:** required.

**Request body (`application/json`), all fields optional:**

| Field | Type | Description |
|-------|------|-------------|
| `title` | string | Max 255 characters |
| `content` | string | New content |
| `is_published` | boolean | New publication status |
| `tags` | string[] | Replacement tag list (max 20) |

`rating` is not an accepted schema field and client-supplied values are ignored.

**Responses**

| Code | Description |
|------|-------------|
| `200` | Updated `ArticleReadSchema` (with author and like stats) |
| `400` | Tag validation error (`Validation error`) |
| `403` | `No access.` |
| `404` | `Article not found` |
| `422` | Validation error |

### DELETE `/api/v1/articles/{article_id}`

Deletes an article and removes any tags that become unused. Only the author may delete it.

**Authentication:** required.

| Code | Description |
|------|-------------|
| `204` | Deleted; no body |
| `403` | `No access.` |
| `404` | `Article not found` |

---

## Comments API

Prefix: `/api/v1/comments`

### `CommentOut` schema

Every comment-returning endpoint returns this shape:

| Field | Type | Description |
|-------|------|-------------|
| `id` | integer | Comment ID |
| `content` | string | Comment text |
| `article_id` | integer | Commented article ID |
| `user_id` | integer | Author user ID |
| `author` | object | `{id, username}` |
| `created_at` | string | ISO 8601 |
| `like_count` | integer | Number of comment likes |
| `is_liked` | boolean | Whether the authenticated viewer liked it; `false` for anonymous |

```json
{
  "id": 7,
  "content": "Great article, thanks!",
  "article_id": 10,
  "user_id": 1,
  "author": {"id": 1, "username": "johndoe"},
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

Both return `Page[CommentOut]`. Invalid params return `422`; invalid/expired optional-auth tokens return `401 Invalid token`. Lists do not check whether the article/user exists: unknown IDs return an empty page with `total: 0`.

### GET `/api/v1/comments/article/{article_id}`

Lists comments for an article, oldest first by default. Optional authentication.

**Responses:** `200 Page[CommentOut]`, `401 Invalid token` (bad optional token), `422` invalid query/path values.

### GET `/api/v1/comments/user/{user_id}`

Lists comments authored by a user, oldest first by default. Optional authentication.

**Responses:** `200 Page[CommentOut]`, `401 Invalid token`, `422`.

### GET `/api/v1/comments/{comment_id}`

Returns one comment. Optional authentication.

| Code | Description |
|------|-------------|
| `200` | `CommentOut` |
| `401` | Invalid optional-auth token |
| `404` | `Comment not found` |

### POST `/api/v1/comments/`

Creates a comment as the authenticated user.

**Authentication:** required. `user_id` must equal the authenticated user's ID, otherwise `403 {"detail": "No access."}`.

**Request body (`application/json`, strict types):**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `content` | string | yes | Comment text |
| `article_id` | integer | yes | Target article ID |
| `user_id` | integer | yes | Author ID (must be the authenticated user) |

**Responses**

| Code | Description |
|------|-------------|
| `201` | `CommentOut` |
| `403` | `No access.` |
| `404` | `Related object not found` (unknown `article_id` or `user_id`) |
| `422` | Validation error (including strict type violations) |

### PUT `/api/v1/comments/{comment_id}`

Updates a comment's text. Only the comment author may update it.

**Authentication:** required. Existence is checked before ownership.

**Request body (`application/json`):** `{"content": "string"}` (required).

| Code | Description |
|------|-------------|
| `200` | Updated `CommentOut` |
| `403` | `No access.` (existing comment owned by another user) |
| `404` | `Comment not found` |
| `422` | Validation error |

### DELETE `/api/v1/comments/{comment_id}`

Deletes a comment. Only the comment author may delete it. Existence is checked before ownership.

**Authentication:** required.

| Code | Description |
|------|-------------|
| `204` | Deleted; no body |
| `403` | `No access.` |
| `404` | `Comment not found` |

---

## Likes API

Prefixes:

- Article likes: `/api/v1/like_articles`
- Comment likes: `/api/v1/like_comments`

A like is uniquely identified by its composite primary key: `(article_id, user_id)` for article likes and `(comment_id, user_id)` for comment likes. Each user can like a target at most once.

### Schemas

**`LikeOut` (article like responses):**

| Field | Type | Description |
|-------|------|-------------|
| `article_id` | integer | Liked article ID |
| `user_id` | integer | User who liked it |
| `created_at` | string | ISO 8601 timestamp |

**`LikeCommentOut` (comment like responses):**

| Field | Type | Description |
|-------|------|-------------|
| `comment_id` | integer | Liked comment ID |
| `user_id` | integer | User who liked it |
| `created_at` | string | ISO 8601 timestamp |

**Note:** `POST /api/v1/like_comments/` responds with `LikeCommentBase` (`comment_id`, `user_id` only — no `created_at`); all other comment-like endpoints return `LikeCommentOut`.

### Like list parameters

All four list endpoints return `Page[...]` and accept:

| Parameter | Type | Default | Rules |
|-----------|------|---------|-------|
| `limit` | integer | `20` | 1–100 |
| `offset` | integer | `0` | `>= 0` |
| `sort_by` | string | `created_at` | Only `created_at` is accepted |
| `order` | string | `desc` | `asc` or `desc` |

Tie-breaking uses the like composite key in the same direction (`article_id`, `user_id` or `comment_id`, `user_id`). Lists are public and do not verify that the target or user exists; unknown IDs return an empty page with `total: 0`. Invalid params return `422`.

### Article likes

#### GET `/api/v1/like_articles/{article_id}/{user_id}`

Public. Returns `200 LikeOut` or `404 {"detail": "Like not found"}`.

#### POST `/api/v1/like_articles/`

Creates a like for the authenticated user.

**Authentication:** required. `user_id` must equal the authenticated user's ID, otherwise `403 {"detail": "No access."}`.

**Request body (`application/json`, strict types):** `{"article_id": int, "user_id": int}`

| Code | Description |
|------|-------------|
| `201` | `LikeOut` |
| `400` | `Like already exists` |
| `403` | `No access.` |
| `404` | `Related object not found` (unknown article or user) |
| `422` | Validation error |

#### DELETE `/api/v1/like_articles/{article_id}/{user_id}`

Deletes a like. Requires authentication; `user_id` must equal the authenticated user's ID.

Ownership (`user_id == current_user.id`) is checked first, then existence.

| Code | Description |
|------|-------------|
| `204` | Deleted; no body |
| `403` | `No access.` |
| `404` | `Like not found` |

#### GET `/api/v1/like_articles/article/{article_id}`

Public. Lists likes for an article, newest first by default.

**Responses:** `200 Page[LikeOut]`, `422` invalid query/path values.

#### GET `/api/v1/like_articles/user/{user_id}`

Public. Lists likes created by a user, newest first by default.

**Responses:** `200 Page[LikeOut]`, `422` invalid query/path values.

### Comment likes

#### GET `/api/v1/like_comments/{comment_id}/{user_id}`

Public. Returns `200 LikeCommentOut` or `404 {"detail": "Like not found"}`.

#### POST `/api/v1/like_comments/`

Creates a like on a comment for the authenticated user.

**Authentication:** required. `user_id` must equal the authenticated user's ID, otherwise `403 {"detail": "No access."}`.

**Request body (`application/json`, strict types):** `{"comment_id": int, "user_id": int}`

| Code | Description |
|------|-------------|
| `201` | `{"comment_id": int, "user_id": int}` |
| `400` | `Like already exists` |
| `403` | `No access.` |
| `404` | `Related object not found` (unknown comment or user) |
| `422` | Validation error |

#### DELETE `/api/v1/like_comments/{comment_id}/{user_id}`

Deletes a like. Requires authentication; `user_id` must equal the authenticated user's ID.

Unlike article-like deletion, **existence is checked before ownership**: a missing like returns `404 Like not found`; an existing like belonging to another user returns `403 No access.`.

| Code | Description |
|------|-------------|
| `204` | Deleted; no body |
| `403` | `No access.` |
| `404` | `Like not found` |

#### GET `/api/v1/like_comments/comment/{comment_id}`

Public. Lists likes for a comment, newest first by default.

**Responses:** `200 Page[LikeCommentOut]`, `422` invalid query/path values.

#### GET `/api/v1/like_comments/user/{user_id}`

Public. Lists likes created by a user, newest first by default.

**Responses:** `200 Page[LikeCommentOut]`, `422` invalid query/path values.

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

## CORS and Environment Configuration

### Environment variables

| Variable | Default | Description |
|----------|---------|-------------|
| `APP_ENV` | `production` | `development`, `test`, or `production`; controls the `DISABLE_AUTH` safety guard and affects startup behavior |
| `LOG_LEVEL` | `INFO` | Logging level (for example `DEBUG`, `INFO`, `WARNING`) |
| `DISABLE_AUTH` | `false` | Development/test auth bypass; **startup fails** when `true` and `APP_ENV` is not `development`/`test` |
| `CORS_ORIGINS` | `http://localhost:3000,http://127.0.0.1:3000` | Comma-separated allowed CORS origins |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `10` | Access-token lifetime in minutes |
| `REFRESH_TOKEN_EXPIRE_DAYS` | `7` | Refresh-token lifetime in days |

All settings can be provided entirely through environment variables — `backend/.env` is optional and only loaded when present. If both are present, environment variables take precedence. Database URLs are built with proper URL escaping for credentials containing special characters.

`CORS_ORIGINS` parsing rules:

- Values are split on commas; leading/trailing whitespace is stripped.
- Empty entries and entries containing only whitespace are ignored.
- An empty value produces an empty allow-list, so no cross-origin browser access is allowed.
- The parsed list configures `CORSMiddleware` with credentials enabled and all methods/headers allowed.

Allowed origins are echoed in `Access-Control-Allow-Origin` (including for `OPTIONS` preflight requests); disallowed origins receive no CORS allow header. See `backend/.env.example` for the full environment template (database, test database, port, auth toggle, and the variables above).

### Authentication TTL notes

- `expires_in` in `Token` equals `ACCESS_TOKEN_EXPIRE_MINUTES * 60`.
- Refresh tokens are signed with RS256 and verified against the public key; no database state is stored for them.
- Because refresh tokens are stateless, logging out or revoking a refresh token is not supported until it expires.
