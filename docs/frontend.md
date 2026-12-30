# Frontend

[← Back to README](../README.md)

The frontend in `frontend/` is a Nuxt 4 SPA (client-side rendering, `ssr: false`) styled with the Grid & Ink editorial design system (paper/ink/signal red, 12-column grid, PrimeVue 4 components with a custom preset). Its source lives in `frontend/app/` (Nuxt's default `app/` directory, aliased as `~`); Nitro routes stay in `frontend/server/`. It covers:

- **Auth** — sign in, registration with client validation, logout (refresh+retry if the access token expired, with unsaved-draft confirm), persisted session in `localStorage`, single-flight refresh-token rotation on `401` (each refresh token is single-use on the backend; reuse revokes the session), resilient init/refresh that preserves the session on network/5xx errors, and route guards for private pages.
- **Feed & discovery** — featured story, latest list, pagination, tag filter (`/?tag=…`), full-text search (`?q=`), sorting (new/top/updated), server-backed topics (tag directory) with fallback, RSS alternate link and topic/author feed links, and honest empty/error/out-of-range-page states.
- **Articles** — view (safe text rendering for paragraphs, `##` headings, `>` quotes and fenced code; no `v-html`), table of contents with unique anchored headings, reading-progress bar, copy-link button with clipboard fallback, related stories section, comment counts, create/edit in an editor with live Write/Preview tabs, local draft autosave/restore and unsaved-changes guard, cover upload/preview/removal (cover shown in the feed hero, story rows and article page with an SVG poster fallback), publish/unpublish, delete with confirmation, drafts visible only to the owner.
- **Likes, comments & saved** — like/unlike articles and comments with reconciled state, comment sort toggle (Oldest/Newest), one-level replies (Reply form on root comments, nested thread rendering and counts), create/edit/delete comments and replies with pagination, Save/Saved bookmark controls on cards and the article page, and a protected `/saved` list with pagination and removal.
- **Profile** — public profile with avatar (base64 data URI or initials, with fallback badges in the writers directory), published stories, comments tab, owner tabs for all/published/drafts, and settings for username, bio, avatar upload, email and password changes (both require `current_password`), logout, active sessions list with per-device revocation (`DELETE /jwt/sessions/{id}`; revoking the current device clears the local session and redirects to `/login`), and soft account deletion.
- **Writers directory** — searchable `/writers` page with active writers, published-story counts, follower counts, Follow/Unfollow controls, pagination and initials badges.
- **Follows** — Follow/Unfollow buttons on profiles and in the writers directory (guests are redirected to `/login`), follower/following counters on profiles, and a protected `/following` feed of published stories from followed writers with pagination and an empty state.
- **Notifications** — unread badge on the header Notifications link (refreshed on auth/route changes), protected `/notifications` page with All/Unread tabs, mark-read and mark-all-read actions, pagination and empty/error states.
- **Admin moderation** — `/admin` (administrator accounts only, linked from the header for admins): searchable/paginated user list with status filter, ban/unban with confirmation and backend error messages; guests are redirected to `/login?redirect=/admin`, non-admins see an access-denied panel.
- **SEO routes** — the Nuxt/Nitro server proxies `/robots.txt`, `/sitemap.xml`, and `/sitemap/{n}.xml` chunks from the backend (`frontend/server/routes/robots.txt.ts`, `sitemap.xml.ts`, `sitemap/[chunk].ts` via `proxyUpstreamText`), preserving `Content-Type`/`Cache-Control` (invalid chunk names return `404`) and returning `502` when the backend is unreachable. In Compose `NUXT_API_INTERNAL_BASE=http://backend:8000` points these routes at the API container.
- **Other pages** — `/about`, `/login`, `/register`, and a styled 404/error page.

Routes: `/`, `/writers`, `/saved`, `/following`, `/notifications`, `/login`, `/register`, `/articles/new`, `/articles/:id`, `/articles/:id/edit`, `/users/:id`, `/admin`, `/about`.

The frontend expects the backend at `http://localhost:8000` by default (allowed by the backend CORS defaults for `http://localhost:3000`). Override with `NUXT_PUBLIC_API_BASE` (read at runtime through Nuxt `runtimeConfig.public.apiBase`; Nuxt Nitro honors the `NUXT_PUBLIC_API_BASE` runtime env var without a rebuild) and set `NUXT_API_INTERNAL_BASE` for the Nitro SEO proxies when the server-side backend origin differs from `http://localhost:8000` (Compose uses `http://backend:8000`).

```bash
cd frontend
corepack yarn install     # Yarn 1.22.22 is pinned via packageManager; corepack enables it
corepack yarn dev         # http://localhost:3000
corepack yarn typecheck   # nuxt typecheck (vue-tsc)
corepack yarn lint        # eslint .
corepack yarn format:check  # prettier --check .
corepack yarn test        # vitest run
corepack yarn test:coverage  # vitest run --coverage (thresholds in vitest.config.ts)
corepack yarn test:e2e:install  # install Playwright Chromium locally (CI uses --with-deps)
corepack yarn test:e2e    # Playwright smoke + axe accessibility tests (needs a reachable stack at E2E_BASE_URL)
corepack yarn build       # production build to .output/
node .output/server/index.mjs   # serve the production build on :3000
```

The Playwright suite lives in `frontend/e2e/` and targets `E2E_BASE_URL` (default `http://localhost:3000`); `smoke.spec.ts` exercises registration, publishing an article with TOC anchors, comments (create, edit, sort), likes, saves, local draft restore, logout confirmation, profile settings (bio update, active sessions list, current-session revocation, password change with `current_password`), follows and the `/following` feed, notifications, feed search/sort/tag filtering, the writers directory, and the frontend `/robots.txt`/`/sitemap.xml` proxies (including `/sitemap/1.xml` and a `404` for invalid chunk ids). `a11y.spec.ts` runs axe (`@axe-core/playwright`) against key pages (login, register, home, writers, about, saved, following, notifications, admin, editor, article with cover, comment threads and a reply, profile settings) and fails on any serious or critical violation. CI runs the suite against the full Compose stack with raised `RATE_LIMIT_*` limits because the suite registers several users in quick succession; set the same limits (or `RATE_LIMIT_ENABLED=false`) when running the suite against a local development backend. For the Docker Compose `frontend` service, image, healthcheck and runtime env, see [Docker & operations](docker.md).
