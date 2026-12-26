# Implementation status

What Kitchen can do today, by area. History is in git; the reasons behind choices are in
[DECISIONS.md](DECISIONS.md); checkpoint progress is in [CHECKLIST.md](CHECKLIST.md).

- **Current checkpoint:** 6 (shopping trips) complete. **Next:** the UI polish pass (D46).
- **Schema revision:** `0009`
- **Commit:** working tree on `dev`; the owner commits.

Legend: ✅ available · 🟨 partly · ⬜ planned

## Features

### Sign-in and households
- ✅ Local accounts (any non-empty password, D17), sessions, sign-out, CSRF protection,
  login throttling.
- ✅ One household per account with time zone, currency and expiry-warning days; owner
  and member roles.
- ⬜ Single sign-on (OIDC), Checkpoint 7.

### Catalog
- ✅ Products (name, brand, barcode, category, unit, usual location, package size such
  as "12 per carton"), categories and locations; archive and restore.

### Inventory
- ✅ One row per product with its packages underneath and a combined amount ("about 1½
  boxes · 2 packages").
- ✅ Search; filter by location, use-by date and category (panel on the right); sort.
- ✅ Add groceries (scan or pick a product, amount, packages, date, location, price).
- ✅ Per package: use, discard (with a reason), move, correct, and quick updates (used
  up, about half left …). Unknown amounts supported. Full activity history.
- ✅ Use-by buckets in the household's time zone.

### Scanning and quick capture
- ✅ Single scans and batch scanning with a review tray; unknown barcodes get a name,
  and the barcode is remembered.
- 🟨 Online barcode lookup (Open Food Facts) is built but off until a contact is
  chosen.
- ⬜ Common-items list (~200 foods) for unknown barcodes, Checkpoint 8.
- ✅ Leftovers with optional reminders; a due count on Home.
- ✅ Campus food finds with photos visible to anyone signed in.

### Shopping
- ✅ Shopping list: free text or products, amounts in packages or units, notes. Ticking
  puts an item in the cart without touching stock.
- ✅ Low-stock alerts ("keep at least 2 cartons") on product pages and in Settings.
  "Running low" suggestions on Home and Shopping; nothing is added without a tap.
- ✅ Checkout: review the ticked items (product, amount, packages, location, date,
  price, store) and stock them in one step. Partial buys leave the rest on the list.
  Non-food items can be "bought, not tracked".
- ✅ Shopping trips: each checkout is a trip with its store, date, items and recorded
  total (with how many items had a price). Store and date are editable afterwards.
- ✅ Receipt photos on a trip (up to 6, added at checkout or later), visible to your
  household only. Prices aren't read from them.

### Recipes
- ✅ Write and edit recipes. Ingredients can be linked to products or stay free text;
  each can be optional and can link to a sauce recipe. Recipes carry tags, cuisine,
  flavors, time and yield.
- ✅ Cooking:
  - Preview at any serving size. It uses the packages that expire first and uses
    past-date packages only if you tick them.
  - Rough amounts close to what's needed are flagged for checking.
  - Cook fully, or record a partial cook explicitly.
  - Afterwards, update packages or save leftovers.
- ✅ 42 starter recipes from the wishlist, matched to your products by name and copied
  on request.
- ✅ Home: **Make something now** (snacks first, "almost" with the missing item,
  "buy X → unlocks N") and **Use something up** (expiring items pre-picked).
- ✅ Craving and flavor search in suggestions.
- ⬜ Buy-or-make for linked sauces (shortfall → buy, or make from stock).
- 🟨 Flavor map (Recipes → Flavor map): your recipes and starters arranged by flavor
  and cuisine, marked can-make-now or missing-one. Trails and saved trails are still
  planned (D45).

### Analytics
- ⬜ Spending and price coverage, waste and consumption by unit: after the MVP (D46).

### Platform, app and operations
- ✅ Docker Compose stack (database, migrations, API, web) on localhost only.
- ✅ `make backup` / `make backup-test` (dump, checksum, restore check).
- ✅ Light, dark and system themes; full-width layout.
- 🟨 The main JavaScript bundle is over 500 kB (a build warning, to split in the polish
  pass).
- ⬜ Installable phone app (PWA) and offline state, Checkpoint 8.
- ⬜ Heart toolbar/catalog, production Compose, reverse proxy, Checkpoint 7.

## Verification (latest run, 2026-12-26)

| Check | Result |
| --- | --- |
| `make verify` (lint, types, 476 backend tests, 143 frontend tests, build, API drift) | pass |
| `make test-e2e` (13 flows × Chromium desktop and WebKit iPhone size) | 26 passed |
| Docker stack on the owner's data, revision 0009 | healthy |

## Known limitations and risks

- No password rules (D17): revisit before any public exposure.
- Login and lookup rate limits are per API process (in memory).
- One barcode per product.
- Amounts in a unit from another dimension (an onion by count when it's tracked by
  weight) are shown but never deducted: there are no densities.
- No OIDC, least-privilege database roles or production hardening yet (Checkpoint 7).

## Not yet checked

- The CI workflow has never run (no push yet).
- A real phone camera and an iPhone install (A25).
- Real Open Food Facts calls (lookup is off).
- Secret-file permissions on the Linux Heart host.
