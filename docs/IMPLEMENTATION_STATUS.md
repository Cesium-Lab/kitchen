# Implementation status

- **Current checkpoint:** 0: Foundation (complete; gate verified locally, including Docker Compose)
- **Commit / revision:** uncommitted working tree on `main`, based on `c36618c`. The owner
  asked for no commits this session, and no tag or branch was created (see DECISIONS D0).
- **Schema revision:** `0001` (baseline, no tables)

## Implemented

- Short legacy audit (DECISIONS D0); obsolete prototype files removed from the working tree.
- Backend: FastAPI app factory, validated settings with secret files and production
  safety checks, JSON structured logging with request IDs, §5.3 error envelope,
  `Cache-Control: no-store` on the API, trusted-host check, `/api/v1/health/live` and
  `/health/ready` (DB reachable and schema at head), Alembic setup and baseline
  migration, CLI (`check-config`, `export-openapi`), Dockerfile (non-root, locked deps,
  readiness healthcheck).
- Frontend: Vite + React 19 + strict TypeScript, Tailwind v4 theme tokens (light/dark/
  system, reduced motion, focus rings), React Router shell with toolbar (Cesium mark,
  app launcher, settings), sidebar plus mobile bottom nav with safe areas, skip link,
  dashboard readiness card, theme setting. Generated OpenAPI client. Routes for later
  checkpoints show an explicit "not built yet" notice instead of mock data. nginx web
  image with security headers and the same-origin API proxy.
- Infra: `compose.yaml` (db / migrate / api / web, internal DB network, loopback-only
  port, healthchecks, file secrets, log rotation), `.env.example`, Makefile (`verify`,
  `secrets`, `db-start`, `dev-api`, `dev-web`, `openapi`, `check-api-drift`, ...),
  `scripts/local-postgres.sh`, GitHub Actions CI (backend with Postgres service,
  frontend, API drift, Compose config and image builds).
- Fixtures: pytest creates and drops disposable PostgreSQL databases per session, and
  configuration environment variables are isolated in every test.

## Verification commands actually run (2026-12-26, macOS arm64)

| Command                                                         | Result                                                         |
| --------------------------------------------------------------- | -------------------------------------------------------------- |
| `make verify` (local PostgreSQL 17.12 via `make db-start`)      | **pass**                                                       |
| ↳ `ruff check`, `ruff format --check`, `mypy --strict app tests` | pass                                                           |
| ↳ `pytest --cov=app`                                             | **42 passed**, 0 skipped; coverage 92%                         |
| ↳ `eslint`, `tsc -b --noEmit`, `prettier --check`                | pass                                                           |
| ↳ `vitest run`                                                   | **22 passed** (4 files)                                        |
| ↳ `vite build`                                                   | pass (JS 365 kB / 115 kB gzip)                                 |
| ↳ `make check-api-drift`                                         | pass; also confirmed it fails when the TS schema is edited     |
| `make verify` with hostile env (`APP_ENV=production`, bogus `DATABASE_URL`) | pass (tests are hermetic)                          |
| Manual: `alembic upgrade head` on `kitchen_dev`, then uvicorn + Vite dev server, `curl /api/v1/health/ready` through the Vite proxy | 200 `{"status":"ready",...}`, `no-store` and request-ID headers present; JSON access log written |
| `python -m app.cli check-config` with unsafe production env     | exit 1, lists every problem, no secret values echoed           |
| `make secrets` (run twice)                                       | creates files once, then keeps them; files removed after the test |

Tests cover: fresh DB upgrade to head, stepwise upgrade with downgrade/upgrade round
trip, models-vs-migrations check (`alembic check`), readiness 200, 503 on an unmigrated
schema, 503 on an unreachable DB with no leak of the DSN or host, error envelopes
(409 / 422 / 404 / 405 / 500) with request IDs and no leaked internals, request-ID
sanitising, untrusted Host rejection, production config refusals, log redaction and
route templates, OpenAPI snapshot freshness, shell navigation and landmarks, launcher
keyboard/Escape/outside-click/focus return, hostile catalog names and URLs, readiness
card states and retry, and theme persistence.

## Docker Compose verification (Docker 29.10 CLI + Colima, classic builder)

`make secrets && cp .env.example .env && docker compose up --build -d`:

| Check | Result |
| --- | --- |
| First attempt | **fail**: `migrate` exited 1. pydantic-settings JSON-decoded the comma-separated `ALLOWED_HOSTS` env value. Fixed with `NoDecode`; added a unit test that loads settings from a Compose-style environment. |
| Images build (api, web) | pass |
| Startup order | db healthy → migrate `Exited (0)` → api healthy → web healthy |
| `curl 127.0.0.1:8080/api/v1/health/ready` | 200 ready; `no-store`, `X-Request-ID` (nginx-generated, propagated to API logs), CSP, nosniff |
| SPA route `/inventory` | 200 `index.html`, `Cache-Control: no-cache`, Permissions-Policy `camera=(self)` |
| Hashed asset | `public, max-age=31536000, immutable` plus CSP |
| `Host: evil.example` | 400 |
| Unknown API route | §5.3 `NOT_FOUND` envelope with request ID |
| Container users | api uid 10001, web uid 101 (nginx): both non-root |
| `nginx -t` in container | pass |
| Published ports | only `web` on `127.0.0.1:8080`; `db` and `api` unpublished |
| Network isolation | `web` cannot resolve `db`; `db` has no outbound route (internal network); `api` reaches `db` |
| Secret files (0644 in 0700 dir) readable by non-root containers | pass on Colima |
| Persistence | marker row survived `docker compose down` / `up`; `migrate` re-ran as a no-op; scratch table then dropped |
| Duplicate `X-Content-Type-Options` on API responses | found and fixed (`proxy_hide_header`) |

## Not run / pending

- **CI workflow:** written but never executed. Action versions (`checkout@v4`,
  `setup-python@v5`, `setup-node@v4`) should be confirmed on first run.
- Secret-file permissions were verified on Colima only; re-check on the Linux Heart host,
  where bind-mount ownership semantics differ.
- buildx is not installed, so builds used Docker's classic builder (the `# syntax=` line
  is ignored). `brew install docker-buildx` enables BuildKit.
- No Playwright/E2E yet (introduced with the first UI workflows, Checkpoint 2–3).

## Known limitations / security risks

- No authentication yet: every route is health or static. Auth, sessions and CSRF arrive
  in Checkpoint 1. Do not expose this build beyond localhost.
- `X-Forwarded-Proto` handling in nginx trusts the upstream hop. Tighten it together with
  `TRUSTED_PROXY_CIDRS` / `ALLOWED_HOSTS` during production hardening (Checkpoint 7).
- No HSTS, by design until a verified HTTPS domain exists (spec §10.2).
- The local Postgres helper uses trust auth (loopback only, synthetic data).

## Next checkpoint

Checkpoint 1: Identity & schema. Migration `0002` (users, households, members,
sessions, categories, locations, products), local login with Argon2id and rate
limiting, session cookie plus CSRF, `bootstrap-owner` and `seed-demo` CLI, household
scoping and 404-on-foreign-ID, a login page. Gates A01, A02 and the local parts of A18.

## Manual / external checks pending

- A01 (owner bootstrap, data persistence of real records) completes with Checkpoint 1; Compose startup itself is verified.
- A23 production compose (Checkpoint 7).
- A25 physical iPhone checks (later checkpoints).
