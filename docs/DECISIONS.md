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

## D18. Units: metric, count and US customary (owner decision, Checkpoint 2)

Input units are g, kg, mg, oz, lb (to grams); ml, L, cup, tbsp, tsp (to millilitres);
and each. The US measures use their exact US customary definitions (1 cup =
236.5882365 ml, 1 oz = 28.349523125 g, …). Results are rounded half-even to six
decimals, so 1 cup is stored as 236.588236 ml. Volume never converts to weight or to a
count: the API answers 422 with "convert explicitly".

## D19. One batch per package (owner decision, Checkpoint 2)

`package_count = N` on stock-in creates N batches, so each package keeps its own
expiry and amount left (an opened bag and a sealed bag stay separate). A price for
the whole purchase is split exactly across the N purchase lines: equal cents, with
the remainder on the last line.

## D20. Cost lives only on purchase lines (spec §4.2 choice)

The spec offers two options: proportional cost allocation on batches, or showing
original cost through purchase lineage. We use lineage. `inventory_batches` has
**no** purchase_total/currency columns. Each originally purchased package has exactly
one `purchase_lines` row, and moved or split packages point back with
`origin_batch_id`. Moves and corrections can therefore never create or duplicate
spending.

## D21. Inventory read endpoint and offset paging

`GET H/inventory` returns one row per in-stock product with its packages, which is
what the list screen needs. Household inventories are small, so rows are assembled
in memory and paged with an opaque offset cursor (spec §5 allows a documented
offset). `GET H/batches` pages the same way, in FEFO order.

## D22. Quick updates use `correct` with `remaining_fraction`

"About half left" is `POST …/correct {remaining_fraction: "0.5", reason:
"estimate_update"}`. The fraction is applied to the amount read **under the row
lock**, so a stale client can't overwrite a newer balance with an old one. "Used up"
is a `consume` of all remaining. Neither ever records waste.

## D23. Idempotency: claim with INSERT … ON CONFLICT DO NOTHING

The claim, the work and the stored response share one transaction. A concurrent
duplicate blocks on the unique key until the first commits, then replays its
response, marked with an `Idempotent-Replayed: true` header. If the first rolls back,
the duplicate does the work. Keys are scoped per household, user and operation, and
kept 30 days; `python -m app.cli purge-idempotency` removes older ones and refuses
anything under 30 days. The web client keeps a key in memory for one user action and
reuses it only when retrying after a network error with identical inputs.

## D24. Append-only events enforced by a trigger

A `BEFORE UPDATE OR DELETE` trigger rejects changes to `stock_events` for every role,
including the owner. Revoking privileges from a separate runtime role is still planned
for Checkpoint 7. TRUNCATE is unaffected; it's used only by tests and recovery.

## D25. Database sessions pinned to UTC

`build_engine` sets `timezone=UTC` on every connection, so timestamps leave PostgreSQL
in UTC whatever the server is configured to. Found when the local cluster returned
`+01:00`.

## D26. Generated client: `--default-non-nullable false`

openapi-typescript 7 marks every field that has a default as required, so optional
request flags like `all_remaining` looked mandatory. Generation, and the drift check,
pass `--default-non-nullable false`.

## D27. E2E harness

Playwright 1.66 runs Chromium (desktop) and WebKit (iPhone 13 profile at 375×812)
against `scripts/e2e-api.sh`. That script drops and recreates a `kitchen_e2e` database
on the local cluster, migrates it, bootstraps a synthetic owner, seeds the demo
catalog, and runs uvicorn on 127.0.0.1:8001 behind the Vite proxy on :5174. Tests run
serially on that shared database with unique product names. The keyboard test presses
Option+Tab on WebKit, because Safari skips links on plain Tab by default.

## D28. Leftover reminder badge (owner decision, 2026-12-26)

Due leftover reminders also show as a count badge on the Home navigation item, in both
the bottom nav and the sidebar. The count is part of the accessible name ("Home, 2
reminders due") and the badge is hidden at zero. Still in-app only; push stays later
work.

## D29. Online barcode lookup off by default (owner decision, 2026-12-26)

`PRODUCT_LOOKUP_ENABLED` defaults to false. Open Food Facts expects a User-Agent that
identifies the app and gives a contact, and the owner hasn't chosen one yet. The
adapter is still built and tested with mocks in Checkpoint 3. With lookup off, a scan
resolves only against the household's saved barcodes; otherwise the user types a name,
and the barcode is saved on the confirmed product for next time. Enabling lookup later
needs only the flag plus `PRODUCT_LOOKUP_CONTACT`.

## D30. Common-items list deferred to the end (owner decision, 2026-12-26)

The bundled ~200 common items and their picker move from Checkpoint 3 to Checkpoint 8.
Until then the unknown-barcode fallback is "enter a name". Their contents and slant are
still to be decided.

## D31. Functionality first; phone app and UI polish last (owner decision, 2026-12-26)

The PWA work (manifest, icons, service worker, offline state; A20) moves from
Checkpoint 3 to Checkpoint 8, together with a UI polish pass. Until then screens stay
plain and functional, but keep accessibility basics: labels, keyboard use, text
rather than colour alone, and no horizontal overflow at 375px.

## D32. E2E against the production build, not the dev server

Playwright now serves `vite build` output with `vite preview`, using the same `/api`
proxy. On the dev server, Tailwind's file scanner rebuilt the CSS whenever files under
`frontend/` changed, including Playwright's own outputs during a run. Each hot CSS swap
re-laid out the page, and WebKit clicks then missed ("<html> intercepts pointer
events"), so every WebKit test timed out. The build is also closer to what ships.

## D33. Scan prefill reuses your own last entry

When a scanned product has no package size or usual location, the item is prefilled
from that product's most recent stock-in: its per-package amount, still marked as an
estimate, and its location. A repeat scan is then ready in one step. Nothing is
inferred from external data.

## D34. UPC-E only on the scanner's word

Eight digits are ambiguous: they could be EAN-8 or UPC-E. Codes are expanded as UPC-E
only when the scanner reports that symbology (`format=upc_e`); typed codes are treated
as EAN-8. An expanded UPC-E matches the same product as its UPC-A form.

## D35. Lookup cache and limits

Provider results are cached by GTIN-14: found for 30 days, not-found for 7 days.
Errors and timeouts are never cached, so the next scan retries. Outbound calls are
limited to 30 per minute per household, in memory (single API process, like D11).
Over the limit, a scan reports "unavailable" and the user names the item. GTIN-14 maps
to the provider's code as: a leading 0 is dropped (EAN-13/UPC-A), padded EAN-8 becomes
its 8 digits, and a true GTIN-14 is sent as is.

## D36. Scan sessions: tray on the server, cooldown in the client

The tray lives in `scan_sessions` / `scan_session_items`, so a reload or a dropped
connection loses nothing. The roughly 2-second same-code cooldown is enforced by the
camera component. The server counts every add (scanning a code already in the tray
increments its count, up to 50). Commit is idempotent and all-or-nothing, and a product
named for an unknown barcode gets that barcode at commit. Each product holds one
barcode, so linking a product that already has a different barcode is rejected (409).

## D37. Food-find photos, viewable by anyone signed in (owner request, 2026-12-26)

- **What:** each food find can have up to 4 photos. The form's "More details
  (optional)" section holds Ends, Notes and a photo; photos can also be added or
  removed later from the list.
- **Who sees them:** any **signed-in** user, in any household, can view a photo by
  URL (`GET /api/v1/food-find-images/{id}`). Signed-out requests get 401. IDs are
  random UUIDs. The food find itself (title, place, time, notes) stays private to the
  household; only the image bytes are shared. Only the household can add or delete
  its photos.
- **Processing:** see `app/services/images.py`.
  - The server decodes every upload with Pillow. JPEG, PNG and WebP only (no SVG,
    which can carry script), with decompression bombs refused.
  - It applies the EXIF orientation, shrinks to at most 1600 px and re-encodes as a
    JPEG with **no metadata**, so GPS coordinates in phone photos are removed.
  - The browser also downsizes before upload to save time, but the server doesn't rely
    on that.
- **Storage:** photos live in PostgreSQL (`food_find_images.data`), at most 3 MB each
  after processing, so ordinary database backups include them with no separate file
  store. Revisit if photo volume grows a lot.
- **Limits:**
  - **Upload size:** uploads up to 8 MB, checked by `Content-Length` and by a bounded
    read.
  - **nginx:** accepts up to 9 MB on the upload path only; every other API path keeps
    its 1 MB limit (checked with curl: 3 MB → API 401 on the photo path, nginx 413
    elsewhere).
  - **Page policy:** the CSP allows `blob:` images for the local preview.
  - **Image responses:** these carry `Content-Security-Policy: default-src 'none'`,
    `nosniff` and `no-store`.
- **Testing limit:** jsdom/Vitest can't construct a multipart request from a jsdom
  `File`, so the upload itself is verified in real browsers by E2E (Chromium and
  WebKit).

## D32 (correction). The real cause of the WebKit E2E failures

Headless WebKit on macOS stops delivering **mouse** input while the display is asleep;
keyboard input still works. A bare test page reproduced this, and a `caffeinate -u`
wake signal fixed it immediately. Switching E2E to the production build (D32) is still
worthwhile, but it only appeared to fix the problem because the display happened to be
awake. `make test-e2e` now runs Playwright under `caffeinate -d` on macOS; CI on Linux
isn't affected.

## D38. Inventory filtering and sorting (owner request, 2026-12-26)

- **Filters:** a "Filter results" panel of collapsible sections (Location, Use by,
  Category) with checkboxes. Any of the ticked options within a section, and all
  sections combined. Sections with choices show a count, start open, and offer "Clear
  all". The panel sits beside the list on desktop and behind a "Filters" toggle on
  phones. The API accepts repeatable `location_id` and `category_id` (`expiry` already
  was).
- **Sorting:** a "Sort by" menu button (role=menu, menuitemradio, ✓ on the current
  choice, arrow keys / Home / End / Enter / Escape, focus returns to the button).
  Options: Use soonest, Name A–Z, Name Z–A, Recently added, Most packages. The API sort
  values are `expiry`, `name`, `name_desc`, `recent`, `packages`.
- **State:** filters and sort live in the URL. The checkboxes show a click immediately
  and then defer to the URL, because React Router applies URL updates as a deferred
  transition and a controlled checkbox would otherwise flicker back for a moment.

## D39. Shopping: owner choices (2026-12-26)

The owner chose all four recommended options:

- **Amounts in packages when sized.** Item amounts and "keep at least" thresholds can be
  entered as packages ("2 cartons") when the product has a package size, or in any unit
  of the product's dimension (lb, cup, …). They're stored in the base unit, with
  `display_unit` remembering the choice so it's shown back the same way. If a package
  size is later removed, the amount shows in the base unit.
- **Checkout = ticked items → one review screen.** Ticking only marks an item as in the
  cart and never changes stock (A14). "Check out N items" opens a review of the ticked
  items: product, amount per package, packages, location, best-before, price, and the
  store and date for the trip. Confirming stocks everything in one request.
- **"Bought, don't stock".** A free-text item (no product) can be checked out without
  creating a product or inventory, for non-food purchases. It still records a purchase
  line (with a label instead of a package), so it shows in the trip history and in
  recorded spending. Items linked to a product are always stocked.
- **Thresholds on the product page, plus a Settings list.** Set or change an alert on
  any product's page. Settings lists every alert with inline change, pause and remove.

## D40. Shopping implementation details

- **One default list per household.** It's created with the household, and migration
  0006 creates one for every existing household. The API supports several lists. The UI
  shows the first active list, with a picker when there's more than one.
- **Items:** free text, or linked to a product. A product can be on a list only once
  among open and ticked items (409 `ALREADY_EXISTS` with the existing `item_id`), so
  suggestions never duplicate. Item edits and ticks carry `expected_version`, and a stale
  version returns 409 `STALE_ITEM_VERSION`, a new error code.
  - **Linking a product:** this needs the item's amount to fit the product's dimension,
    or a new amount. 2 lb can't silently become "each".
  - **Removing:** removing an item deletes it, unless it already has purchase history.
    Then it's hidden (status `removed`), never deleted. Bought items can't be edited.
- **Checkout:**
  - **Transaction:** one transaction, one `Idempotency-Key` (A07). Items are locked in
    sorted-ID order and each line's `expected_version` is checked. Any failure rolls
    back everything: packages, events, purchase lines, the receipt, and item progress.
  - **Stocking:** lines reuse `inventory.stock_in` (kind purchase). Each purchase line
    links to the receipt and the shopping item.
  - **Free-text items:** these get resolved at checkout by choosing a product (or
    creating one first in the UI). An item whose amount doesn't fit the chosen product's
    unit is rejected until the item is edited, or unless the line is marked done
    (`mark_complete`). Marking it done links the product, checks the item off and drops
    the amount that can't be compared.
  - **Progress:**
    - Measured stock adds to `purchased_quantity`, capped at the target (spec §4.2).
      Over-buying stocks everything and marks the item bought.
    - Buying less than the target leaves the item open with the remainder, unless "done
      with this item" (`mark_complete`) is ticked.
    - Items with no amount, and unknown-amount purchases, are marked bought.
  - **Limits:** one line per item per checkout (spec §5.2).
- **Suggestions (§7.1):**
  - **Shortfall:** for each product below an enabled threshold (measured stock only),
    suggested = threshold − measured stock − what open and ticked items on active lists
    still need. Only items whose amount is in the product's base unit count toward that.
  - **Rounding:** suggestions round up to whole packages when the threshold is in
    packages.
  - **Item without an amount:** this counts as covering the product.
  - **Unknown amounts:** if the product has packages with unknown amounts, the
    suggestion is marked `confidence: incomplete` and the UI says you may already have
    enough.
  - **No automatic edits:** nothing is ever added to a list without a tap.
- **Dashboard:** a "Running low" section with up to 8 products and a total count. It
  shows "On your list" when the product is already listed.
- **Purchase history:** `GET H/purchases` lists trips (receipts) with their lines and
  the recorded total, labelled as recorded spend, along with how many lines were
  priced. Spending analytics still come in Checkpoint 6.
- **Unit changes:** changing a product's base unit is blocked (409 `CONFLICT`) while it
  has a threshold or open list amounts, because those are stored in the old unit.
- **Ticking feels instant:** the UI updates the list cache optimistically, then rolls
  back on error and refetches either way.

## D41. Shopping trips with receipt photos (owner request, 2026-12-26; planned for Checkpoint 6)

The owner wants shopping trips to be a real feature with a receipt image. It's planned
for Checkpoint 6, next to spending, and isn't built yet. Planned shape:

- **Trips:** each checkout already creates one (`purchase_receipts`). Add a trips page
  and a trip detail: store, date, items, recorded total and how many lines are priced.
  The store and date stay editable afterwards.
- **Receipt photos:** one or more images per trip, added at checkout or later, with view
  and remove. They reuse the food-find image pipeline: re-encoded to JPEG, metadata
  such as GPS stripped, size limits.
- **Default visibility: household members only.** Unlike food-find photos (D37),
  receipts can show card digits, store locations and spending. The owner can change
  this.
- **No reading of receipts.** The spec rules out OCR; prices stay typed in at checkout.
  Reading receipts automatically would belong with the later AI work (§16.1).

## D42. Recipes: owner choices (2026-12-26)

The owner chose all four recommended options:

- **Starter collection = every wishlist entry.** `docs/RECIPE_WISHLIST.md` (42 dishes
  and sauces) is converted by `scripts/wishlist_to_starters.py` into
  `backend/app/data/starter_recipes.json`, which is bundled with the app and read-only.
  - **Contents:** the wishlist's own amounts and methods ("Kitchen's starter
    versions"). Source links are kept as references. Nothing is scraped.
  - **Changing it:** re-run the script after ticking or editing the wishlist; trimming
    to ticked entries is a script change.
  - **Data, not tables:** starters are data, not database rows (the spec's
    `starter_recipes` table), because they're versioned with the code and never edited.
- **Snacks are short recipes** tagged `snack`, with steps. They sort first in "Make
  something now", as do `quick` tags and recipes of 20 minutes or less.
- **Sub-recipes: link now, buy-or-make later.**
  - **Links:** an ingredient can link to another of your recipes ("or make it:
    Habanero sauce"). Starter ingredients link to other starters, and copying keeps the
    link when you already have a copy of the linked one.
  - **Later:** the full "short 3 tbsp: buy it, or make it from stock" flow is later
    work.
- **Starter ingredients match your products by name, automatically.** Matching ignores
  case and simple plurals and tries shorter tails ("light soy sauce" → "soy sauce").
  It also drops counting words ("garlic cloves" → "garlic"). Copying a starter shows
  every match for you to confirm or change.

## D43. Recipe rules chosen while implementing

- **Unmatched starter ingredients count as missing**, so "Make something now" doesn't
  list starters you can't make. Basics are the exception: salt, pepper, black pepper,
  water, oil, neutral oil. Free text in *your* recipes never blocks (spec §3.5).
- **Can make now needs at least one linked ingredient.** Recipes with nothing linked
  are listed as "No ingredients linked to stock".
- **Amounts are stored as written** (quantity plus input unit) and converted to a
  product's base unit only within one dimension at preview time. "1 yellow onion" for a
  product tracked in grams is *incompatible*: shown, never converted or deducted. That
  follows from "no density guessing".
- **Feasibility:**
  - **Measured stock:** an ingredient counts if active measured packages that aren't
    past their date cover it. Estimated amounts count.
  - **Unknown amounts:** if unknown-amount packages exist instead, the ingredient makes
    the recipe "probably" makeable.
  - **Repeated products:** requirements for the same product are added up first.
- **Preview allocation:**
  - **Order:** packages are allocated first-expiring-first (`fefo_key`) across
    ingredients in recipe order, so repeated products never double-spend a package.
  - **Past-date packages:** used only after you tick them; the same acknowledgement is
    required again when cooking.
  - **Unknown-amount packages:** listed, never deducted.
- **"Check the amounts that matter":** shown for linked, measurable ingredients whose
  stock is estimated or includes unknown amounts, when the stock is within 25% of what
  the recipe needs, or less. Other ingredients aren't asked about. It's advice, so it
  doesn't block cooking.
- **Complete vs partial cooks:**
  - **Complete:** every mandatory linked, measurable ingredient is fully deducted.
    Anything else is a partial cook, which needs an explicit acknowledgement.
  - **Recorded either way:** both modes record what wasn't deducted (free text, no
    amount, incomparable unit, shortfall) in the cook snapshot and show it in the
    post-cook review.
- **Cooking:**
  - **Concurrency:** one transaction with an idempotency key. The recipe row is held
    with a shared lock (so it can't be edited mid-cook), and packages are locked in ID
    order.
  - **Checks:** versions are checked (409 STALE_RECIPE_VERSION / STALE_BATCH_VERSION)
    and amounts rechecked under the lock (409 INSUFFICIENT_STOCK). A request can't take
    more than the recipe needs (422).
  - **Records:** consume events carry `recipe_cook_id`.
- **Locked reads always refresh the row** (`populate_existing`), so a lock never works
  from a copy loaded earlier in the same request.
- **Ingredient edits replace the whole list** and bump the recipe version, so an old
  preview can't be cooked.
- **Use something up:** your expiring packages and due leftovers are pre-picked, and
  you can add any product. Results are ranked by how many picked items a recipe uses,
  then tier, then the earliest expiry among them.
- **Unlocks:** for each "almost" recipe, the one missing item (a product, or a
  starter's unmatched label) is counted; the top 5 are shown with an explicit "Add to
  list".
- **Copying the same starter twice** returns 409 ALREADY_EXISTS with your copy's ID. A
  starter you've copied no longer appears separately in suggestions.

## D44. Layout (owner request, 2026-12-26)

- **Filters on the right:** the inventory "Filter results" panel sits to the right of
  the list on wide screens. On phones it still opens above the list.
- **Full width:** the shell no longer centres the page at 72rem. The toolbar, sidebar
  and content use the full window width, with the sidebar against the left edge.

## D45. Cuisine, flavors and the planned flavor map (owner request, 2026-12-26)

The owner asked, through the "btw" side session, for recipes to carry a cuisine and
flavor words, and for a "flavor map" to be recorded as a planned feature.

- **Data (built now):**
  - **New fields:** recipes have a nullable `cuisine` (free text, up to 40 characters)
    and `flavors` (up to 12 lower-case words such as charred, citrusy, smoky,
    sweet-savory), separate from `tags`. Tags stay for meal type and use (snack,
    breakfast, quick).
  - **Migration:** this is a new migration **0008**, because 0007 was already applied to
    the owner's database and committed. The side session suggested folding it into
    0007; editing an applied migration would leave that database out of step with the
    code.
- **Starters:**
  - **Cuisines:** the wishlist sections give the cuisine: Mexican, Chinese, Japanese,
    Korean BBQ, Indian, Pantry and Sauces.
  - **Flavors:** these come from each dish's tagline using a fixed vocabulary.
    "savory-sweet" becomes sweet-savory, "sweet heat" becomes sweet and spicy, and
    "black pepper" becomes peppery.
  - **Gaps:** taglines that only list ingredients (several sauces) give no flavors.
  - **Copies:** copying a starter keeps both fields.
- **Suggestions:**
  - **Filters:** `GET H/recipe-suggestions` accepts `q` (a craving: every word must
    appear in the title, cuisine, flavors, tags or an ingredient, plurals ignored) and
    a repeatable `flavor` filter (any of).
  - **Ranking:** matches fill `ranked`, by feasibility tier, then quick, then your
    recipes before starters. Recipes with nothing linked to stock come last.
  - **Fields:** every suggested recipe now carries `cuisine` and `flavors`.
- **Planned flavor map (not built in the app yet):**
  - **Map:** a pan-and-zoom map with a craving search ("What sounds good?"). It goes
    from a flavor hub to cuisine branches to dish nodes marked ✓ can make now or
    + missing one ingredient (from the feasibility tiers).
  - **Trails:** "Follow <flavor> → <dish in another cuisine>" trails (the §16.4
    pairings idea) and saved trails.
  - **Layout and access:** it needs automatic layout for any number of recipes, and an
    equivalent list view for accessibility (A19).
  - **Timing:** the data ships with Checkpoint 5. The map UI comes after Checkpoint 5
    or with the Checkpoint 8 UI work.
  - **Prototype:** the owner's prototype (demo data only, outside the repo) is
    `~/Documents/Codex/2026-12-26/in-the-cesium-kitchen-directory-i/outputs/flavor-map.html`.
    The side session is building a demo-only version in `frontend/src/features/flavorMap/`.

## D46. MVP scope after Checkpoint 5 (owner decision, 2026-12-26)

- **Checkpoint 6** is shopping trips with receipt photos only (D41).
- **Analytics** move after the MVP: spending and coverage, waste and consumption, date
  ranges and charts (A17).
- **Next after 6:** the UI polish pass, ahead of the phone app and deployment.

## D47. Shopping trips and receipt photos

- **Photo access:** receipt photos are household-only (unlike food-find photos, D37),
  served under the household path.
- **Photo limits:** at most 6 per trip, kept at up to 2400 px so small print stays
  legible.
- **Dates:** changing a trip's date moves its purchase lines too, so later spending
  figures use the trip's date (spec §7.2). Future dates are refused.
- **Photo at checkout:** a receipt photo can be picked at checkout. If its upload fails,
  the checkout still stands and the trip page asks for the photo again.
