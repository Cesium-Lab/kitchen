# Cesium Kitchen — Implementation Specification

**Version:** 1.2 · 2026-12-26 (adds owner preferences from `docs/MORE_IDEAS.md`; see §18)  
**Audience:** Claude Code / implementation agent  
**Status:** Replacement implementation (Kitchen v2) in the existing KitchenInventory repository; no other Cesium repository or Heart configuration assumed  
**Product:** Independently deployable, mobile-first kitchen inventory and planning PWA

---

## 0. Instructions to the implementation agent

Build a working application, not a collection of mockups. Follow the checkpoints in §15 in order. At each checkpoint, run the specified tests, report actual results, list changed files, and record unresolved issues in `docs/IMPLEMENTATION_STATUS.md`. Do not describe unrun tests as passing. Keep the application runnable after each checkpoint and commit a coherent increment if Git is available.

1. Use the existing KitchenInventory checkout as the target (see §0.1). Inspect the working tree and baseline first. Replace obsolete project code freely; do not overwrite unrelated files, uncommitted user work, or modify other repositories.
2. Treat this document as the source of truth. Where it leaves room for decisions, choose a simple, maintainable implementation; record important deviations in `docs/DECISIONS.md`.
3. Build and test locally with synthetic food data. Never use real household data, credentials, or infrastructure without authorization.
4. Work from the local KitchenInventory checkout supplied by the owner. Do not require access to other Cesium repos, remote GitHub organization administration, proprietary APIs, or paid AI services for local development or acceptance tests.
5. Use stable mutually compatible dependency versions and commit lockfiles. Consult actual upstream documentation for version-specific APIs, browser support, and deployment instructions rather than inventing interfaces.
6. Do not deploy to a real server, expose ports publicly, create external accounts, push repositories, or provision paid resources unless the owner explicitly authorizes it. Produce deployment artifacts and instructions.
7. MVP first. Do not start machine learning, computer vision, hardware or distributed services until core inventory and backup/restore are proven.

### Definition of done

A user can run the stack locally from a documented clean checkout; sign in; scan or manually add groceries; track lots, amounts, locations, expiry dates and use/waste; create a shopping list and convert purchases into inventory; save recipes and record cooking; and see meaningful inventory and spending summaries. The app works on a phone, supports installation, has a safe persistent data model, and ships with tested migrations, test coverage, security configuration, an app launcher integration contract and a Heart deployment runbook.

Delivery is source code, not just a hosted preview.

## 0.1 Existing repository: rewrite policy

**Existing project:** [Cesium-Lab/KitchenInventory](https://github.com/Cesium-Lab/KitchenInventory/tree/main), reviewed at main commit `c36618c` (September 25, 2026). The old project is an experimental Python prototype, not a required architecture. The owner explicitly allows substantial changes and does not need much of the original preserved.

### Direction: replacement rather than incremental compatibility

- Work in the existing repository, not a duplicate app repo. Prefer a clean v2 implementation over adapting obsolete abstractions.
- Do not maintain the old Python API, file formats, directory layout, socket protocol, CLI, dependencies, or behavior unless they demonstrably help the new app. No legacy compatibility shim or mandatory import/migration layer.
- Git history is sufficient for retaining old tracked prototype code. Do not spend time moving old scripts into a legacy directory or preserving their interfaces. Remove obsolete tracked code from the rewrite branch when appropriate.
- Before altering files, inspect `git status`, branch, current commit and relevant config. Preserve unrelated/uncommitted user work and distinguish old sample data from actual user data. Do not erase real user data or secrets; if there are any, keep them safely separate and ask only if their disposition materially matters. No requirement to import them into v2 by default.
- Suggested local workflow: mark the existing baseline with `v0.1-prototype` if the name is available and create `v2-rewrite` from the verified baseline. Keep the remote repository name and default branch unchanged until the owner chooses to rename/merge; no remote push, rename, force-push or history rewrite without explicit authorization.
- A short audit is enough: inspect source structure, tests and data formats; record what (if anything) is worth reusing in `docs/DECISIONS.md`. Do not turn the legacy audit into a lengthy refactor project or block a clean implementation on old failing tests.

### Observed legacy structure and recommended handling

| Legacy file / folder | Recommended disposition |
|---|---|
| `KitchenInventory/core/Items.py` | Replace with products, batches and measured/unknown quantity model. Old Item derives mass/volume from density and defaults to 1 g/mL; do not perpetuate this assumption. |
| `KitchenInventory/core/Kitchen.py` | Replace the Pandas DataFrame + object list and CSV inventory persistence with PostgreSQL; replace RecipeBook serialization. The old recipe parser contains an explicit broken-state comment and breakpoint. |
| `KitchenInventory/core/Recipe.py` | Reimplement typed recipe ingredients, servings and instructions; prior serving scaling is a useful concept, not required code. |
| `KitchenInventory/core/pint_helpers.py` | Optional reference for dimensionality checks. Pint is optional; use only if it adds value and enforce explicit compatible-unit conversion. |
| `KitchenInventory/core/category_database.py` | Optional source of candidate food categories, densities and tools; verify contents before reuse. No dependency on old hardcoded food vocabulary. |
| `KitchenInventory/server/` | Replace with FastAPI and HTTP authorization. Do not recreate the README's bespoke socket handshake or exclusive inventory control protocol. |
| `recipe_books/`, `Locations/`, `examples/` | Review for user-authored data vs demo fixtures. Import useful data only if desired; no compatibility requirement. |
| `test/`, root scripts / YAML / dependencies | New acceptance tests take precedence. Delete or replace obsolete fixtures, playgrounds, and dependency manifests in the rewrite branch. |
| `README.md`, `todo.md` | Replace active documentation; mine for ideas only if useful. |

This is based on the repository README, directory tree and the inspected Items, Kitchen, Recipe and Pint helper source files. It is not an exhaustive code audit or an executed test of the old project. Confirm the local checkout before implementing.

### Old ideas worth considering (not required to preserve)

The original README envisioned kitchen tool inventory, recipe collections, a recipe/calendar projection system and density-aware measurements. Carry these forward as product ideas when helpful, implemented using the new architecture, not necessarily the old code. See §16.4 for optional future work.

## 1. Product intent

### 1.1 Why it exists

Kitchen is part of Colin's personal Cesium ecosystem. Its practical job is to answer:

- What food do I actually have, and where is it?
- What should I use first?
- What groceries do I need to buy?
- What meals can I make with what's already available?
- How much food am I throwing away or spending?
- How can I keep track without turning normal eating into data entry?

It should be useful even with incomplete and approximate inventory.

**How the owner actually uses it.** The owner often gets free food on campus and does not cook every day. Typical reasons to open Kitchen are: finding a snack, using up an ingredient or leftovers, meal prep, and planning a dinner party. Design the home screen and flows around those moments rather than around stock administration:

- **Make something now:** quick snacks and meals that are probably makeable with what is on hand.
- **Use something up:** start from leftovers or ingredients the user picks, and show what can be made with them.
- Quantities are mostly rough estimates entered at purchase time. Precision is asked for only when it matters, such as checking the key amounts before cooking.

### 1.2 Boundaries

- Standalone app in the existing `Cesium-Lab/KitchenInventory` repo, with `kitchen` as the preferred eventual repo name; independent release lifecycle and storage.
- Heart is infrastructure, not a dependency required for development.
- Kitchen owns its business data. Future shared services interact through versioned contracts.
- Initially one household, potentially multiple members. Design authorization around households from day one; no elaborate multi-tenant administration console.
- Kitchen is not a calorie restriction, weight-loss, medical, food-safety certification or full nutrition tracking app.
- Expiry reminders are planning aids, not guarantees that food is safe before or unsafe after a date.
- No social feed, advertisements, payment system, multi-store ordering or external recipe scraping in MVP.
- No Kubernetes, message broker, microservices, distributed transactions, native iOS/Android build or separate SPA per feature.

### 1.3 Scope

| Capability | MVP release | Later / optional |
|---|---|---|
| Inventory | Products, batches (packages), expiry, storage, quantity, estimated vs exact amounts, one combined row per product, audit trail | Smart reconciliation, lot photos |
| Entry | Manual entry, continuous batch barcode scanning with end-of-batch review, external product lookup, common-items fallback list, reusable recent products | Receipt OCR, photo recognition |
| Shopping | Manual list, low-stock suggestions, purchase flow | Price comparisons, recurring suggestions |
| Recipes | User-authored recipes plus a small bundled starter collection, ingredient mapping, servings, feasibility, "Make something now", "Use something up", "unlock" suggestions, cooking deducts stock with a quick post-cook review | Recipe import, meal planning optimizer, pairings and techniques |
| Quick capture | Leftovers quick add with optional in-app reminder; campus food finds (name, time, location) | Push reminders, shared/campus feeds |
| Analytics | Stock, expiry, measured waste, recorded spending, coverage labels | Forecasts, time series models, nutrition integrations |
| PWA | Installable, responsive, online-first, offline fallback | Persistent offline mutation queue, push |
| Platform | Shared visual toolbar contract, launcher, Heart links, auth-ready deployment | Shared UI package, shared search/notifications |
| Hardware | None required | ESP32 scale, MQTT, temperature sensing, NFC |

### 1.4 UX success targets

- Opening the app hungry: the home screen shows "Make something now" and "Use something up" directly, with no extra navigation.
- Grocery intake: scan a whole bag of groceries without closing the camera, then confirm everything once on a single review screen.
- Recent product or barcode entry: aim for under five seconds after selecting quantity (excluding external lookup latency).
- Quantity updates (used up, about half left, custom amount) take one or two taps; estimates are fine.
- Capturing a leftover or a campus food find takes under 15 seconds.
- Consume common quantities in one or two taps after opening a batch.
- Unknown expiry and unmeasured quantities must be valid, visible states.
- Shopping completion should reuse the same stock-in transaction path as manual entry.
- Core workflows do not need AI, internet product metadata, or a camera.
- Avoid mandatory precision: no forced weighing of normal groceries.
- Accessible to keyboard, screen readers, and touch; no reliance on color alone.

## 2. Architecture

Use a modular monolith: one frontend, one API, one database, one production entrypoint. Feature boundaries are code modules rather than independently deployed services.

```mermaid
flowchart TD
  Phone[Phone / installed PWA] --> Edge[HTTPS reverse proxy]
  Desktop[Desktop browser] --> Edge
  Heart[Heart app catalog] -. optional metadata .-> Web
  Edge --> Web[React static assets + same-origin API proxy]
  Web --> API[FastAPI modular monolith]
  API --> DB[(PostgreSQL)]
  API --> OFF[Open Food Facts optional API]
  API --> IdP[OIDC identity provider]
  DB --> Backup[Encrypted backup storage]
```

### 2.1 Stack

| Layer | Choice |
|---|---|
| Frontend | React, TypeScript strict mode, Vite, React Router |
| Styling | Tailwind CSS; accessible component primitives, optional shadcn/ui components |
| Data fetching | TanStack Query; server state authoritative |
| Forms | Typed validation, e.g. React Hook Form + Zod |
| PWA | Web app manifest, service worker (Vite PWA/Workbox or equivalent) |
| Scanner | ZXing-compatible browser scanning library; manual input fallback |
| Backend | Python 3.12+, FastAPI, Pydantic v2 |
| Database access | SQLAlchemy 2.x (sync sessions + sync DB-bound handlers initially), psycopg, PostgreSQL |
| Migrations | Alembic (initial migration plus incremental revisions) |
| API | JSON REST under /api/v1; OpenAPI-generated frontend types |
| Testing | Pytest against real PostgreSQL; Vitest + Testing Library; Playwright |
| Infrastructure | Docker Compose v2, reverse proxy (Caddy on Heart), Tailscale optional |
| Formatting | Ruff, TypeScript typecheck, ESLint, Prettier |
| CI | GitHub Actions-compatible workflows; reproducible local verification commands |

Prefer one language/toolchain per layer. Do not introduce Redis just for caching or background tasks. Add an optional scheduled job as a separate command from the same application image if needed.

### 2.2 Repository layout

```text
kitchen/
  README.md
  AGENTS.md
  .env.example
  .gitignore
  .dockerignore
  compose.yaml
  compose.prod.yaml
  Makefile
  backend/
    pyproject.toml
    uv.lock                 # or documented equivalent
    Dockerfile
    alembic.ini
    migrations/
    app/
      main.py
      config.py
      db.py
      errors.py
      auth/
      api/v1/
      models/
      schemas/
      services/
        inventory.py
        shopping.py
        recipes.py
        analytics.py
        units.py
      integrations/
        product_lookup.py
        cesium_catalog.py
      cli/
    tests/
      unit/
      integration/
  frontend/
    package.json
    package-lock.json
    Dockerfile
    src/
      app/
      api/
      platform/
        AppShell.tsx
        Toolbar.tsx
        AppLauncher.tsx
        catalog.ts
      features/
        auth/
        dashboard/
        inventory/
        scanner/
        shopping/
        recipes/
        analytics/
        settings/
      components/
      styles/
    public/
    tests/
  deploy/
    Caddyfile.example
    heart/
      compose.example.yaml
      app-registration.example.json
    scripts/
      backup.sh
      restore.sh
  docs/
    ARCHITECTURE.md
    API.md
    DATA_MODEL.md
    HEART_DEPLOYMENT.md
    SECURITY.md
    BACKUP_RESTORE.md
    DECISIONS.md
    IMPLEMENTATION_STATUS.md
  .github/workflows/ci.yml
```

Use generated API client types in frontend; do not manually maintain a second inconsistent model. Generated code must be reproducible from a committed OpenAPI snapshot or local API schema.

### 2.3 Runtime boundaries

- UI requests same-origin `/api/v1/*`; local development uses Vite proxy, production static web container proxies API. Avoid production cross-origin API calls.
- API uses transactions and domain service functions for all stock mutations. Route handlers orchestrate authentication, validation and response shaping.
- No database access from the frontend.
- API remains usable without external product catalog or Heart.
- Store timestamps UTC (tz-aware); expiry dates are calendar dates calculated against household IANA timezone.
- Use consistent JSON serialization, snake_case field names, UUID identifiers and ISO-8601 dates.
- Use numeric decimal strings for quantities and currency in API contracts to prevent floating-point ambiguity; frontend formats them for display.

## 3. Interface design

### 3.1 App shell

Top bar: Cesium mark linking to configured Heart URL, Kitchen app name, app launcher button, user/settings menu. Shared toolbar lives in `frontend/src/platform`, independent of feature modules. Use a distinctive, simple visual design: muted neutral surfaces, restrained green accent, clear information hierarchy; no decorative badges or redundant headings.

Mobile: persistent bottom navigation (Home, Inventory, Shopping, Recipes, Insights). Quick Add accessible from dashboard and inventory; avoid obscuring screen content and respect safe areas. Desktop: sidebar or horizontal navigation using the same routes and shell. Forms use dialogs or sheets when appropriate; long forms have their own route.

Use system fonts or bundled fonts, consistent spacing, dark/light/system theme, focus rings, labeled inputs and icons, minimum comfortable touch targets around 44 CSS pixels. Honor reduced motion. Show loading states, useful empty states, actionable recoverable errors, and confirmation/undo or preview where appropriate.

### 3.2 Routes and behaviors

| Route | Essential UI / actions |
|---|---|
| /login | Local or SSO sign-in, clear errors |
| / | Two primary menus first: **Make something now** (quick snacks and meals probably makeable from current stock) and **Use something up** (pick leftovers or ingredients, see what uses them). Below them: expiring soon, due leftover reminders, upcoming food finds, low stock, and quick scan/add/leftover/food-find actions |
| /inventory | One row per product with combined quantity across packages (e.g. "about 1½ boxes · 2 packages"). Search, category/location filters, expiry sorting; expand a row to see each package with its own remaining amount and expiry |
| /inventory/new | Scan or name input, quantity, unit, date, location, price (optional), save |
| /inventory/scan | Continuous batch scanning session: the camera stays open, each scan joins a tray, then one review screen confirms products, quantities, dates and locations before anything is stocked |
| /inventory/products/:id | Product summary, each package (batch), stock-in, consume, discard, move, correction and activity history |
| /leftovers/new | Quick leftover capture: name (or the recipe it came from), rough amount, location, optional "remind me" date |
| /food-finds | Campus food opportunities: quick capture of name, time and location; list of upcoming and recent finds |
| /shopping | Active list, add free-text or product, check items, purchase flow with editable details, low-stock suggestions |
| /recipes | Search, available vs missing ingredients, save/edit recipe, servings selector |
| /recipes/:id | Ingredients, instructions, scale servings, availability, preview and confirm cook |
| /insights | Selected date range, recorded purchase cost, waste by unit/category, known-price coverage |
| /settings | Household timezone, categories/locations, thresholds, profile, theme, catalog availability |

Use persistent filters via URL query parameters where useful. Never hide destructive actions behind ambiguous gestures.

### 3.3 Inventory actions

- Add flow supports new product or existing product, optional barcode and brand.
- **One row per product, packages underneath.** Each batch is one package with its own optional expiry and remaining amount. The product row shows the combined amount across active packages. When a product has an explicit package size (`products.package_quantity`, entered by the user, never guessed), the row also shows the amount in packages, rounded to the nearest quarter and labelled approximate: an opened half box expiring in May plus an unopened box expiring in December shows "about 1½ boxes · 2 packages". A new scan adds another package to the same row with its own date. Recipe matching uses the combined amount. When choosing what to use, the package that expires first is suggested (FEFO, §3.4).
- **Estimates are normal.** Measured batches carry `quantity_estimated` (default true for quick entry, false when the user weighed or counted exactly). Estimated amounts display with "about" and are summed like any measured amount, but recipe preview asks the user to confirm them when they matter (§3.4). Unknown quantity (§4.1) remains available for "I have some, no idea how much".
- **Quick quantity updates:** "used up", "about half left", "about a quarter left" and a custom amount, each one or two taps from the product row or package. A quick update records a `correct` event with reason `estimate_update`, or `consume` when the user says they used it; it never counts as waste.
- Quick consume: preset 1 unit, half remaining, all remaining, custom quantity (only valid units). Unknown quantities allow "mark used up" without pretending to measure consumption.
- Discard requires an optional reason, e.g. spoiled, expired, other; report as waste not consumption.
- Move entire or partial batch between locations without altering total stock.
- Correction records reason and adjustment; distinguish from use/waste.
- Display zero stock as historical, not current; product remains reusable.
- Expiry sorting: past date, due today, within 3/7 days, later, unknown. Defaults configurable. Label days relative to household local date; don't silently substitute today's date for unknown expiry.
- Expiry alerts are informational; no automatic disposal or inferred safety status.
- For potentially stale batch data, handle conflict and ask user to review instead of replacing current state.

### 3.4 Shopping and recipes

- Checking a shopping row is not the same as adding stock. Checkout explicitly lets the user review actual quantities, products, storage, prices and expiries.
- Support generic shopping names without a linked product. Require resolve/create product when adding to stock.
- Partial purchase leaves remaining quantity; avoid double-add on retry.
- Recipes are user-authored; ingredient name may be free text or explicitly mapped to a product. Availability shows exact matched amounts and unmapped/unknown amounts separately.
- Scale ingredient quantities by servings / base_servings. Use compatible units only. Never assume ingredient density or convert grams to count without explicit product conversion.
- Cooking preview shows selected batches and missing quantities. Confirm either complete cook (all required measured ingredients) or explicit partial inventory recording; label partial records accurately. No implicit deduction for unmapped items.
- Choose earliest known expiry first (FEFO), then oldest acquisition, then stable ID; allow override. Never automatically use past-date lots in a plan without the user explicitly selecting them. Unknown-date lots are visible.
- The app does not infer consumption from merely viewing a recipe or scheduling a meal.
- **Before cooking, check the amounts that matter.** Preview lists the mapped ingredients whose stock is estimated or unknown and whose amount is close to the requirement (within 25% above it, or not clearly sufficient). It prompts the user to confirm or adjust just those, using the same quick update controls. Other ingredients are not asked about.
- **After cooking, a quick review.** After a cook is recorded, show each affected product's packages with "used up" and "update what's left" shortcuts, and an option to save the result as a leftover. Skipping the review is fine.

### 3.5 Recipe discovery

Treat ingredients as a map of possible dishes to experiment with.

- **Feasibility tiers** for the current household stock, at the selected servings: *can make now* (every mandatory mapped ingredient covered; estimated amounts count, unknown amounts count as "probably"); *almost* (missing exactly one mandatory ingredient); *needs more*. Unmapped ingredients are listed separately and never block a tier.
- **Make something now:** can-make-now recipes first, quick ones (tagged `snack` or with a short total time) ahead of longer meals; then *almost* recipes with the one missing item named.
- **Use something up:** the user picks one or more products or leftovers (expiring-soon items are pre-suggested). Show recipes that use the most of the picked items, ranked by how many picked items they use, then by feasibility tier, then by the earliest expiry among them.
- **Unlock suggestions:** for each product the household does not have enough of, count how many *almost* recipes it would move to *can make now*, and show the top few ("Buy eggs → unlocks 4 recipes"). Offer to add it to the shopping list; never auto-add.
- **Recipe sources:** the user's saved recipes plus a small bundled **starter collection** (recipes written for this project or with a compatible license and attribution; no scraping). Starter recipes are read-only templates that can be copied into the household's own collection. *Open decision for the owner:* which starter recipes to include, and how snack ideas are presented (as short recipes, or as a lighter "snack idea" card with no steps). Until decided, ship a placeholder set of about 10 original recipes, including several snacks.
- Pairings and techniques are later work (§16.4).

### 3.6 Leftovers and campus food (quick capture)

- **Leftovers** are ordinary inventory. Quick add creates (or reuses) a product with `products.kind = leftover` and stocks one estimated batch in a chosen location. It is reachable from the home screen and from the post-cook review, where the name defaults to the recipe title and `recipe_cook_id` is linked. Leftovers show up in "Use something up", expiry sorting and waste reporting like any other food.
- **Optional reminder per leftover:** a calendar date (`inventory_batches.remind_on`), offered as one tap with sensible presets (tomorrow, in 3 days). In the MVP, reminders are **in-app only**: due reminders appear on the home screen, and their count shows as a badge on the Home navigation item (bottom nav and sidebar; text label such as "Home, 2 reminders due" for screen readers, not colour alone; hidden at zero). They are cleared by using, discarding or snoozing the leftover. Push or Heart notifications are later work (§16.1). A reminder is a planning aid, not a food-safety statement (§1.2).
- **Campus food finds:** a separate lightweight list (not inventory) for free-food opportunities, with name/title, start time (optional end time), location text and optional notes. Capture is a single short form; the home screen shows finds happening now or later today. Finds can be marked attended or dismissed, are archived after their time passes, and never create stock unless the user explicitly adds something.

## 4. Persistence model

### 4.1 Core invariants

PostgreSQL is the source of truth. Store canonical measured quantities per product in one base unit. Initial units: `each`, `g`, `ml`; accept display inputs kg, mg, L through exact fixed conversion; cups/tbsp/tsp only if a known, explicit volume convention is chosen and documented. Count/weight/volume are separate dimensions. Product-specific conversions are future/optional, never guessed. A product's `package_quantity` (§3.3) is not a dimension conversion: it is a user-entered package size in the product's own base unit, used to display amounts as approximate packages ("about 1½ boxes") and to prefill stock-in. Stored quantities stay in the base unit.

For unknown quantities, use `quantity_mode = unknown` and null quantity, not fake zero or one. Unknown batches can be active or closed, and may be moved in full or closed with a reason; no partial subtraction or splitting. Analytics explicitly exclude unknown amounts from sums.

Use `NUMERIC(18,6)` for quantities, `NUMERIC(14,2)` for monetary values, validate supported decimal precision before persistence. A batch is active if status active and measured quantity > 0 or unknown. Depletion uses explicit domain status. Restrict unit changes for products with inventory history; provide a future explicit migration operation rather than relabel historic units.

Batch balances are materialized current state updated atomically with append-only stock events. No direct balance edit from route handlers. Use foreign keys, bounded input lengths, unique constraints and row locks; verify household ownership for every referenced record, including nested recipe ingredients. Prefer composite household foreign keys for household-scoped relationships, with unique (household_id,id) parent keys, to enforce cross-tenant integrity at DB level.

### 4.2 Schema specification

All IDs below UUID primary keys unless otherwise noted. Household-scoped tables include `household_id NOT NULL`, timestamps `created_at timestamptz NOT NULL` and `updated_at` on mutable tables. Index foreign keys and hot query paths; use soft archival/status for referenced product/location/recipe entities. Do not cascade-delete inventory history.

| Table | Fields and constraints |
|---|---|
| users | id, external_subject nullable, issuer nullable (unique pair when set), login_email normalized unique for local identity, password_hash nullable for SSO, display_name, active boolean, created_at |
| households | id, name, timezone IANA, currency ISO 4217 (default USD), expiry_warning_days default 7, created_at |
| household_members | household_id, user_id, role owner/member, joined_at, composite PK; application ensures at least one owner |
| sessions | id, user_id, token_hash unique, created_at, expires_at, last_seen_at, revoked_at; never store raw cookie token |
| categories | id, household_id, name, archived_at; unique normalized name per household |
| locations | id, household_id, name, kind fridge/freezer/pantry/counter/other, archived_at; unique normalized name per household |
| products | id, household_id, name, brand nullable, barcode nullable (text, preserve leading zeroes), category_id nullable, base_unit each/g/ml, default_location_id nullable, notes nullable, archived_at, source manual/open_food_facts, source_ref nullable; unique non-null normalized barcode per household, including archived records (allow restoring) |
| inventory_batches | id, household_id, product_id, location_id, quantity_mode measured/unknown, quantity_remaining nullable, quantity_estimated boolean (measured only; default true for quick entry), status active/depleted/discarded/closed, purchased_at nullable, expires_on nullable (DATE), opened_at nullable, remind_on nullable (DATE; leftovers), recipe_cook_id nullable (leftover origin), purchase_total nullable, purchase_currency nullable, version integer default 1, notes nullable; known active quantity > 0; known closed quantity = 0; unknown quantity null; total and currency paired |
| stock_events | id, household_id, batch_id, product_id, event_type stock_in/consume/waste/correct/move_in/move_out/unknown_close, delta nullable, unit nullable, previous_quantity nullable, resulting_quantity nullable, actor_user_id, reason nullable, related_event_group UUID nullable, recipe_cook_id nullable, occurred_at timestamptz, created_at; append only; quantity/delta null for unknown activity |
| stock_thresholds | id, household_id, product_id unique per household, min_quantity strictly positive in canonical unit, enabled boolean |
| shopping_lists | id, household_id, name, status active/archived, created_by |
| shopping_items | id, household_id, list_id, product_id nullable, label, target_quantity nullable, unit nullable, purchased_quantity nullable, status open/checked/purchased, notes, version; known quantity > 0; purchased amounts bounded by target; over-purchase is permitted only with explicit stock-in and target capped |
| purchase_receipts | id, household_id, merchant nullable, occurred_at, actor_user_id; optional reference for grouping checkout operations (not OCR) |
| purchase_lines | id, household_id, receipt_id nullable, batch_id, shopping_item_id nullable, occurred_at timestamptz NOT NULL, quantity nullable, unit nullable, recorded_total nullable, currency nullable; one source line per initial purchase batch; not copied on moves |
| recipes | id, household_id, title, description nullable, base_servings > 0, instructions text, archived_at, version |
| recipe_ingredients | id, household_id, recipe_id, product_id nullable, label, quantity nullable and > 0 when set, unit nullable, optional boolean, sort_order; null quantity means unmeasured |
| recipe_cooks | id, household_id, recipe_id, recipe_version, servings > 0, mode complete/partial, actor_user_id, cooked_at, snapshot JSONB (ingredient requirements and selected allocations) |
| idempotency_records | household_id, actor_user_id, operation, key, request_hash, response_status, response_json JSONB, created_at, composite PK (household_id,actor_user_id,operation,key) |
| product_lookup_cache | normalized_barcode PK, source, minimal normalized metadata JSONB, status, fetched_at, expires_at; public metadata only, no user data |
| products (additions) | kind ingredient/leftover (default ingredient); package_quantity nullable, > 0, in the product's base unit; package_label nullable (e.g. "box", "carton"), display only. A package size is always entered or confirmed by the user, never inferred |
| common_items | Bundled, read-only reference list (about 200 generic items, e.g. "Bananas", "Cornstarch"), shipped as versioned seed data, not household data: id, name, base_unit, default category name, default location kind, typical package_quantity/label nullable, search aliases. Choosing one creates or reuses a household product; the household product owns its barcode |
| starter_recipes | Bundled, read-only recipe templates (same shape as recipes and ingredients, with common-item references instead of product IDs, plus a license/attribution field). Copied into `recipes` on request |
| recipes (additions) | tags text[] (e.g. snack, breakfast, meal-prep, party), total_minutes nullable, source manual/starter, source_ref nullable; cuisine nullable and flavors text[] (owner request, D45) |
| food_finds | id, household_id, title, location_text, starts_at timestamptz, ends_at nullable, notes nullable, status upcoming/attended/dismissed, created_by, created_at, archived_at |
| scan_sessions | id, household_id, actor_user_id, status open/committed/abandoned, created_at, committed_at; scan_session_items: id, session_id, household_id, raw_code, normalized_barcode nullable, resolved_product_id nullable, candidate JSONB (lookup/common-item suggestion), quantity, unit, quantity_estimated, expires_on, location_id, count, sort_order. Nothing reaches inventory until commit, which uses the normal stock-in path in one transaction with an idempotency key |

Purchase cost belongs to original purchase line; moving/splitting batches must never create spending events. If purchase_total is maintained on batches for display, allocate cost proportionally on measured splits and preserve exact sum (round remainder into residual lot), or display original cost through purchase lineage with no copied spending statistic. Choose one documented method. MVP spending uses purchase_lines exclusively. Waste cost is optional and must be labeled estimated if derived by proportional allocation.

Event type `correct` allows positive/negative measured delta; event records previous and resulting value with mandatory reason. Moving requires matching move_out and move_in in same transaction linked by group UUID; destination batch inherits expiry, purchase/opened dates and measurement mode. Unknown full move uses null deltas and closes source, creates active destination. Batch version increments for quantity or editable metadata changes. For unknown closure, outcome reason distinguishes used up, discarded, correction; measured batch waste remains separate. Use DB checks where row-local; enforce cross-row invariants in services and test them.

Suggested indexes:
- products (household_id, lower(name)); unique partial barcode index.
- batches (household_id, status, expires_on), (household_id, product_id, status), (household_id, location_id, status).
- events (household_id, occurred_at), (batch_id, occurred_at), (related_event_group).
- purchase_lines (household_id), receipts (household_id, occurred_at); include purchase-line occurred_at for standalone records.
- shopping_items (household_id, list_id, status); recipe_ingredients (recipe_id, sort_order).

### 4.3 Transaction & concurrency contract

For each stock modifying request:

1. Authenticate, require household membership, validate IDs and input.
2. Within one DB transaction claim/check idempotency key under unique constraint, canonicalize request hash, reject reuse with different payload.
3. Lock affected existing batches in stable sorted-ID order with SELECT FOR UPDATE. Check expected version for explicit actions; recipe checkout also validates all snapshot versions.
4. Recompute quantities and bounds under lock; do not trust frontend preview.
5. Update batches, create stock events, purchase lines, shopping progress or cook record atomically.
6. Persist response in idempotency record in same transaction. Commit. Retries with same key and payload return original status/body without mutation; conflicting payload returns 409.

For creation operations with no existing batch, idempotency unique key is locking mechanism. For recipe operations, explicit preview allocation requires versions; conflicts cause re-preview. On transaction failure roll back everything including idempotency claim. Keep successful keys at least 30 days, document expiry and cleanup; clients must not retry ancient requests. Require unique key on mutation endpoints involving balance or purchase/cook; standard CRUD uses version where concurrency matters. Return 409 for insufficient stock and stale version, 422 for malformed inputs. Return 404 for inaccessible household scoped ID rather than revealing existence.

### 4.4 Migrations and seed

- Initial Alembic revision must create all necessary constraints and indexes for functionality being delivered.
- Each phase adds explicit migrations; never use create_all in production startup.
- Run migration once as deployment job before API starts; fail deployment if migration fails.
- Seed command idempotently creates sample locations, categories, products and randomized or fixed batches only in development/test. Production owner bootstrap is separate and explicit.
- Test brand-new DB upgrade to head and upgrade from preceding revisions; document destructive migrations, take backup first, avoid automatic downgrade for data-bearing changes.

## 5. API contract

Prefix `/api/v1`. All household business routes use `/households/{household_id}` (abbreviated H below). Explicit household selection avoids implicit cross-household context. Use pagination with default limit 50, max 100; stable sorting and opaque cursor or documented offset. List response `{items, next_cursor}` (null when finished). Filters validated by backend. Return JSON except 204 responses. Auth and health endpoints are outside H.

### 5.1 Endpoint inventory

| Method | Path | Behavior |
|---|---|---|
| GET | /health/live | process health; no sensitive detail |
| GET | /health/ready | database reachable and schema ready; 503 otherwise |
| POST | /auth/login | local credentials; secure session cookie |
| GET | /auth/oidc/start | optional production OIDC redirect |
| GET | /auth/oidc/callback | OIDC callback, establish app session |
| POST | /auth/logout | revoke cookie/session |
| GET | /auth/me | user, memberships, active/available households, CSRF token |
| GET | /households | user memberships |
| GET/PATCH | H | settings read / owner edit |
| GET/POST | H/locations | list / create |
| PATCH/DELETE | H/locations/{id} | edit / archive; reject active batches on archive |
| GET/POST | H/categories | list / create |
| PATCH/DELETE | H/categories/{id} | edit / archive; preserve references |
| GET/POST | H/products | list / create; search, barcode, low_stock, category, include_archived |
| GET/PATCH/DELETE | H/products/{id} | detail / edit / archive; reject active stock on archive |
| POST | H/products/{id}/restore | restore archived product |
| GET | H/barcodes/{barcode} | local match, cached/provider candidate or not_found |
| GET/POST | H/batches | filter/list, stock-in purchase or adjustment |
| GET/PATCH | H/batches/{id} | detail / metadata only with expected version |
| POST | H/batches/{id}/consume | measured use, or mark unknown used up |
| POST | H/batches/{id}/discard | measured waste, or mark unknown discarded |
| POST | H/batches/{id}/move | full or partial transfer |
| POST | H/batches/{id}/correct | measured balance adjustment; reason required |
| GET | H/events | filter by batch/product/type/range |
| GET/PUT/DELETE | H/products/{id}/threshold | get / set / disable minimum stock |
| GET | H/dashboard | stock, expiry, low-stock summaries |
| GET/POST | H/shopping-lists | list/create lists |
| GET/PATCH/DELETE | H/shopping-lists/{id} | detail/edit/archive |
| POST | H/shopping-lists/{id}/items | add item |
| PATCH/DELETE | H/shopping-lists/{id}/items/{item_id} | edit/check/remove open item; preserve purchased history |
| GET | H/shopping-lists/{id}/suggestions | low stock not already covered by open/checked list |
| POST | H/shopping-lists/{id}/checkout | atomic purchase lines and progress |
| GET/POST | H/recipes | list/create |
| GET/PATCH/DELETE | H/recipes/{id} | detail/edit/archive; versioned ingredients edit |
| POST | H/recipes/{id}/preview | servings, eligibility, FEFO allocations, shortages |
| POST | H/recipes/{id}/cook | confirm allocations, enforce versions, stock events and cook record |
| GET | H/recipe-cooks | cook history |
| GET | H/recipe-suggestions | `mode=make_now` or `mode=use_up&product_ids=…`: feasibility tiers, ranked recipes (household plus starter), unlock suggestions (§3.5) |
| GET | /starter-recipes, /common-items | bundled read-only reference data; searchable; auth required, not household-scoped |
| POST | H/starter-recipes/{id}/copy | copy a starter recipe into the household, mapping common items to existing or new products after user review |
| POST | H/scan-sessions | open a batch scanning session |
| GET/DELETE | H/scan-sessions/{id} | session with items / abandon |
| POST/PATCH/DELETE | H/scan-sessions/{id}/items[/{item_id}] | add a scanned code (resolves local → cache/provider → common-item suggestions), edit, remove |
| POST | H/scan-sessions/{id}/commit | idempotent; creates/links products (saving barcode → product matches), stocks every item through the stock-in path atomically |
| POST | H/leftovers | quick add: product (new or existing leftover), rough amount, location, optional remind_on, optional recipe_cook_id |
| GET | H/reminders | due and upcoming leftover reminders |
| GET/POST | H/food-finds | list (upcoming/recent) / create |
| PATCH/DELETE | H/food-finds/{id} | edit or mark attended/dismissed / archive |
| GET | H/analytics | from/to/date range and metric group |
| GET | /platform/catalog | validated cached Heart or local app entries |

Use one active default shopping list on household bootstrap; supporting several lists is allowed but not essential to the first UI.

### 5.2 Example mutation contracts

All stock mutations include `Idempotency-Key: <UUID>`. All protected mutations include CSRF header when using session cookies. Below UUID-like placeholders are illustrative.

**Stock-in** `POST H/batches`

```json
{
  "product_id": "product-uuid",
  "location_id": "location-uuid",
  "quantity_mode": "measured",
  "quantity": "1.5",
  "unit": "kg",
  "purchased_at": "2026-12-26T12:00:00Z",
  "expires_on": "2027-01-02",
  "purchase_total": "7.49",
  "purchase_currency": "USD",
  "kind": "purchase",
  "notes": null
}
```

Return 201 with batch details, canonical amount `"1500.000000"` in grams (if product base unit g), version 1, stock event ID. If kind is initial_stock or adjustment, omit purchase line and price; purchase with no known cost creates line with null total. Reject unsupported currency until multi-currency support is defined.

**Consume** `POST H/batches/{id}/consume`

```json
{
  "quantity": "250",
  "unit": "g",
  "expected_version": 1,
  "reason": null
}
```

Return 200 `{batch, event_id}`, amount now 1250 g, version 2. Unknown-mode close uses `{"close_unknown":true,"expected_version":1}` instead of measured fields. Discard uses same shape and distinct event type. Move uses destination_location_id and quantity or full unknown move; response returns source and destination. Correct uses target quantity and mandatory reason; conversion performed by backend.

**Checkout** `POST H/shopping-lists/{id}/checkout`

```json
{
  "merchant": "Example grocer",
  "purchased_at": "2026-12-26T12:00:00Z",
  "lines": [
    {
      "shopping_item_id": "item-uuid",
      "expected_version": 2,
      "product_id": "product-uuid",
      "location_id": "location-uuid",
      "quantity_mode": "measured",
      "quantity": "2",
      "unit": "each",
      "expires_on": "2027-01-02",
      "purchase_total": "4.99",
      "currency": "USD"
    }
  ]
}
```

Return receipt ID, created batches and updated item progress. Multiple lines for same item are disallowed initially; use one checkout per distinct item/lot or extend with explicit grouped validation. If shopping unit incompatible with product, require explicit resolve before checkout; do not decrement arbitrary units. For an item with no measured target, explicit checkout completion marks purchased. Stock in measured/unknown mode according to entry.

**Recipe preview / cook**

Preview accepts `{"servings":"2","include_optional":false}`. Response includes recipe version, scaled requirements, missing/unmapped items, known stock, allocations `{ingredient_id,batch_id,quantity,unit,expected_version}` and expiry warnings. Aggregate required amounts by product before allocation, so repeated ingredients cannot double-spend same batch. Allocation allows multiple ingredients to refer to a batch, but cook aggregates before lock/validation. Complete mode rejects unmet mandatory measured ingredients and unresolved required items; partial mode requires explicit acknowledgment and records what was not deducted. Confirm request includes recipe version, servings, mode, include_optional, explicit selected allocations and acknowledged past-date batch IDs if any. Revalidate snapshot server-side, prohibit quantities beyond calculated requirements unless explicit edit to recipe first. Store cook record and consumption events atomically.

### 5.3 Error format

```json
{
  "error": {
    "code": "STALE_BATCH_VERSION",
    "message": "Inventory changed. Refresh and review before retrying.",
    "details": {"current_version": 3},
    "request_id": "request-uuid"
  }
}
```

Consistent codes: NOT_AUTHENTICATED (401), FORBIDDEN (403), NOT_FOUND (404), VALIDATION_ERROR (422), STALE_BATCH_VERSION (409), STALE_RECIPE_VERSION (409), INSUFFICIENT_STOCK (409), IDEMPOTENCY_CONFLICT (409), RATE_LIMITED (429), UPSTREAM_UNAVAILABLE (503). No stack trace, credentials or sensitive SQL in response. Include request ID, preserve appropriate HTTP semantics, handle validation exceptions consistently.

## 6. Barcode scanning

1. View opens camera only after user gesture. Prefer rear-facing camera and decode supported barcode symbologies (EAN-13, EAN-8, UPC-A, UPC-E where supported). Stop all camera tracks on navigation, cancel or component unmount.
   - **Single-item mode** (from `/inventory/new`): stop decoding once a candidate is accepted.
   - **Batch mode** (`/inventory/scan`, the default for grocery intake): the camera stays open. Each accepted code joins the session tray with clear visual, haptic (where supported) and screen-reader feedback. The same code is ignored for a short cooldown (about 2 seconds) so one item held in view isn't counted repeatedly; scanning it again after the cooldown increments its count. The tray is persisted server-side (`scan_sessions`) so a reload or a lost connection doesn't lose the batch. **Nothing is stocked until the user finishes and confirms the review screen**, where every item's product match, quantity (estimated by default, prefilled from package size), expiry and location are editable. Unresolved items must be resolved or removed before commit.
2. Validate numeric GTIN length/check digit where applicable; preserve original leading zeros. Normalize valid UPC/EAN variants to canonical GTIN string for lookup and uniqueness, documenting chosen canonical representation and provider mapping. Manual product creation still works for produce or unsupported labels; no fabricated GTIN.
3. Query API, which first checks household's products. If found, prefill stock-in and skip remote lookup.
4. If not, server checks cache and optional Open Food Facts adapter. Use fixed provider origin, encoded barcode, limited fields, identifiable application User-Agent/contact per provider policy, bounded timeouts, configurable rate limits, negative cache TTL and graceful failure.
5. Provider fields (name, brand, size, category, optional thumbnail or source URL) are suggestions; user confirms/edit. Do not infer quantity, expiration, allergens or nutrition with certainty. Account for missing/incorrect metadata. Record provenance.
   - **No useful match** (not local, provider not-found, offline, or metadata too poor): offer a fast picker over the bundled **common items** list (about 200 generic foods, searchable, with aliases), plus "enter a name". Choosing a common item creates or reuses a household product with sensible defaults (unit, category, location kind, typical package size) that the user can edit. **The confirmed match is saved:** the barcode is stored on the household product, so the next scan of that code resolves locally with no lookup.
6. Camera denied/unsupported or external service offline: immediately offer manual code and product name input. Production requires secure context HTTPS; localhost development is browser-dependent but generally supported. Test actual iOS Safari/installed PWA where possible.
7. External request contains barcode only; never send inventory history, household ID or private identifiers. External images optional; avoid direct third-party tracking and unsafe URLs. Check provider attribution/data license and rate-limit requirements before release. Keep tests fully mocked for provider behavior.

## 7. Shopping and analytics rules

### 7.1 Low-stock suggestions

Compute by product sum of active measured quantities compared with threshold. Show unknown stock separately and mark confidence incomplete; do not imply exact shortage if unknown stock could satisfy it. Suggested amount = max(0, threshold - measured stock - compatible pending shopping quantities), considering selected active lists; never auto-edit or duplicate lists without user confirmation. Include product's default unit and location. No thresholds by default unless user sets them.

### 7.2 Metrics

- Current distinct products in stock and active batch count are separate figures.
- Expiring inventory: classify batches by household current calendar date, include unknown-date count. Historical analytics date filter does not redefine today's dashboard stock.
- Spending: sum purchase_lines.recorded_total for purchases in selected window; use receipt occurred_at for grouped lines and standalone purchase acquisition timestamp for manual lines (persist an explicit purchase_lines.occurred_at field). No duplicate spend for batch movement or inventory correction. Display count of priced lines / total purchase lines and label recorded spend, not total real expenditure.
- Waste: sum absolute measured waste event deltas grouped by unit and product/category; never add grams, milliliters and counts into a single scalar. Unknown discarded lots shown as separate count.
- Consumption: analogous grouped quantities, not caloric estimation.
- Date range: inclusive local start calendar date and exclusive day after end, converted to UTC; limit query range, e.g. max 366 days initially.
- Use household currency only; reject or separately report other currencies, no inferred exchange rate.
- Charts: readable labels, axis units, concise date range, accessible alternative table, clear empty state. Do not fabricate historical data.

## 8. PWA and offline strategy

- Manifest: name Cesium Kitchen, short_name Kitchen, start_url "/", scope "/", standalone display, theme/background colors, original SVG/PNG icons including 192 and 512 px and maskable variant. Document Add to Home Screen on iOS; do not promise browser install prompts.
- Use service worker to cache revisioned static app assets and offline fallback. Never service-worker cache session/auth responses or personalized inventory API data by default. API and private data responses use `Cache-Control: no-store`.
- MVP is online-first. Offline shows shell, explicit "You're offline — inventory cannot be loaded/changed", retry action. If currently rendered in-memory query data remains visible, clearly label stale; no fake successful writes, no background mutation retries.
- On reconnect refetch; uncertain network result is resolved by retry with same idempotency key (not a newly generated key). Keep pending key in-memory during retry and show uncertainty if state is lost; ask user to refresh/history check before resubmitting.
- Later offline support requires user-scoped IndexedDB storage with logout purge, persistent queue and idempotency keys, conflict review, encryption limitations explained, TTL, and per-entity version enforcement.
- Update prompt for waiting service worker: let user finish forms and reload; avoid forced reload mid-mutation.
- Test manifest, cache/offline navigation, service worker release behavior, camera permissions, narrow mobile layout and keyboard interaction. Automated WebKit is not equivalent to physical iPhone testing; document manual results or untested status.

## 9. Cesium shared platform integration

### 9.1 Standalone first

No actual `@cesium-lab/ui` package is assumed. Implement local `AppShell`, `CesiumToolbar`, `AppLauncher` and theme tokens behind an adapter interface. Kitchen feature code must not import toolbar internals. When a future package exists, swap platform adapter without reworking business UI.

```ts
export type CesiumApp = {
  id: string;
  name: string;
  url: string;
  icon: string; // key from approved icon map, not raw HTML
  description?: string;
};

export interface PlatformConfig {
  currentAppId: "kitchen";
  homeUrl: string | null;
  catalogUrl: string | null;
  fallbackApps: CesiumApp[];
}
```

- Configure home URL at runtime via safe public config, not hardcoded to an actual server.
- Clicking Cesium mark navigates to Heart if configured; otherwise returns Kitchen dashboard. Launcher always includes Kitchen. When Heart unavailable, use local fallback list and show stale/offline state without blocking Kitchen.
- Browser app switches use normal links (no iframe, no sharing local auth tokens through URL). Menu supports keyboard, escape, focus return and touch.
- Catalog adapter loads versioned registry JSON server-side at configured fixed URL; timeout, cache last valid result in memory, validate schema and URL scheme/host against configured allowlist. Avoid arbitrary user-specified fetch URLs or redirects (SSRF). Render all supplied strings as text, allow known icon keys, reject javascript/data URLs. Catalog is optional and contains no secrets.
- `GET /platform/catalog` returns `{schema_version:1, apps:[...], source:"remote"|"fallback", stale:boolean}`. May include only apps the signed-in user should see; launcher visibility is not authorization.
- Use matching local theme token names and no global style leaks. Shared notification/search are later contracts, not dummy MVP buttons.

### 9.2 Example Heart app registration (proposed contract)

```json
{
  "schema_version": 1,
  "app": {
    "id": "kitchen",
    "name": "Kitchen",
    "url": "https://kitchen.example.net",
    "icon": "refrigerator",
    "description": "Inventory, shopping, recipes and food waste"
  }
}
```

Heart operator may serve a registry at `https://heart.example.net/api/v1/apps` containing schema_version and apps array. These are illustrative domains and proposed APIs only. Do not implement or modify an existing Heart repository without access/approval. Document migration path to future shared UI package, registry and SSO. No dependency on app registry for login or inventory.

## 10. Security and privacy

### 10.1 Authentication

Implement a secure local account mode for standalone deployment and an optional OIDC mode for Heart SSO, configurable via environment. Local mode is sufficient to run release without an external identity provider, with no default account or self-sign-up. SSO is a production integration path, not presumed configured.

- Owner bootstrap CLI reads password interactively or from secret file; no shell argument containing secret, no checked-in credentials. Hash with Argon2id using maintained password library. Local account rate limiting by account/client (document reverse proxy trust) and generic login failure; no password reset over unauthenticated route unless securely designed.
- OIDC Authorization Code with PKCE, state and nonce. Use maintained client library, configured issuer discovery, validate signature, issuer/audience, expiration, nonce and callback URI. Map issuer+subject to pre-authorized member/account; no automatic cross-household enrollment based solely on email. Use explicit allowlisted invitation/CLI linking. Never silently link local and external accounts by email.
- API creates opaque random session token; persist token hash, cookie HttpOnly, Secure in production, SameSite=Lax, Path=/, host-only (no shared parent cookie). For local HTTP only, clearly scoped development override; production config rejects insecure flags. Rotate on login, revoke on logout, expire idle/absolute sessions. Avoid tokens in localStorage/query strings/logs.
- Use synchronizer CSRF token associated with session (derived using dedicated secret per session or stored), expose via authenticated /auth/me, require custom header + trusted Origin for unsafe methods. Protect login against login CSRF using strict Origin plus pre-auth CSRF token or equivalent. OIDC state/nonce protects callback.
- Enforce owner/member authorization in API services. Owners manage household configuration/membership; members manage their household inventory, recipes, shopping. CLI member provisioning is acceptable initially; document role capabilities. Query all data through authorized household predicate before loading nested objects.
- Disable anonymous API access except login/health/required callback. Test cross-household ID substitution in lists, get, update, delete, checkout and cook.

### 10.2 Network/app security

- HTTPS on all production browser access; Tailscale or private LAN/VPN preferred. Do not open raw PostgreSQL or API ports on host. Public access optional only after owner review and hardened configuration.
- CORS off for production same-origin or exact explicit origins when genuinely required; no wildcard credentials. Validate Host and trusted proxy headers. Reverse proxy strips spoofed forwarded headers and API trusts only known proxy network.
- Set CSP appropriate to bundled scripts and scanner worker needs (no unsafe-eval unless audited unavoidable), frame-ancestors 'none', nosniff, referrer policy, camera permissions policy self. Enable HSTS only for verified HTTPS domain/ownership and correct scope.
- Restrict body sizes, list limits, rate limit login/lookup, numeric bounds, validate user input everywhere (including HTML escaping and notes). Use parameterized ORM queries, no arbitrary file path or URL fetching.
- DB runtime role least privilege; migration role separate if practical; explicitly revoke modifications to append-only event rows from runtime role after migrations while allowing migration owner. Do not run container as root when feasible.
- Secrets from files or environment injected at runtime; ignore .env; use no credentials in images, URLs, build logs, Git or example config. Pin dependencies/container major versions and keep patches updated; run vulnerability/dependency scans in CI with documented triage.
- Structured logs with request ID, route, status, latency; redact cookies/passwords/OIDC tokens and avoid logging receipt details, inventory names, raw notes or full request/response bodies. Minimize external data transmission.
- Use backup retention and least privilege; owner can export household data as JSON or CSV in future, but production MVP requires tested DB restore and documented data ownership.
- Error pages avoid revealing server paths or versions. Expose health only to necessary network paths.

## 11. Configuration and Docker Compose

Document `.env.example` with names and example values only. Validate required configuration at startup with helpful errors; reject production placeholder secrets.

| Variable | Meaning |
|---|---|
| APP_ENV | development/test/production |
| PUBLIC_BASE_URL | external Kitchen origin, e.g. https://kitchen.example.net |
| DATABASE_URL | SQLAlchemy PostgreSQL DSN, injected secret |
| POSTGRES_DB / POSTGRES_USER / POSTGRES_PASSWORD_FILE | DB initialization and secret path |
| SESSION_SECRET_FILE | strong secret file used for session/CSRF signing as appropriate |
| SESSION_COOKIE_SECURE | true in production |
| AUTH_MODE | local or oidc |
| OIDC_ISSUER / CLIENT_ID / CLIENT_SECRET_FILE | configured identity provider when enabled |
| OIDC_REDIRECT_URI | exact public callback URI |
| TRUSTED_PROXY_CIDRS / ALLOWED_HOSTS | explicit proxy trust and host allowlist |
| HEART_HOME_URL / HEART_CATALOG_URL | optional proposed integration |
| HEART_ALLOWED_HOSTS | catalog/link allowlist |
| PRODUCT_LOOKUP_ENABLED | feature flag; **defaults false** (owner decision 2026-12-26) until a provider contact is configured; when false, scans resolve only against saved household products |
| PRODUCT_LOOKUP_CONTACT | provider-identifying contact; optional feature disabled if absent when required |
| APP_LOG_LEVEL | INFO production; no secret dump |
| BACKUP_DIR / BACKUP_RETENTION_DAYS | host backup destination and retention; default 14 daily copies |
| TZ | process logging convention UTC; household timezone independent |

### 11.1 Local

Compose services: `db` (pinned PostgreSQL major, named volume), `migrate` (one-shot), `api` (internal), `web` (frontend/reverse proxy), optional `test` profile. Only web publishes host port, bind 127.0.0.1 by default (e.g. 8080). Internal DB network isolates database. DB healthcheck pg_isready; migration requires health; API requires successful migrations; web healthcheck. Compose production uses prebuilt images or documented builds, not source bind mounts.

Expected interface (implement scripts/Make targets):

```bash
cp .env.example .env
# Fill required dev-only values per README; generated secrets via documented command.
docker compose up --build -d
docker compose exec api python -m app.cli bootstrap-owner
docker compose exec api python -m app.cli seed-demo   # dev/test only
docker compose ps
make verify
docker compose logs --tail 100 api
```

Local frontend at http://localhost:8080. Document how to use Vite hot reload, backend hot reload, migration generation, tests, and reset test volumes without deleting production data.

### 11.2 Builds

- Multi-stage frontend build; static assets served by non-root-capable web image; API proxy forwards same-origin path. Avoid baking runtime config into frontend requiring recompilation; serve safe config JSON or inject entrypoint configuration with proper escaping.
- Backend uses locked production dependencies, minimal base image, non-root runtime, readiness endpoint.
- DB persists via named volume or documented host storage; API and web stateless except caches.
- Compose `restart: unless-stopped` for long-lived services, healthchecks and log size rotation. Migration job never repeatedly restarts. Use reasonable resource limits documented for homelab; measure before tuning.
- CI builds images and optionally publishes immutable tags / git SHA to configured registry only after owner enables it. No dependency on remote private images for local builds.

## 12. Heart deployment runbook

Target: a Linux Docker Compose-capable Heart server. Actual server distro, directory, DNS, reverse proxy, identities and hardware unknown. Supply example configuration without assuming them.

### 12.1 Suggested topology

```text
Phone/Mac -> private HTTPS (LAN/VPN or Tailscale)
          -> Heart existing Caddy / reverse proxy
          -> Kitchen web container (private docker network or localhost)
          -> Kitchen API -> isolated PostgreSQL
          -> dedicated backup location, copied off-server
```

Example host layout (operator can adapt):

```text
/srv/apps/kitchen/          # deploy files, versioned compose, restricted env
/srv/data/kitchen/          # optional bind mount for durable DB storage
/srv/backups/kitchen/       # encrypted or access restricted backups
```

If Heart already has shared PostgreSQL, opt in only after verifying access, version, separate database and least-privileged dedicated roles. Default standalone Compose DB is safer for a greenfield deployment and portability. Never mount or alter an existing database volume casually.

### 12.2 Proxy example

Caddyfile example for same-host proxy with web bound to loopback port 8085:

```caddyfile
kitchen.example.net {
    reverse_proxy 127.0.0.1:8085
}
```

If proxy runs in a container, localhost means that container: instead connect Caddy and Kitchen web to an explicitly configured external proxy network and route by service DNS alias; keep db/api off this network. Use actual hostname, DNS and certificate strategy chosen by operator. Internal-only hostnames require a trusted private CA or appropriate valid certificate setup; iPhone camera features require HTTPS trusted by client. Tailscale can provide transport/access control; it does not replace application authentication. Do not assume DNS names resolve, certificates exist or network is configured.

### 12.3 Deployment procedure

1. Verify Docker/Compose, disk space, reverse proxy, network, timezone, domain and backup destination. Choose local auth vs SSO. Pick DB isolation strategy.
2. Clone/download release to chosen directory, verify version and lockfiles or immutable image tags. Populate production env/secret files with permissions limited to operator/service.
3. Run config validation and `docker compose -f compose.yaml -f compose.prod.yaml config`; do not paste output containing secrets into chat. Confirm external ports only as intended.
4. For upgrades, perform fresh backup and record feature release tag, DB revision and compatible previous version.
5. Pull/build images, run DB migration once, start web/API after successful migration. Check container health, reverse proxy TLS, ready endpoint and logs.
6. Bootstrap authorized owner; test login, add/consume sample item, scan or manual fallback, install PWA, logout, access through trusted phone connection.
7. Register Kitchen with Heart if registry exists, using provided example contract. Verify toolbar links and fallback when catalog offline.
8. Schedule backups and an off-host encrypted copy. Test restoring to disposable separate DB and verify metrics/row counts. Record actual runbook results.
9. Upgrades: retain known-good image tag, use compatible forward migrations, test on staging, deploy with short maintenance window if necessary. If schema is incompatible, do not simply roll back image; restore known backup to separate DB and validate before switching. Explain possible loss of post-backup changes and require approval before destructive restore.

## 13. Backups, recovery and observability

### 13.1 Backup requirements

Implement scripts using pg_dump custom format and pg_restore. Use compatible PostgreSQL client tools. Backup should run from deployment host or dedicated job/container with scoped credentials; never require publishing DB port. Shell scripts use strict mode, safe quoting, restrictive umask, no secret echoing, atomic temp file rename, nonzero exit on any failure. Capture backup metadata schema revision, release tag, timestamp UTC, archive checksum (SHA-256), database name and size.

- Daily scheduled backup (host systemd timer/cron example); before every migration. Default 14 daily archives; optional 8 weekly copies. Keep latest known-good backup until next verified archive, and never run retention on unknown path or empty target.
- Copy to separate physical/off-host destination, encrypted in transit/at rest; document key management and test decrypt. A second directory on same disk is not disaster recovery.
- Archive database plus deployment configuration template; secrets stored separately in secure recovery procedure, not in plaintext dumps or Git. Database dumps contain private household data and auth hashes.
- Verify archive with pg_restore --list, checksum and actual restore test; listing alone is not recovery proof.
- Target RPO <=24 h and RTO <=2 h for small single-household deployment; goals not promises until measured.
- Restore script defaults to new disposable DB; requires explicit target confirmation and refuses production overwrite unless special documented flag and operator approval. Restore with appropriate roles/ownership options and restrictive privileges; rotate/revoke sessions after recovery if necessary.
- Test restore monthly as operational recommendation; document corruption and disk-full failure behavior. Restore output checks schema version, user/membership, product/batch/event counts and representative data, inventory-vs-event consistency, API readiness and a test transaction.

### 13.2 Observability

Structured request logs, correlation ID, startup/config errors (redacted), API/database health and migration status. Expose simple metrics or logs for error rate, latency, backup success/age, database disk use and product lookup failures. External telemetry off by default. Document commands to view logs and health; no monitoring stack mandatory. Future Heart monitoring can poll readiness and backup age.

## 14. Test plan and acceptance cases

All CI tests run against isolated test DB; never use host production credentials. Database integration tests use PostgreSQL rather than SQLite because locks, numeric constraints and uniqueness matter. Use fixtures/factories and fake lookup/provider/catalog. Cover unit conversions, authorization, service atomicity and UI workflows. Use deterministic clock for expiry/date tests.

| ID | Acceptance test |
|---|---|
| A01 | Clean checkout + documented Compose commands start healthy stack; migrations run; owner bootstrap works; data persists across restart. |
| A02 | Unauthenticated business endpoint returns 401; wrong-household IDs and nested cross-tenant IDs inaccessible (including checkout/cook). |
| A03 | Create product and two batches of same SKU with distinct expiries; inventory groups product but shows individual lots. |
| A04 | Add 1.5 kg to gram product; canonical amount 1500 g. Reject negative, unsupported precision, incompatible units and overflow. |
| A05 | Consume 250 g; balance 1250 g, one correct event, increment version; zero amount closes lot; reject overdraw. |
| A06 | Two parallel consumers each request 800 g from 1000 g; at most one succeeds, remaining 200 g, no negative or extra event. |
| A07 | Retry same stock-in/consume/checkout with same idempotency key returns original response; same key different body returns 409; two concurrent identical requests apply once. |
| A08 | Partial transfer retains total stock, expiry and provenance; two correlated move events; no duplicate spend. |
| A09 | Unknown batch appears without fake quantity; full move and use/discard close supported; partial measured decrement rejected. |
| A10 | Correct batch with reason; history retains actual prior state, no fake purchase or waste. |
| A11 | Local barcode match bypasses network; provider success/not-found, bad checksum, timeout, malformed payload, fallback manual flow. |
| A12 | Past/today/next-seven-days/unknown calculations correct across household timezone and daylight-saving boundary. |
| A13 | Set low-stock threshold, add open lists, compatible pending amounts reduce suggestions; unknown quantity warning displayed. |
| A14 | Checkout purchased groceries persists batches and shopping progress; checking alone does not mutate stock; partial purchase leaves remainder; failed line rolls back entire checkout. |
| A15 | Recipe scales servings, aggregates repeated product ingredients, allocates FEFO and clearly reports unknown/missing items; partial cooking explicitly confirmed. |
| A16 | Cook confirmation stale version or insufficient stock fails without any deduction; successful cook creates one record and coherent events; replay safe. |
| A17 | Analytics counts recorded costs only; missing price coverage explicit; no mixed dimensions in waste; date boundaries correct. |
| A18 | Local login rate limiting, session expiry, logout revocation, CSRF rejection, cookie production flags, no credential leakage in logs; OIDC bad state/issuer/nonce rejected using test provider or mocks. |
| A19 | 375x812 mobile and desktop viewport: no horizontal overflow, keyboard navigation works, labels/contrast acceptable; add/consume/shop/cook flows usable. |
| A20 | PWA manifest/icons valid; offline shows unavailable/stale state; no private HTTP cache and no fake writes. |
| A21 | Toolbar links use configured Heart URL; local fallback works; malicious catalog URL/icon/text rejected or safely displayed; app unaffected by timeout. |
| A22 | Backup into test location, verify checksum, restore to separate DB and confirm data + migration version; original untouched. |
| A23 | Production compose exposes no raw DB/API ports; secrets not committed; image builds, healthchecks and API error handling function. |
| A24 | Migration upgrade from previous checkpoint preserves balances/history; API schema generated client matches code. |
| A25 | Manual physical iPhone test: supported secure-context camera access, scan, fallback, install/home-screen launch, logout. Report device/browser and actual result; if unavailable, explicitly pending. |
| A26 | Packages: a product with an opened half package (May expiry) and an unopened package (December expiry) and package size set shows one row "about 1½ boxes · 2 packages". A new stock-in adds a third package to the same row. FEFO suggests the May package. Without a package size, the row shows the base-unit total only. |
| A27 | Estimates: quick entry stores `quantity_estimated = true` and displays "about". Quick updates ("about half left", "used up") take one or two taps and record `correct` (reason `estimate_update`) or `consume`, never waste. Recipe preview asks to confirm only estimated/unknown ingredients near the requirement. |
| A28 | Batch scanning: the camera stays open across several scans. The same code inside the cooldown counts once; scanning it again after the cooldown increments the count. A reload keeps the tray. Nothing is stocked before commit. Commit stocks every item atomically, is idempotent on retry, and a failure stocks nothing. |
| A29 | Unknown barcode: provider miss/offline leads to the common-items picker or a typed name. The confirmed match saves the barcode, so the next scan of that code resolves locally with no provider call (mocked). Common items are never stored as household data until chosen. |
| A30 | Discovery: with fixture stock and recipes, "Make something now" returns the correct can-make-now and almost tiers (snacks first). "Use something up" ranks by picked items used, then tier, then earliest expiry. Unlock suggestions count correctly and never auto-edit the shopping list. Unmapped ingredients never block a tier. |
| A31 | Leftovers: quick add from home and from post-cook review (linked `recipe_cook_id`, title prefilled). An optional `remind_on` appears on home when due, using the household time zone. Using or discarding clears it. Leftovers appear in "Use something up". |
| A32 | Food finds: capture name/time/location in one form. Home shows finds happening now or later today (household time zone). Attended/dismissed/archive work. Finds never create stock implicitly. Cross-household isolation as in A02. |

### 14.1 Automated tooling

- Backend: pytest unit and integration tests; coverage target >=80% for domain services, with meaningful branch coverage of mutation failures. Run lint/format check and migration verification.
- Frontend: Vitest + Testing Library; route/forms/state tests; TypeScript noEmit and lint.
- E2E: Playwright Chromium and WebKit; seeded disposable DB; tests use UI for key end-to-end flows. Fake camera/scanner/provider for deterministic tests, then document manual real-device test.
- CI: backend PostgreSQL service, lockfile installation, lint, unit/integration, frontend static checks/test, generated type drift check, Compose config validation, image build and smoke/e2e as practical. Fail for required missing tests.
- Add one command `make verify` for repeatable suite, `make test-e2e` and `make backup-test` if heavier; document all.
- Do not mask tests via permanent skips or arbitrary sleeps. Record known browser/environment limitations and required manual steps.

## 15. Incremental checkpoints

Each checkpoint ends with runnable application, schema revision, relevant tests, updated docs and a short actual verification report. Don't wait until the last phase to introduce tests.

| Checkpoint | Deliverables | Gate |
|---|---|---|
| 0 — Foundation | Brief legacy audit, baseline commit/branch, replace obsolete scaffold, pinned toolchains, Compose, API readiness, React shell, env example, CI skeleton, first migration, fixtures | No uncommitted user work lost; clean local startup, lint/typecheck, health and DB migration tests |
| 1 — Identity & schema | Local auth, sessions/CSRF, owner bootstrap, household scoping, products/categories/locations | A01, A02, local portions of A18 |
| 2 — Inventory vertical slice | Measured/unknown lots, add/edit, expiry filters, history, consume/discard/move/correct, locks + idempotency; one row per product with packages underneath, package size display, estimated quantities and one-tap quick updates (§3.3) | A03–A10, A12, A26, A27 (inventory parts); concurrent integration tests pass |
| 3 — Scanning & quick capture | Dashboard, barcode adapter/cache/manual fallback (online lookup built and mock-tested but **off by default**); batch scanning sessions with end-of-batch review; saved barcode matches with "enter a name" fallback; leftovers quick add with in-app reminders and Home badge; campus food finds (§3.6) | A11, A28, A29 (name fallback), A31, A32, inventory parts of A19; document camera limitations. PWA install (manifest, icons, service worker, A20) moved to Checkpoint 8 by owner 2026-12-26: functionality first, UI and phone app last |
| 4 — Shopping | Thresholds, shopping items, suggestions, atomic checkout + purchase history | A13, A14, shopping UI e2e |
| 5 — Recipes & discovery | CRUD, ingredient matching/serving scaling, preview/cook transactions; pre-cook "check the amounts that matter" and post-cook quick review; feasibility tiers, "Make something now" / "Use something up" home menus, unlock suggestions, starter collection (§3.5) | A15, A16, A27 (recipe parts), A30, recipe UI e2e |
| 6 — Shopping trips | Shopping trips as a feature with receipt photos (owner request 2026-12-26, D41). Analytics (spending and coverage, waste/consumption by unit, date filters; A17) moved after the MVP by the owner (D46); the UI polish pass from Checkpoint 8 comes next | Trip/receipt-photo tests incl. cross-household isolation; trips UI E2E |
| 7 — Platform & production | Toolbar/catalog adapter, optional OIDC, prod compose, reverse proxy template, Heart registration example, secrets | A18 remaining, A21, A23 |
| 8 — Release readiness | PWA install: manifest, icons, service worker, offline state (A20; moved here by owner 2026-12-26); UI polish pass; bundled ~200 common-items list and its picker in the unknown-barcode fallback (deferred here by owner, 2026-12-26); backup/restore, final E2E, upgrade test, runbooks, device checklist, bug fixes | A01–A24 and A26–A32 automated as applicable, A25 physical/manual result or explicit pending |

Stop at a gate if critical security, data integrity or restore test fails. Fix rather than stacking new features. If blocker is external (no server or physical iPhone), complete local alternatives and mark external verification pending, with exact test instructions.

### 15.1 Implementation status template

```markdown
# Implementation status
- Current checkpoint:
- Commit / revision:
- Implemented:
- Verification commands actually run:
- Results (pass/fail/skipped + reason):
- Schema revision:
- Known limitations / security risks:
- Next checkpoint:
- Manual / external checks pending:
```

## 16. Future phases — explicitly outside MVP

### 16.1 AI and workflow automation

- Receipt OCR: upload receipt, extract line items, prices, quantities, merchant/date; match existing products via deterministic search + optional model. Store original only with owner opt-in and retention. Human reviews each uncertain field and confirms; never silently commit extracted inventory.
- Photo recognition: detect candidate food labels and text, with confidence and alternatives. No invented expiry/weight or automatic food-safety assessment.
- Predictive low stock: model historic use and purchase cadence, show uncertainty, allow overrides, avoid false precision when incomplete tracking.
- Recipe import: user-provided text or authorized source; respect licenses, use review and attribution where necessary. Meal planner can rank use-soon ingredients and taste preferences without prescribing unsafe dietary restrictions; no calorie optimization.
- Notifications: scheduled expiration reminders, opt-in push or Heart notification API, suppress duplicates, timezone-aware, allow quiet hours. Leftover reminders (§3.6) are the first consumer: MVP shows them in-app only.
- Nutrition: optional product-information metadata or user-consented export/integration with existing food tracker, not a duplicate macro app. Clearly label incomplete provider values.
- Offline sync: versioned local queue, visible conflicts, no background silent overwrites, test repeated retries and logout data purge.

Begin with deterministic features. If adding third-party AI, keep an adapter, opt-in data transfer, usage limits, model outputs untrusted, privacy review and mocked tests. No external model needed for acceptance.

### 16.2 Hardware

Future devices live in separate projects/interfaces, not as deployment dependencies:

| Project | Approach |
|---|---|
| ESP32 smart scale | Calibrated load cell + HX711 or equivalent, tare and stable-read detection; firmware in future nerves repo; PCB in body; Kitchen accepts reviewed measurement |
| Fridge monitoring | Temperature readings from calibrated sensor; show trends and alerts, not food safety guarantees |
| NFC / barcode station | Product/location identifiers, scanner keyboard mode or secure device API |
| Smart bins | Weight or presence events with explicit association and reconciliation |

Optional MQTT later: private broker, TLS where supported, per-device scoped credentials, topic ACLs, event ID deduplication, device timestamp + server receive time, bounded payloads, sensor calibration metadata. Example topic `cesium/kitchen/devices/{device_id}/readings`. No device can directly mutate arbitrary balances or select arbitrary household; ingest validated readings, map to registered device/household, user approves proposed change initially. Handle sensor resets, drift, disconnect and duplicate messages. Separate sensor history from inventory events.

### 16.3 Shared Cesium ecosystem

- Extract `@cesium-lab/ui` after Kitchen and one more app prove reusable components; avoid prematurely maintaining a design system.
- Heart central registry, shared identity provider and account preferences; app authorization stays local.
- Optional unified search, notification, observability contracts.
- Use reusable Python packages for generic algorithms only when an actual reusable dependency exists; Kitchen remains deployable independently.

### 16.4 Optional legacy-inspired features

These are feature candidates, not a mandate to preserve the prototype. Build only after MVP and only if actual use justifies them.

- Kitchen tools: model cookware/appliances with availability, condition and optional acquisition date. Recipes optionally specify required equipment; show missing tools separately from missing ingredients. Keep tools distinct from consumable stock.
- Recipe collections: user-defined folders or many-to-many recipe tags (baking, family recipes, meal prep); no legacy RecipeBook serialization dependency.
- Explicit item-specific conversions: store a positive verified density with units, source and uncertainty where relevant. Use it only for explicit mass/volume conversions on the mapped product or ingredient. Never default to water density or silently convert unknown quantities; support direct same-dimension conversions regardless.
- Pairings and techniques (owner preference, after MVP): as the recipe collection grows, record ingredient pairings ("goes well with") and cooking techniques (roast, quick pickle, stir-fry) so discovery can suggest experiments beyond exact recipes, such as "you have chickpeas and lemon: try a quick pickle". Build on the feasibility and unlock data from §3.5; keep suggestions clearly labelled as ideas, not recipes.
- Meal calendar: planned recipe instances, servings and dates. Scheduling must not itself deduct inventory; actual confirmed cooking performs the transaction.
- Inventory projection: pure simulation service initialized from a consistent inventory snapshot, with planned purchases, meal requirements, expiry dates and optional demand estimates. Simulate in date order, using compatible canonical units and deterministic FEFO allocation; distinguish actual stock from forecast. Flag past-date or unknown-expiry lots and missing/unmapped quantities. Return per-product time series, stockout warnings and suggested shopping quantities/dates. Do not modify actual inventory, create purchases or promise food safety. Test repeated ingredients, zero inventory, expiry boundaries, incomplete measurements, multiple events on one day and forecast changes after plan edits. Example: 1,000 g flour minus 350 g on Wednesday and 500 g on Friday projects 150 g Friday; a 250 g threshold suggests replenishment before then.

## 17. Final delivery checklist

- [ ] Existing repository baseline documented; new clean v2 tree, lockfiles, README, setup commands, license decision documented (preserve current repository visibility unless owner explicitly chooses otherwise).
- [ ] Working UI and REST API with real Postgres, migrations and seeded development flow.
- [ ] All MVP workflows demonstrated from fresh checkout using synthetic data.
- [ ] API docs/schema, endpoint examples, typed frontend client, test runner.
- [ ] Local auth plus documented optional OIDC setup; explicit household authorization.
- [ ] Mobile PWA assets and fallback, barcode integration and manual entry.
- [ ] Toolbar fallback, configuration and proposed Heart registry integration.
- [ ] Production images/Compose, TLS proxy template, server deployment and upgrade runbook.
- [ ] Backup scripts, verified test restore, retention and recovery instructions.
- [ ] Security checks, CI workflow, acceptance test results and known limitations.
- [ ] Future AI/hardware work is isolated in documentation or explicit disabled interfaces, not speculative MVP code.
- [ ] No deployment on owner's server without permission, no real credentials, no assumption of existing repos.

**Start now with Checkpoint 0.** Inspect the existing KitchenInventory checkout, establish the baseline, then replace its obsolete scaffold with the new minimal application, verify it, and report results before proceeding. Continue checkpoint by checkpoint; ask for clarification only when a material choice or authorization cannot safely be inferred.

## 18. Revision notes and open owner decisions

### v1.2 (2026-12-26): owner preferences from `docs/MORE_IDEAS.md`

Incorporated: usage patterns (§1.1), scope (§1.3), UX targets (§1.4), routes (§3.2), packages/estimates/quick updates (§3.3), pre/post-cook checks (§3.4), recipe discovery (§3.5), leftovers and food finds (§3.6), schema additions (§4.2), endpoints (§5.1), batch scanning and the common-items fallback (§6), acceptance tests A26–A32 (§14), checkpoint assignments (§15), pairings/techniques and reminders (§16).

Implementation defaults chosen where the ideas left room. The owner may change any of them:

| Topic | Default in this spec | Alternatives |
|---|---|---|
| Package display | Only when the user sets a package size; rounded to the nearest ¼; "about" label | Infer from provider size metadata (rejected: never guess) |
| Estimated amounts | Flag on measured batches, default *estimated* for quick entry | Treat all amounts as exact; or make unknown the default |
| "Check the amounts that matter" | Estimated/unknown mapped ingredients within 25% of (or not clearly above) the requirement | Always ask for every ingredient; never ask |
| Leftover reminders | In-app on the home screen, plus a due-count badge on the Home nav item (owner confirmed 2026-12-26) | Push / Heart notifications (§16.1) |
| Food finds | Separate list, not inventory; auto-archive after the event | Shared/campus-wide feed (out of scope) |
| Batch-scan duplicate handling | ~2 s cooldown per code, then rescans increment the count | Always ask "add another?" |
| Common items | ~200 bundled, original, read-only list shipped as seed data, **built last (Checkpoint 8)**; until then the fallback is "enter a name" | User-maintained only |

**Owner decisions recorded 2026-12-26:** functionality first; UI polish and the installable phone app (PWA, A20) come last, in Checkpoint 8. Online barcode lookup (Open Food Facts) is off by default until a contact for its User-Agent is chosen; the common-items list is deferred to Checkpoint 8; leftover reminders also badge the Home nav item. Shopping trips become their own feature with receipt photos, in Checkpoint 6 (D41). For the daily-use MVP, Checkpoint 6 is trips only; analytics move after the MVP and the UI polish pass comes next (D46).

**Owner request recorded 2026-12-26 (D45):** recipes and starters carry a `cuisine` and `flavors` (flavor/technique words), and suggestions accept a craving or flavor filter (migration 0008). A **flavor map** is planned after Checkpoint 5 (or with the Checkpoint 8 UI work): craving search → flavor hub → cuisine branches → dish nodes marked can-make-now / missing-one, "follow a flavor to another cuisine" trails (§16.4 pairings) and saved trails, automatic layout, and an equivalent list view for accessibility.

**Open decisions for the owner** (from `MORE_IDEAS.md`):

1. ~~Which starter recipes to include~~ Decided 2026-12-26 (D42): every entry of `docs/RECIPE_WISHLIST.md` (42), bundled read-only.
2. ~~How snack ideas are presented~~ Decided 2026-12-26 (D42): short recipes tagged `snack`.
3. Provider contact (email alias or project URL) for Open Food Facts, if online lookup is to be enabled.
4. Contents and slant of the ~200 common items (deferred to Checkpoint 8).

