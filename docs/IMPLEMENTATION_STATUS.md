# Implementation status

- **Current checkpoint:** 1: Identity & schema. Complete; gate A01, A02 and the local
  parts of A18 verified.
- **Commit / revision:** uncommitted working tree on `main`, based on `c36618c`. The owner
  asked for no commits; no tag or branch was created (see DECISIONS D0).
- **Schema revision:** `0002` (identity and catalog tables)
- **Next checkpoint:** 2: Inventory vertical slice (measured/unknown lots, stock events,
  consume/discard/move/correct, locks and idempotency; A03–A10, A12). Spec v1.2 adds
  packages under one product row, package size, estimated quantities and quick updates
  (A26, A27), so migration 0003 extends `products` and `inventory_batches` accordingly.

## Checkpoint 1: implemented

- **Schema (0002):** users, households, household_members, sessions, categories,
  locations, products, with check constraints, case-insensitive unique names,
  composite `(household_id, id)` foreign keys, and a GTIN-14 barcode unique per
  household including archived rows. See DATA_MODEL.md.
- **Auth:** Argon2id passwords; opaque session cookie (hash stored; HttpOnly,
  SameSite=Lax, host-only, `__Host-` + Secure in production); 14-day idle and 30-day
  absolute expiry; rotation on login; revocation on logout; generic login failure with
  timing equalisation; per-account and per-client throttling (429 + Retry-After);
  session-bound HMAC CSRF token plus trusted-Origin check on unsafe methods;
  Origin + JSON-only login. See SECURITY.md.
- **Household scoping:** membership dependency (non-member → 404), owner-only household
  settings (member → 403), all nested and body-referenced IDs scoped to the path
  household.
- **API:** auth (login/logout/me), households (list/get/patch), locations and
  categories (list/create/patch/archive), products (list with search/barcode/category
  filters, create/get/patch/archive/restore). Keyset cursor pagination. Error envelope
  documented in OpenAPI. See API.md.
- **CLI:** `bootstrap-owner`, `add-member` (password via prompt, file or stdin; never
  argv), `seed-demo` (idempotent synthetic catalog; refused in production).
- **Frontend:** login page (safe `next` redirect, generic and throttling messages),
  auth gate on every app route, global 401 → sign-in with cache purge, in-memory CSRF
  token attached to unsafe requests, active-household context (remembered per device).
  Settings has a household form (owner-editable, read-only for members), locations and
  categories (add, rename, confirmed archive), profile with sign-out, and theme.
- **Docs:** SECURITY.md, DATA_MODEL.md and API.md added; ARCHITECTURE, DECISIONS
  (D9–D16) and README updated.

## Verification commands actually run (2026-12-26, macOS arm64)

| Command | Result |
| --- | --- |
| `make verify` | **pass** |
| ↳ `ruff check`, `ruff format --check`, `mypy --strict app tests` | pass (55 files) |
| ↳ `pytest --cov=app` (PostgreSQL 17.12) | **148 passed**, 0 skipped; line coverage 97%; with `--cov-branch` 95% overall, services 88–100% |
| ↳ `eslint`, `tsc -b --noEmit`, `prettier --check` | pass |
| ↳ `vitest run` | **41 passed** (6 files) |
| ↳ `vite build` | pass (JS 384 kB / 120 kB gzip) |
| ↳ `make check-api-drift` | pass |
| `alembic check` against a migrated database | no differences between models and migrations |

### Acceptance gate

| ID | How verified | Result |
| --- | --- | --- |
| A01 | Docker Compose on Colima, existing volume at `0001`: `docker compose up --build -d` ran `migrate` (0001 → 0002) and all services came up healthy. `docker compose exec -T api python -m app.cli bootstrap-owner … --password-stdin` and `seed-demo` (4 locations, 5 categories, 8 products). Through nginx on `:8080`: login 200; seeded products listed; POST without CSRF 403, with CSRF 201. Then `docker compose down` / `up`: `migrate` a no-op, the **same session cookie** and pre-restart CSRF token still valid, created location still present. Logout 204, old cookie then 401. | **pass** |
| A02 | `test_authorization.py`: 401 for all 19 non-public operations (enumerated from OpenAPI, so additions can't be missed) plus a forged cookie; foreign household → 404 identical to unknown; foreign entity IDs via own and foreign household paths → 404; foreign `category_id` / `default_location_id` in bodies → 404; listings never include foreign rows; the database rejects a cross-household FK directly. Checkout and cook cases come with Checkpoints 4–5. | **pass** |
| A18 (local) | `test_auth.py` (23 tests): cookie flags (dev and production `__Host-`/Secure); only the token hash stored; generic failures; inactive user blocked and sessions ended on deactivation; Origin required on login; form-encoded login refused; per-account and per-client throttling with expiry; absolute and idle session expiry with a fake clock; logout revocation and replay rejected; rotation on login; CSRF missing/forged/cross-session/bad Origin → 403; no password, email, token or CSRF token in any log record. Through Docker: stored hash is `$argon2id$`, token hashes 64 hex chars, and API logs contain neither the test email nor the password. OIDC parts of A18 are Checkpoint 7. | **pass** (local parts) |

### Real-browser check (built-in browser, production build via nginx, 375×812)

Visiting `/settings` signed out redirected to `/login?next=%2Fsettings`. Signing in as
the synthetic demo owner returned to `/settings`. Adding a location through the form
succeeded, using the browser's own Origin and CSRF header. No horizontal overflow at
375px (`scrollWidth == clientWidth == 375`). Sign-out returned to the login page. The
only console entry was the expected 401 from the signed-out `/auth/me` probe.

### Bugs found and fixed while verifying

- `markSignedOut` used `queryClient.clear()`, which removed the `me` query from under its
  observer, so expired sessions and sign-out never redirected (caught by frontend tests).
- The CLI never disposed its engine, leaking DB connections (caught as a ResourceWarning).
- The A02 coverage test was initially **vacuous**: FastAPI 0.168 nests routers, so
  `app.routes` had no business routes. Rewritten to enumerate OpenAPI and to assert
  the two sets match exactly.
- The pagination cursor used Python `str.lower()` while ordering used PostgreSQL `lower()`,
  which can differ for non-ASCII names. The cursor now carries the database value.
  A test paginates through accented names.
- `scripts/local-postgres.sh`: PostgreSQL refused to start without `LC_ALL` in some
  shells; the script now sets it.

## Checkpoint 0 (foundation): summary

Foundation verified earlier: Compose stack (db / migrate / api / web) healthy on
Colima; only `web` published on loopback; internal DB network; non-root containers;
security headers; persistence across restart. Details are in Git history of this file
once committed.

## Not run / pending

- **CI workflow** has never executed (no push).
- Secret-file permissions verified on Colima only; re-check on the Linux Heart host.
- **No E2E (Playwright)** yet. It is planned with the first inventory workflows
  (Checkpoint 2–3). The browser check above was manual.
- Products have API and tests but no UI yet (DECISIONS D15).
- Base-unit-change and archive-with-active-stock rules wait for inventory tables
  (Checkpoint 2).

## Known limitations / security risks

- Login throttling is in memory, per API process (DECISIONS D11).
- No OIDC yet. No password-reset flow; reset is operator-only, and that CLI command
  doesn't exist yet.
- Production hardening (HSTS, `compose.prod.yaml`, proxy trust review) is Checkpoint 7.
  Don't expose this build beyond localhost or a trusted private network.
- The dev/test local Postgres helper uses trust auth on loopback with synthetic data.

## Manual / external checks pending

- A25 physical iPhone checks (later checkpoints).
