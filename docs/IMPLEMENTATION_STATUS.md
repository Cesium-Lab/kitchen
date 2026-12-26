# Implementation status

- **Current checkpoint:** 2: Inventory vertical slice. Complete; gate A03–A10, A12,
  A26, A27 (inventory parts) and the concurrency tests verified.
- **Commit / revision:** uncommitted working tree on `main`, based on `c36618c`. The owner
  asked for no commits; no tag or branch was created.
- **Schema revision:** `0003` (inventory)
- **Spec version:** 1.2 (owner preferences from `docs/MORE_IDEAS.md`)
- **Next checkpoint:** 3: Mobile/PWA, scanning and quick capture (dashboard, manifest
  and service worker, batch barcode scanning, common items, leftovers, food finds;
  A11, A28, A29, A31, A32).

## Checkpoint 2: implemented

- **Schema 0003:** `inventory_batches` (one per package), an append-only
  `stock_events` ledger (enforced by a trigger), `purchase_lines` (the only source of
  spending), `idempotency_records`, and product `package_quantity` / `package_label`.
  See DATA_MODEL.md.
- **Units:** exact conversion from g/kg/mg/oz/lb, ml/L/cup/tbsp/tsp and each to the
  base unit, rounded half-even to six decimals; dimensions never mix (D18).
  Quantities and money travel as decimal strings only.
- **Stock mutations** (services/inventory.py): stock-in (one batch per package, exact
  price split), consume, discard (waste), partial or full move (paired events, provenance
  via `origin_batch_id`), correct (target amount or `remaining_fraction` under lock,
  reason required), and metadata PATCH. Every balance change takes a row lock, checks
  `expected_version`, and recomputes under the lock. Unknown-quantity packages can be
  closed or moved only as a whole.
- **Idempotency** on every stock mutation: claim with INSERT … ON CONFLICT DO NOTHING
  in the same transaction; replay with `Idempotent-Replayed`; 409 for a changed body;
  failed requests release the key; `purge-idempotency` CLI with ≥ 30-day retention
  (D23).
- **Expiry buckets** (past / today / next 3 days / within warning days / later /
  unknown) against the household's local date, DST-safe.
- **Read side:** `GET H/inventory` (one row per product with packages earliest-expiry
  first, "about 1½ bags" via `approx_packages`, filters, offset cursor), `H/batches`,
  `H/events`.
- **Rules deferred from Checkpoint 1:** a product's base unit can't change once it has
  history; products and locations with active stock can't be archived. Both are
  race-safe through product row locks.
- **Frontend:** Inventory list (one row per product, combined amount, expiry in
  words, expandable packages marked "Use first", filters and sort in the URL, empty
  state); Add groceries (pick or create a product; amount prefilled from package size;
  unit choices that match the product; estimate/exact; "I don't know how much";
  package count; date; location; price); product page (combined summary, per-package
  Use / Update amount / Move / Discard / Edit details, a conflict prompt for stale
  versions, product editing, activity history). Idempotency keys are reused only
  when retrying after network uncertainty.
- **E2E:** Playwright harness (scripts/e2e-api.sh: fresh seeded database, real API)
  on Chromium desktop and WebKit mobile at 375×812.

## Verification commands actually run (2026-12-26, macOS arm64)

| Command | Result |
| --- | --- |
| `make verify` | **pass** |
| ↳ ruff check / format --check, `mypy --strict app tests` | pass (69 files) |
| ↳ `pytest --cov=app` (PostgreSQL 17.12) | **263 passed**, 0 skipped; line coverage 96%; with `--cov-branch` 94% overall, every domain service 88–100% (inventory 91%, units 100%, expiry 100%, idempotency 93%) |
| ↳ eslint, `tsc -b --noEmit`, prettier --check | pass |
| ↳ `vitest run` | **66 passed** (8 files) |
| ↳ `vite build` | pass |
| ↳ `make check-api-drift` | pass |
| `make test-e2e` (Playwright 1.66.1) | **8 passed**: 4 specs × {Chromium desktop, WebKit iPhone 13 at 375×812} |
| `alembic check` after 0003; downgrade to 0002 and back up | no drift; round trip ok |
| Docker: `pg_dump -Fc` backup, then `docker compose up --build -d` | backup written (mode 0600, `pg_restore --list` readable); `migrate` ran 0002 → 0003 on the existing volume; the 1 existing user/household preserved; trigger present; `/health/ready` 200; SPA routes `/inventory`, `/inventory/new`, `/inventory/products/:id` 200; unauthenticated inventory API 401 |

### Acceptance gate

| ID | Evidence (test file → test) | Result |
| --- | --- | --- |
| A03 | test_inventory → `test_one_row_per_product_with_packages` (two lots with different expiries grouped in one row, listed individually); E2E main flow | pass |
| A04 | test_units (exact conversions incl. US measures); test_inventory → `test_stock_in_converts_to_base_unit` (1.5 kg → "1500.000000"), `test_stock_in_rejects_bad_input` (negative, zero, too many decimals, JSON number, wrong dimension, unknown unit, overflow, foreign currency) | pass |
| A05 | `test_consume_and_close` (250 g → 1250 g, one consume event, version + 1, zero closes, overdraw 409); `test_stale_version_rejected` | pass |
| A06 | test_concurrency → `test_parallel_consumers_at_most_one_wins` (5 rounds: exactly one 200 and one 409, 200 g left, one event), `test_row_lock_blocks_second_writer` (forced overlap proves the wait), `test_concurrent_moves_never_duplicate_stock` | pass |
| A07 | `test_retry_returns_original_response`, `test_same_key_different_body_conflicts`, `test_failed_request_does_not_consume_key`, `test_keys_are_scoped_per_user`; concurrency: `test_concurrent_identical_stock_in_applies_once` (5 rounds), `test_duplicate_waits_for_in_flight_claim`, `test_rolled_back_claim_lets_duplicate_run` | pass |
| A08 | `test_partial_move_keeps_total_and_provenance` (total unchanged; expiry, purchase, opened, mode, estimate inherited; `origin_batch_id`; two grouped events summing to 0; still one purchase line), `test_full_move_closes_source` | pass |
| A09 | `test_unknown_quantity_lifecycle` (no fake amount; partial consume/move/correct rejected; whole move; discard with reason; null deltas), `test_close_unknown_rejected_for_measured` | pass |
| A10 | `test_correction_with_reason` (reason required; history keeps previous and resulting; no purchase or waste), `test_correct_to_zero_closes` | pass |
| A12 | test_expiry → bucket boundaries, configurable warning days, local date vs UTC across three zones, US spring-forward and fall-back boundaries, naive time rejected | pass |
| A26 | `test_one_row_per_product_with_packages` (half bag May + full bag December → "1.5" bags, FEFO suggests May, a third package joins the row, no size → base units only); frontend: inventory list shows "about 1½ bags · 2 packages"; E2E shows "about 2 bags · about 1 kg · 2 packages" | pass |
| A27 (inventory) | `test_quick_estimate_update` (½ then ¼ of the current amount under lock, never waste), `test_fraction_validation`, `test_exact_entry`; frontend: two-tap "About half left" sends `remaining_fraction`. The recipe-preview part is Checkpoint 5 | pass |

Additional integrity tests: event ledger is append-only at the database level; every
measured balance equals the sum of its event deltas; the database CHECK rejects
invalid batch states; base-unit lock and archive-with-stock rules; package size in
other units; all inventory endpoints 404 across households (A02 extended), and all 29
non-public operations 401 when unauthenticated.

### Bugs found and fixed while verifying

- PostgreSQL sessions returned timestamps in the server's local zone (+01:00); every
  connection is now pinned to UTC (D25), with a test.
- The generated TypeScript client treated defaulted request fields as required
  (openapi-typescript 7 default); generation now uses `--default-non-nullable false`
  (D26).
- The inventory row button's accessible name read "Packagesfor Flour" (no space),
  which screen readers would also say; it now has an explicit `aria-label`.
- A React list-key warning in the package quick-update buttons (seen in E2E logs).
- Test-side corrections (not app bugs): a half-even rounding expectation for 1 cup,
  an overflow test value inside the limit, and E2E waits that were satisfied too early
  by an open dropdown's option text.

## Checkpoints 0–1: summary

- **0 Foundation:** Compose stack (db / migrate / api / web) healthy on Colima; only
  `web` published on loopback; internal DB network; non-root containers; security
  headers; persistence across restart.
- **1 Identity & schema:** Argon2id local auth (no password rules, by owner decision
  D17), throttling, hashed rotating sessions, CSRF + Origin checks, owner bootstrap
  and member CLI, household scoping (404 across households), catalog CRUD, login and
  settings UI. A01, A02 and the local parts of A18 verified, including a real Docker
  bootstrap/login/restart run and a browser check.

## Not run / pending

- **CI workflow** has never executed (no push). Playwright isn't in CI yet; it needs
  browser installation in the workflow.
- Physical iPhone checks (A25), and camera work generally, are Checkpoint 3+.
- I didn't sign in to the owner's real Docker account. The UI was verified through
  E2E against a separate throwaway database.
- Secret-file permissions verified on Colima only; re-check on the Linux Heart host.

## Known limitations / security risks

- Login throttling is in memory, per API process (D11). No password rules (D17):
  revisit before any public exposure.
- The append-only trigger protects events even from the owner role, but separate
  least-privilege runtime/migration roles are Checkpoint 7.
- The inventory and batch lists page in memory (D21). Fine for a household; revisit if a
  household ever holds many thousands of products.
- No OIDC yet; production hardening is Checkpoint 7.

## Manual / external checks pending

- A25 physical iPhone checks (later checkpoints).
