# Decisions

Short records of choices where the spec left room, and of any deviations from it.

## D0. Legacy audit (Checkpoint 0, baseline `c36618c`)

Inspected the tracked prototype at `main` `c36618c` ("SAVE"). It had no uncommitted
changes except the untracked spec file. Contents:

- `KitchenInventory/core`: Pint-based `Item` with a default density of 1 g/mL, which the
  spec forbids; a Pandas/CSV `Kitchen`; a YAML `RecipeBook` whose parser contains a live
  `breakpoint()` (`Kitchen.py:179`); `Recipe` with serving scaling;
  `category_database.py` with hierarchical food-type strings (`dairy-milk`,
  `meat-beef-ground`, ...).
- `KitchenInventory/server`: an early FastAPI app (in-memory routes, no auth or DB).
- `Locations/the_pit.py`: an enum of apartment storage spots (fridge/top, stove/left, ...).
- `examples/`, `recipe_books/The Pit.yaml`, `test*.yaml`, `wow.yaml`: demo fixtures
  (pancakes "Step 1..4", "Heavy milk Corporation", "Eggs-R-Us"). **No real household data
  or secrets were found.**
- `test/`: pytest suites for the old classes. Not run, because they are superseded
  (spec §0.1).

**Reused:** ideas only. Serving scaling (`base_servings`) and hierarchical locations
(fridge shelves) are noted for the seed data in Checkpoints 1 and 5. Food-category
strings may seed demo categories, but the new app does not depend on them.
**Not reused:** all code, file formats, the 1 g/mL density default, Pint, and the YAML/CSV
persistence.

**Disposition:** the legacy files are deleted in the working tree. They stay recoverable
from Git history at `c36618c`. The owner asked for no commits in this session, so the
suggested `v0.1-prototype` tag and `v2-rewrite` branch were **not** created; do this when
committing:

```bash
git tag v0.1-prototype c36618c && git switch -c v2-rewrite
```

## D1. Toolchain versions

Dependencies are pinned by lockfiles (`backend/uv.lock`, `frontend/package-lock.json`,
exact versions in `package.json`). As resolved on 2026-12-26: FastAPI 0.168, SQLAlchemy
2.1, Alembic 1.20, Pydantic 2.14, psycopg 3.3, uvicorn 0.58; React 19.3, React Router 8.5,
Vite 8.4, Tailwind 4.3, TanStack Query 5.108, Vitest 5.1, ESLint 10.

- **TypeScript 5.9.3, not 7.x.** `typescript-eslint` 8.77 supports TypeScript below 6.1,
  and `openapi-typescript` 7.13 requires TypeScript 5. Upgrade when they support 7.
- **httpx2 instead of httpx** for tests. Starlette's TestClient deprecated httpx, and the
  suite treats warnings as errors.
- Python is pinned to 3.12 (`.python-version`, `requires-python >=3.12,<3.13`). Node is
  pinned to 22 LTS (`.nvmrc`, `engines`).

## D2. Database credentials from components, not a DSN in env

Compose sets `POSTGRES_HOST/DB/USER` and `POSTGRES_PASSWORD_FILE`. The API builds the DSN
and URL-quotes the password, so the password lives in exactly one secret file that the
`db` image also reads. `DATABASE_URL` / `DATABASE_URL_FILE` are still supported, but
plain `DATABASE_URL` is refused in production so the secret cannot sit in the
environment or in `docker compose config` output.

## D3. Baseline migration has no tables

Migration `0001` only sets up the chain and fails fast below PostgreSQL 15, because
later revisions use `UNIQUE NULLS NOT DISTINCT` and built-in `gen_random_uuid()`.
Identity, household and catalog tables arrive in `0002` with Checkpoint 1. This keeps
each checkpoint's schema in its own revision (spec §4.4).

## D4. Unhandled exceptions are handled in our middleware

Starlette runs `Exception` handlers in its outermost `ServerErrorMiddleware`. By then the
request-ID context has already been reset. `RequestContextMiddleware` therefore catches
unhandled errors itself and returns the §5.3 envelope with the request ID.

## D5. Access-log route templates are rebuilt from path params

In FastAPI 0.168, nested `APIRouter`s report only their own prefix in `scope["route"]`.
The logger therefore rebuilds the template from the path by swapping matched
`path_params` values for `{name}`.

## D6. Web container: nginx-unprivileged

The `web` image is `nginxinc/nginx-unprivileged` (non-root, port 8080). It serves the
static build, proxies `/api/` to `api:8000`, and sets CSP / nosniff / Referrer-Policy /
Permissions-Policy (`camera=(self)` for the scanner) in a shared include. Hashed assets
are immutable; `index.html` is `no-cache`. Caddy remains the edge proxy on Heart.

## D7. Local Postgres helper for Docker-less development

`scripts/local-postgres.sh` runs a trust-auth cluster on `127.0.0.1:55432` with no Unix
socket, under `.local/pg`. This is acceptable only because it is loopback-only and holds
synthetic data. The spec requires Postgres for tests; this helper also works where
Docker is unavailable.

## D8. License

No license is chosen yet. The repository's visibility is unchanged until the owner
decides.

## D9. Login CSRF: strict Origin plus JSON-only body (Checkpoint 1)

The spec asks for a strict Origin check plus a pre-auth CSRF token "or equivalent". We
use the equivalent: `/auth/login` requires a trusted `Origin` and a JSON body. A
cross-site page can't send `application/json` without a CORS preflight, and the API
never grants one. That avoids a pre-auth cookie and token round trip. Authenticated
unsafe requests use a synchronizer token as specified: `HMAC(session secret, session
id)`, derived rather than stored, so it is per-session with no extra column.

## D10. Sessions: 14 days idle, 30 days absolute

Kitchen is a phone app used briefly and often, so short sessions would mean constant
re-login. `last_seen_at` is written at most every 5 minutes to avoid a database write
per request. Both lifetimes are configurable.

## D11. Login throttling in memory

Throttling uses a per-process sliding window (per account and per client address) and
no new table. This is acceptable because the deployment runs a single API process. It
resets on restart, and a multi-process deployment would need a shared store. Documented
in SECURITY.md.

## D12. Canonical barcode = GTIN-14

Products store barcodes as 14 zero-padded digits after check-digit validation. One item
read as UPC-A or EAN-13 then maps to one product, uniqueness is a plain index, and
leading zeros are kept. Display can strip padding later. UPC-E expansion comes with the
scanner (Checkpoint 3).

## D13. Extra error code ALREADY_EXISTS (409)

The spec's list has no code for duplicate names or barcodes, so `ALREADY_EXISTS` is
added with `details.field`. The error envelope is declared as every operation's
`default` response in OpenAPI. That replaces FastAPI's built-in `HTTPValidationError`
schema, which the API never returns, so generated client types match real responses.

## D14. Catalog references to foreign or archived rows

A `category_id` or `default_location_id` from another household returns 404 with
`details.field`, consistent with "inaccessible ID = not found". An archived reference
in the caller's own household returns 422. Existing references survive archiving.

## D15. Products UI deferred to Checkpoint 2

Checkpoint 1 delivers the products API fully (CRUD, archive/restore, search, barcode
filter, tested). The products UI is part of the inventory screens (`/inventory`,
`/inventory/products/:id`) in Checkpoint 2, because the spec's route table has no
standalone product-management page. Locations, categories and household settings are
in the UI now (`/settings`).

## D16. FastAPI 0.168 nested routers

`app.routes` exposes included routers as nested objects, not flat routes, so anything
enumerating endpoints (the A02 coverage test) uses the OpenAPI document instead.
SQLAlchemy 2.1 also deprecated `Row.tuple()`; rows are unpacked directly.

## D17. No password strength rules (owner decision, 2026-12-26)

The owner asked for no password restrictions. Any non-empty password is accepted (the
earlier minimum was 12 characters). Two bounds stay: not empty, because that would mean
no credential; and at most 1024 characters, which stops oversized inputs from making
Argon2 hashing expensive. Throttling, Argon2id hashing and generic login failures are
unchanged. Weak passwords are a real risk if Kitchen is ever reachable beyond a trusted
private network, so revisit this before any public exposure.
