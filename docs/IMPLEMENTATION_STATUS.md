# Implementation status

- **Current checkpoint:** 5: Recipes and discovery. Complete; gate A15, A16, A27 (recipe
  parts), A30, the recipe UI E2E and the cook cases of A02 all verified.
- **Commit / revision:** working tree on `dev`; the owner commits each part. I haven't
  committed anything.
- **Schema revision:** `0007` (recipes)
- **Spec version:** 1.2 plus owner decisions D28–D31, D39, D41, D42 and D44
- **Next checkpoint:** 6: Analytics (A17), plus shopping trips with receipt photos (D41).

## Checkpoint 5: implemented

- **Recipes:**
  - Create, edit and archive.
  - Ingredients are free text or linked to a product, with an optional note, an amount
    as written, an optional flag, and an "or make it with" link to another recipe.
  - Tags, total time, a yield ("¾ cup") and instructions.
  - Edits are versioned; ingredients are replaced as a whole.
- **Preview:**
  - Scaling: servings ÷ base servings, with conversion within one dimension only.
  - Allocation: first-expiring-first across ingredients, so repeated products never
    double-spend a package.
  - Packages: past-date ones are used only if ticked; unknown-amount ones are shown but
    never deducted.
  - Status per ingredient (covered, short, probably, no amount, incomparable unit, not
    linked, optional), plus "check the amounts that matter". Previewing changes nothing.
- **Cooking:**
  - **Modes:** complete, or an explicitly acknowledged partial cook.
  - **Safety:** one idempotent, all-or-nothing request, checked against recipe and
    package versions under row locks.
  - **Records:** each cook keeps what was and wasn't deducted.
  - **Afterwards:** the post-cook review shows the affected packages with the usual
    quick updates, plus "Save leftovers" (the name is prefilled and the leftover is
    linked to the cook).
- **Discovery:**
  - **Home menus:** "Make something now" (quick and snack recipes first, then "almost"
    with the missing item named, plus "Worth buying → unlocks N recipes") and "Use
    something up" (expiring items and due leftovers pre-picked, ranked by picked items
    used, then tier, then earliest expiry).
  - **Unlocks:** these are added to the list only on a tap.
- **Starter collection:**
  - **Contents:** all 42 wishlist dishes and sauces, bundled and read-only (D42).
  - **Matching:** ingredients are matched to your products by name, and you confirm the
    matches when copying.
  - **Sauce links:** links to sauces are kept when you already have a copy of the sauce.
- **Layout (owner request, D44):** filters on the right; full-width shell with the
  sidebar at the left edge.

## Verification commands actually run (2026-12-26, macOS arm64)

| Command | Result |
| --- | --- |
| `make verify` (backend) | ruff, ruff format, `mypy --strict app tests`: pass. `pytest --cov=app` against PostgreSQL 17.12: **463 passed**, 0 skipped, line coverage 97%; `services/recipes.py` 96%, `services/starters.py` 99%, `api/v1/recipes.py` 100% |
| `make test-frontend`, `check-api-drift` | vitest **125 passed**; build ok; drift check passes |
| `make lint-frontend` | my files pass. The final run failed only on `tests/flavorMap.test.tsx`, in-progress work from the parallel "btw" side session (not part of this checkpoint) |
| `make test-e2e` | **22 passed** (11 specs × Chromium desktop + WebKit iPhone 13 at 375×812), including the side session's updated shopping spec |
| `alembic check`; stepwise downgrade/upgrade round trip (test_migrations) | no drift; 0007 round trip ok |
| Docker: `pg_dump` (`backups/pre-0007-…`, checked with `pg_restore -l`, 21 tables), then `migrate` 0006 → 0007, then `docker compose up --build -d` | `/health/ready` 200; data intact (33 products, 35 active packages); `/starter-recipes` returns 401 signed out |

### Acceptance gate (Checkpoint 5)

| ID | Evidence | Result |
| --- | --- | --- |
| A15 | test_recipes: servings 4 → 2 scale exactly (1 cup → 118.294118 ml); repeated flour lines allocate first-expiring-first without double-spending (300 from the Jan package, then 100 + 200 across both); shortage, unknown-amount "probably", incomparable units and unmeasured lines reported; past-date packages listed, used only when acknowledged at preview and cook; optional lines skipped unless included; partial cook needs `acknowledge_partial` and records "Deducted 200 of 300 g" and "Not linked to stock" | pass |
| A16 | One cook record and two consume events tagged with the cook; balances exact; replay returns the same body with no new events; same key with a different body → 409; stale recipe version and stale package version → 409 with nothing deducted; more than the recipe needs → 422; package of another product, free-text line, unknown package → 422/404; amount re-checked under lock → 409. test_concurrency: two simultaneous cooks from one package → one 200, one 409 (×5). This test caught a real lost update, now fixed (D43) | pass |
| A27 (recipe part) | Only estimated stock within 25% of the need is flagged (flour 260 g for 250 g); plenty (eggs) and exact amounts (milk) aren't. Frontend: "Looks right" dismisses it | pass |
| A30 | Make now: Toast (snack) before Pancakes; free-text salt never blocks; "almost" names the missing cheese; cheese unlocks 2 recipes; no list item is created. Use up: two picked items rank first, then tier, then earliest expiry; leftovers count. Matching starters appear in make-now and disappear once copied | pass |
| A02 (cook part) | Victim recipe IDs under either household path → 404 for read, edit, archive, preview and cook; victim products, linked recipes, packages and cook IDs can't be referenced from your own recipes, starter copies, cooks or leftovers; the endpoint-coverage test now covers 74 operations | pass |
| Recipe UI E2E | `e2e/recipes.spec.ts`: write → cook at double servings → review shows 300 g left → save leftovers (name prefilled) → Home "Can make now"; copy a starter (each browser copies a different one, since the database is shared) | pass |

### Bugs found and fixed while verifying (Checkpoint 5)

- **Lost update under concurrency:** a `SELECT … FOR UPDATE` returned rows SQLAlchemy
  had already loaded, so a second cook saw a stale version and overwrote the first
  cook's deduction. Every locking read now uses `populate_existing` (D43).
- **Tags:** "Snack" was rejected because the pattern was checked before lower-casing.
- **Owner's Docker API:** it was rebuilt with 0007 code while the database was at 0006,
  so `/health/ready` returned 503. I backed up the database and migrated it.

### Side session (owner's "btw" chat), recorded at its request

- Owner review of Checkpoint 4 fixed three bugs:
  - a checkout-page crash when a ticked item appears mid-review;
  - duplicate list items when checkout resolves free text to an already-listed
    product, now 409 ALREADY_EXISTS unless it's fully bought or marked done;
  - quick tick/untick ending in a stale-version 409.
- Ticks are now sent once the box has stayed unchanged for 1 s (the owner's idea), and
  pending ticks are flushed when leaving the page.
- Backup tooling (A22, local part):
  - `make backup` writes a dump, a sha256 and a manifest (revision and per-table
    counts).
  - `make backup-test` restores into a separate local database and checks the checksum,
    the revision and every count.
  - It passed on the owner's real data (revision 0006, 21 tables). A corrupted copy and
    a mismatched manifest both fail with exit 1.

## Checkpoint 4: implemented (earlier report)

- **Low-stock alerts:** "keep at least" per product, in packages when the product has a
  size or in any unit of its dimension. Set them on the product page; Settings lists
  every alert with change, pause and remove (D39). None by default.
- **Shopping lists:** a default list per household, with free-text or product items, an
  optional amount (packages or units), notes, and edit, link or remove. Ticking moves an
  item to "In the cart" without changing stock. A product can't be listed twice.
- **Suggestions (§7.1):** threshold − measured stock − what active lists still need,
  rounded up to whole packages. An item without an amount counts as covering the
  product. Unknown-amount stock is flagged as incomplete. Nothing is added to a list
  without a tap.
- **Checkout:** ticked items → one review screen (product, amount per package,
  packages, location, best-before, price, store, date) → one idempotent, all-or-nothing
  request.
  - **Resolving free text:** a free-text item is resolved there by choosing a product
    or creating one, or it's bought without stocking (D39).
  - **Partial purchases:** these leave the remainder on the list. Over-buying caps
    progress at the target.
- **Purchase history:** trips with their store, items and recorded total (labelled
  recorded spend, with priced-line coverage). Purchased items stay on the list under
  "Recently bought".
- **Dashboard:** "Running low" with "Add …" or "On your list".
- **Product page:** "Add to shopping list" and the low-stock alert.

## Checkpoint 4 verification (earlier run, 2026-12-26)

| Command | Result |
| --- | --- |
| `make verify` | **pass** |
| ↳ ruff, ruff format --check, `mypy --strict app tests` | pass |
| ↳ `pytest --cov=app` (PostgreSQL 17.12) | **415 passed**, 0 skipped; line coverage 96%; `services/shopping.py` 96%, `api/v1/shopping.py` 100% |
| ↳ eslint, tsc, prettier, `vitest run` | pass; **102 passed** (10 files) |
| ↳ `make check-api-drift` | pass |
| `make test-e2e` | **18 passed** (9 specs × Chromium desktop + WebKit iPhone 13 at 375×812) |
| `alembic check` after 0006; stepwise downgrade/upgrade round trip (test_migrations) | no drift; round trip ok |
| Docker: `pg_dump` backup (`backups/pre-0006-…`, checked with `pg_restore -l`), then `docker compose up --build -d` | `migrate` ran 0005 → 0006 on the owner's volume; 32 products and 33 active packages preserved; one default list created; `/health/ready` 200 |

### Acceptance gate (Checkpoint 4)

| ID | Evidence | Result |
| --- | --- | --- |
| A13 | test_shopping: no thresholds by default; threshold in packages (2 bags = 2000 g) and suggestion rounded up to whole bags; pending list amounts reduce the suggestion (1.5 L → 0.5 L → covered, still "low, on list" on the dashboard); item without an amount covers; archived lists don't count; unknown-amount stock → `incomplete`; paused alerts aren't low; unit rules (incompatible, no package size, zero) 422; upsert, list and delete; base-unit change blocked. Frontend: suggestion is only added on a tap, with the suggested amount; the incomplete warning is shown; dashboard "On your list". E2E: alert → Home and Shopping "Running low" → Add 1 carton → gone from suggestions | pass |
| A14 | test_shopping: checkout stocks the package and links the purchase line to receipt and item; trip history and recorded total; **ticking changes no stock or events**; partial purchase leaves the remainder and a second checkout caps at the target (stock 16 of target 12); `mark_complete`; multi-package line splits the price exactly; **a stale or invalid second line rolls back the whole checkout** (no batches, events, lines or receipt; items unchanged); idempotent replay plus a conflicting key → 409; free text resolved at checkout; incompatible amount must be edited first; bought-not-stocked lines; unknown-amount checkout; validation; bought items locked; archived list 409. test_concurrency: two simultaneous checkouts of one item → one 200 and one 409, stocked once (×5). E2E: tick two items → review → confirm → inventory has the new carton, trip shows store and price | pass |
| A02 (checkout part) | Cross-household probes on every shopping route, plus foreign item, product and location IDs inside your own checkout → 404; the endpoint inventory test now covers 62 operations | pass |
| Shopping UI E2E | `e2e/shopping.spec.ts` on Chromium and WebKit 375×812, no horizontal overflow | pass |

### Bugs found and fixed while verifying (Checkpoint 4)

- `Result.tuples()` is deprecated in SQLAlchemy 2.1 too (like `Row.tuple()`), so rows
  are unpacked directly. `dict(result)` treated a `Result` as a mapping, so those calls
  now use `.all()`.
- **Found by the owner:** checkout with an empty store returned 500. The optional store
  field put a length check on `null`. Fixed in the schema, with tests for null, empty
  and blank stores.
- **Found by the owner:** a free-text item whose list amount doesn't match the chosen
  product (5 kg of "paper" stocked as Soy sauce, tracked by volume) was refused with no
  explanation on screen. The review now warns, and ticking "Done with this item" checks
  it off and drops the incomparable amount (D40).
- Ticking waited for the server before the checkbox changed, which felt slow, and
  Playwright saw no change. It's now optimistic, with rollback.

## Checkpoint 3: implemented (summary kept from the previous report)

- **Barcodes:** UPC-E expansion, used only when the scanner reports UPC-E (D34);
  `GET H/barcodes/{code}` resolves saved products first with no network, then the lookup
  cache, then the provider.
- **Open Food Facts adapter:** fixed origin, barcode-only requests, contact in the
  User-Agent, 3 s timeout, size cap, sanitized results, a per-household rate limit, and
  found/not-found caching (D35). It is **off by default** (D29); enabling it requires a
  contact. Verified with mocks only.
- **Batch scanning:** server-side sessions and items, so the tray survives reloads.
  Scanning a code already in the tray increments its count. Items are prefilled from the
  package size or your last stock-in (D33). Unknown barcodes are named by choosing a
  saved product or creating one. Commit is idempotent and all-or-nothing, and saves
  confirmed barcodes on products (D36). Sessions can be abandoned.
- **Camera:** `@zxing/browser` 0.2.1 behind an injectable decoder. Starts only on a
  gesture, prefers the rear camera, applies a 2 s same-code cooldown in batch mode,
  stops after one code in single mode, releases every track on stop or unmount, and
  falls back to typed entry when the camera is denied or unsupported.
- **Single-item scan on Add groceries:** a known barcode selects its product; an unknown
  one starts a new product with the barcode filled in.
- **Leftovers:** `products.kind = leftover`; quick add reuses a product by name; amount
  optional (unknown by default); optional reminder date with presets; snooze through
  batch PATCH; a reminder clears once the package is used or discarded.
- **Reminders:** due and upcoming, by household-local date, with a **badge on Home** in
  the sidebar and bottom nav whose accessible name reads "Home, N reminders due" (D28).
- **Food finds:** quick capture (what, where, start, optional end), upcoming/recent
  lists, "happening now", went/skip/remove. Never creates stock.
- **Dashboard (`GET H/dashboard` and Home):** quick actions, due reminders with Used
  it / Snooze a day / Discard, today's food finds, a use-soon list, stock counts.
- **Config:** `PRODUCT_LOOKUP_ENABLED` / `PRODUCT_LOOKUP_CONTACT` in compose and
  `.env.example`.

## Checkpoint 3 verification (earlier run, 2026-12-26)

| Command | Result |
| --- | --- |
| `make verify` | **pass** |
| ↳ ruff, ruff format --check, `mypy --strict app tests` | pass |
| ↳ `pytest --cov=app` (PostgreSQL 17.12) | **327 passed**, 0 skipped; line coverage 96%; branch coverage 94% overall, every domain service 88–100% (scanning 89%, capture 92%, product_lookup 91%, barcodes 100%) |
| ↳ eslint, tsc, prettier, `vitest run` | pass; **78 passed** (9 files) |
| ↳ `make check-api-drift` | pass |
| `make test-e2e` | **14 passed** (7 specs × Chromium desktop + WebKit iPhone 13 at 375×812), run 3 times in a row with 14/14 each |
| `alembic check` after 0004; downgrade to 0003 and back up | no drift; round trip ok |
| Docker: `pg_dump` backup, then `docker compose up --build -d` | backup written; `migrate` ran 0003 → 0004 on the owner's volume; 32 products, 33 active packages and 33 events preserved; `/health/ready` 200; `/inventory/scan`, `/leftovers/new`, `/food-finds` served 200 |

### Acceptance gate (Checkpoint 3)

| ID | Evidence | Result |
| --- | --- | --- |
| A11 | test_capture: lookup disabled by default; local match bypasses the provider (fake provider records zero calls); provider suggestion then cache hit then refetch after the TTL; not-found cached; unavailable retried; bad check digit and length 422; UPC-E hint matches the UPC-A product. test_product_lookup: request holds only the barcode and the identifying User-Agent; code mapping; sanitizing; 404, 503, timeout, network error, malformed JSON, wrong shape and oversize all degrade; enabling requires a contact. Frontend: denied camera explained, typed entry still works | pass (provider verified with mocks only, as the spec requires) |
| A28 | `test_batch_scan_review_and_commit` (prefill, repeat increments count, tray survives re-fetch, nothing stocked before commit, unready items block commit, idempotent replay), `test_failed_commit_stocks_nothing` (an item made invalid mid-review rolls back the whole batch), abandon, cross-household 404; frontend camera tests (gesture start, cooldown dedupe, single mode, tracks stopped on unmount); E2E: two scans → ×2, reload keeps the tray, save | pass |
| A29 | Unknown barcode → name it (new or existing product) → commit saves the barcode → the next scan resolves locally, prefilled and ready; linking a product with a different barcode → 409. Online lookup off; the common-items picker is deferred to Checkpoint 8 (D30) | pass (name fallback) |
| A31 | Quick add from Home flow; reminder upcoming → due on the next local day (DST-safe date math; 23:30 vs 00:01 Los Angeles test); snooze; using it up clears it; reuse by name, unit mismatch 422; foreign location 404. Frontend: badge accessible name, snooze PATCH, Used it. E2E: reminder due today shows on Home with the badge, then Used it clears it | pass |
| A32 | Capture, upcoming/recent, happening now, the default 3 h window, today-on-dashboard in the household zone, went → recent, archive, never stocks, validation, cross-household 404; E2E capture → Home → went | pass |
| A19 (inventory parts) | E2E on WebKit 375×812: no horizontal overflow on scan, leftovers, food finds, Home and inventory screens; keyboard skip link and activation | pass |

### Bugs found and fixed while verifying

- **SQL NULL logic:** a NULL end time made the "recent" food-finds filter `NOT (…)`
  evaluate to NULL, so finished finds without an end time vanished. It now compares
  `COALESCE(ends_at, starts_at + 3 h)`.
- **A foreign or archived location in quick-add leftover raised a foreign-key
  violation (500)** instead of 404/422; it's validated first now.
- **`provider_code` would have mangled real GTIN-14 case codes** (those not starting
  with 0); they now pass through unchanged.
- **WebKit E2E flakiness** traced to dev-server hot CSS reloads; E2E now runs against
  the production build (D32).
- **Repeat scans weren't one-tap** for products without a package size or usual
  location; they now prefill from your last stock-in (D33).

## Owner UI requests after Checkpoint 3 (2026-12-26)

- **Inventory rows:** only multi-package rows expand, and tapping the card (outside its
  links) shows the packages just below it. An arrow button does the same for keyboard and
  screen-reader users. The product name stays a link to the item, and an "Open" button
  does the same. Single-package rows show their own quantity line ("about 250 g ·
  Fridge").
- **Add groceries:** "Find a product you've added before" is a dropdown of all saved
  products (A–Z; brand shown) that prefills amount and location.
- **Settings:** a labelled "Settings" button in the top bar, plus a Settings link at the
  bottom of the desktop sidebar. The phone bottom bar stays at five tabs.
- **Home:** each "Use soon" item is its own small box (name, amount, date) linking to
  the item.
- **Item page:** Barcode always shown under Product details ("Not set" when empty) and
  editable (optional). Shown in printed form (UPC-A / EAN-13 / EAN-8). The server
  validates the check digit and uniqueness.
- **Verified:** `make verify` (backend 327, frontend 85), `make test-e2e` 14/14 (E2E
  updated for the single-package row and the Open button); `web` and `api` images
  rebuilt.

## Owner request: food-find details and photos (2026-12-26)

- **Form:** What, Where, When (renamed from "Starts") and a bordered Photo picker (with
  a preview) are shown by default; Ends and Notes sit in a collapsed "More details
  (optional)" section. Food finds is also linked in the desktop sidebar, above
  Settings.
- **Photos:** up to 4 per find. Added at creation or later ("Add photo"), removable,
  shown in the list and on Home. Viewable by **any signed-in user**; 401 when signed out.
  The server re-encodes them without metadata, which strips GPS (D37). Migration
  `0005`, Pillow 13.0, python-multipart 0.0.37.
- **Verified:**
  - backend 349 tests: image processing (formats, GPS removal, downscale, orientation,
    transparency, SVG/text/truncated/GIF/BMP refused, size and bomb limits) and the
    API (lifecycle, cross-household view 200 but add/delete 404, signed-out 401, CSRF,
    4-photo limit, 413);
  - frontend 88 tests;
  - E2E 16/16: a real multipart upload in Chromium and WebKit returning a re-encoded
    JPEG at the right size, 401 when signed out, removal;
  - Docker: backup, then 0004 → 0005 with data intact; `nginx -t` passes; curl shows
    a 3 MB upload passes nginx on the photo path (API 401) and is refused elsewhere
    (413).

## Owner request: inventory filters and sort (2026-12-26)

- **Filters:** a "Filter results" panel with collapsible checkbox sections (Location,
  Use by, Category; any-of within a section), counts, and Clear all. Beside the list on
  desktop, behind a "Filters" toggle on phones.
- **Sorting:** a "Sort by" menu with ✓ on the current choice and full keyboard support.
- **API:** repeatable `location_id` / `category_id`, plus sort `name_desc`, `recent`
  and `packages` (D38).
- **Verified:** backend 351, frontend 91, E2E 16/16 (now under `caffeinate -d`; see the
  D32 correction).

## Checkpoints 0–2: summary

- **0 Foundation:** Compose stack (db / migrate / api / web) healthy on Colima; only
  `web` published on loopback; internal DB network; non-root containers; security
  headers; persistence across restart.
- **1 Identity & schema:** Argon2id local auth (no password rules, D17), throttling,
  hashed rotating sessions, CSRF + Origin, owner/member CLI, household scoping, catalog
  CRUD, login and settings UI. A01, A02 and the local parts of A18 verified.
- **2 Inventory:** packages (one batch per package), append-only events, purchase
  lines, idempotent and locked mutations (consume/discard/move/correct/quick estimates),
  exact unit conversion including US measures, expiry buckets, inventory/product UI,
  Playwright harness. A03–A10, A12, A26 and A27 (inventory) verified, plus forced-overlap
  concurrency tests.

## Not run / pending

- **CI workflow** has never executed (no push). Playwright isn't in CI yet; it needs
  browser installation in the workflow.
- **Real camera scanning** isn't automated: tests use a fake decoder, as the spec asks.
  Check it on a phone with HTTPS in Checkpoint 8 (A25).
- **Online lookup against the real Open Food Facts** is untested on purpose (off until
  a contact is chosen).
- Physical iPhone checks (A25), and camera work generally, are Checkpoint 3+.
- I didn't sign in to the owner's real Docker account. The UI was verified through
  E2E against a separate throwaway database.
- PWA install / offline (A20) and UI polish: Checkpoint 8 by owner decision (D31).
- Secret-file permissions verified on Colima only; re-check on the Linux Heart host.

## Known limitations / security risks

- Login throttling is in memory, per API process (D11). No password rules (D17):
  revisit before any public exposure.
- The append-only trigger protects events even from the owner role, but separate
  least-privilege runtime/migration roles are Checkpoint 7.
- The inventory and batch lists page in memory (D21). Fine for a household; revisit if a
  household ever holds many thousands of products.
- The lookup rate limiter is in memory per process (D35), like login throttling.
- One barcode per product: a product sold under two barcodes needs two products, or
  this rule gets revisited.
- No OIDC yet; production hardening is Checkpoint 7.

## Manual / external checks pending

- A25 physical iPhone checks (later checkpoints).
