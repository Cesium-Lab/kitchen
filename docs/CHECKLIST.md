# Checkpoint checklist

A quick view of progress through the spec's checkpoints (§15) and acceptance tests
(§14), as of spec v1.2, which adds the owner preferences from `MORE_IDEAS.md`. Details, test output and caveats are in
[IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md). Updated at the end of every
checkpoint.

Legend: `[x]` done and verified · `[~]` partly done / verified with caveats · `[ ]` not started

**Current:** Checkpoint 5 complete. Next is Checkpoint 6 (shopping trips with receipt photos), then the UI polish pass.

---

## [x] 0: Foundation

- [x] Brief legacy audit (DECISIONS D0)
- [~] Baseline tag `v0.1-prototype` + branch `v2-rewrite`: not created, because the owner said no commits yet
- [x] Obsolete prototype removed from the working tree
- [x] Pinned toolchains and lockfiles (uv, npm)
- [x] Compose: db / migrate / api / web, healthchecks, loopback-only port
- [x] API readiness (`/health/live`, `/health/ready`)
- [x] React shell (toolbar, launcher, nav, theme)
- [x] `.env.example`, Makefile (`make verify`)
- [~] CI workflow written but never run (no push yet)
- [x] First migration (`0001`) + test fixtures
- **Gate:** [x] clean startup · [x] lint/typecheck · [x] health + migration tests

## [x] 1: Identity & schema

- [x] Local auth: Argon2id, login throttling, generic failures
- [x] Sessions (hashed tokens, expiry, rotation, logout) + CSRF + Origin checks
- [x] Owner bootstrap / add-member / seed-demo CLI
- [x] Household scoping (404 for other households, owner-only settings)
- [x] Products, categories, locations API (migration `0002`)
- [x] Login page, settings UI (household, locations, categories, profile)
- [x] Products UI delivered in Checkpoint 2 (add/edit within inventory screens)
- **Gate:** [x] A01 · [x] A02 · [x] A18 local parts

## [x] 2: Inventory vertical slice

- [x] Measured and unknown-quantity lots (batches)
- [x] Add/edit stock, expiry filters, activity history
- [x] Consume / discard / move / correct
- [x] Row locks + idempotency keys
- [x] Inventory and product UI (`/inventory`, `/inventory/new`, `/inventory/products/:id`)
- [x] Rules deferred from Checkpoint 1: block base-unit change with history; block archive with active stock
- [x] One row per product with packages underneath; optional package size ("about 1½ boxes")
- [x] Estimated quantities (`quantity_estimated`) and one-tap quick updates
- [x] First Playwright E2E tests (Chromium desktop + WebKit mobile, 8 passing)
- [x] US kitchen measures (cup/tbsp/tsp, oz/lb), owner decision D18
- **Gate:** [x] A03 · [x] A04 · [x] A05 · [x] A06 · [x] A07 · [x] A08 · [x] A09 · [x] A10 · [x] A12 · [x] A26 · [x] A27 (inventory parts) · [x] concurrent integration tests

## [x] 3: Scanning & quick capture

- [x] Dashboard (stock, use soon, reminders, food finds, quick actions); low stock arrives with thresholds in Checkpoint 4
- [x] Barcode scanner + manual fallback, UPC-E
- [x] Batch scanning: camera stays open, tray, end-of-batch review, atomic commit
- [x] Product lookup adapter (Open Food Facts) + cache: built and mock-tested, **off by default** (owner decision)
- [x] Unknown barcode → "enter a name" fallback; confirmed barcode matches saved (common-items list moved to Checkpoint 8)
- [x] Leftovers quick add + optional in-app reminder, with a due-count badge on the Home nav item (owner decision)
- [x] Campus food finds (name, time, location); extra details (ends, notes, photos up to 4) in "More details"; photos viewable by any signed-in user, GPS stripped (D37)
- [x] Camera limitations documented (real-camera check on a phone pending, A25)
- [x] Single-item scan on Add groceries; repeat scans prefill from your last stock-in
- **Gate:** [x] A11 · [x] A28 · [x] A29 (name fallback) · [x] A31 · [x] A32 · [x] A19 inventory parts

## [x] 4: Shopping

- [x] Low-stock thresholds (packages or units; product page + Settings list, D39)
- [x] Shopping lists and items (free text or product, tick ≠ stock)
- [x] Suggestions (threshold − stock − pending, whole packages, unknown flagged)
- [x] Atomic checkout → batches + purchase history ("bought, don't stock" for free text)
- [x] Low-stock section on the dashboard
- **Gate:** [x] A13 · [x] A14 · [x] shopping UI E2E · [x] A02 checkout cases

## [x] 5: Recipes & discovery

- [x] Recipe CRUD, ingredient mapping, serving scaling (versioned ingredient edits)
- [x] Preview (FEFO allocation, past-date only when ticked, unknown amounts shown) and cook transactions
- [x] Pre-cook "check the amounts that matter"; post-cook quick review (used up / what's left / save leftover)
- [x] Feasibility tiers; home menus **Make something now** and **Use something up**
- [x] Unlock suggestions ("buy X → unlocks N recipes", added only on a tap)
- [x] Starter collection: all 42 wishlist entries (D42), name-matched to your products, copy with confirm
- [x] Sauce links between recipes ("or make it"); full buy-or-make flow later (D42)
- [x] Cuisine + flavor words on recipes and starters; craving (`q`) and `flavor` filters on suggestions (D45, migration 0008)
- **Gate:** [x] A15 · [x] A16 · [x] A27 (recipe parts) · [x] A30 · [x] recipe UI E2E · [x] A02 cook cases

## [ ] 6: Shopping trips (MVP scope, owner decision D46)

- [ ] A trips page and trip detail (store, date, items, recorded total, priced coverage) (D41)
- [ ] Edit a trip's store and date afterwards
- [ ] Receipt photos on a trip (add at checkout or later; view, remove), stored like food-find photos. Prices stay typed in
- **Gate:** [ ] trip and receipt-photo tests incl. cross-household isolation · [ ] trips UI E2E

## [ ] Next: UI polish pass (owner priority after 6, D46)

- [ ] Polish pass across screens (moved forward from Checkpoint 8)

## [ ] After MVP: Analytics

- [ ] Spending + price coverage
- [ ] Waste / consumption by unit, date filters, empty states
- **Gate:** [ ] A17 · [ ] cost/move and incomplete-data tests

## [ ] 7: Platform & production

- [ ] Toolbar / Heart catalog adapter
- [ ] Optional OIDC
- [ ] `compose.prod.yaml`, Caddy template, Heart registration example
- [ ] Secrets handling + production hardening (HSTS, proxy trust)
- **Gate:** [ ] A18 remaining (OIDC) · [ ] A21 · [ ] A23

## [ ] Planned: Flavor map (owner request, D45; after Checkpoint 5 or with the Checkpoint 8 UI work)

- [x] Data: cuisine, flavors, craving/flavor search ranked by tier (Checkpoint 5)
- [~] Demo-only prototype in `frontend/src/features/flavorMap/` (side session)
- [ ] Pan/zoom map: craving search → flavor hub → cuisine branches → dishes (✓ can make now / + missing one)
- [ ] "Follow <flavor> → <dish in another cuisine>" trails, saved trails (§16.4 pairings)
- [ ] Automatic layout for any number of recipes; equivalent list view (A19)
- [ ] Wire to `GET H/recipes`, `GET /starter-recipes`, `GET H/recipe-suggestions?q=&flavor=`

## [ ] 8: Release readiness

- [ ] Installable phone app: manifest, icons, service worker, offline state (moved here by owner: functionality first)
- [ ] UI polish pass
- [ ] Bundled ~200 common items + picker in the unknown-barcode fallback (deferred here by owner)

- [ ] Backup / restore scripts, tested restore
- [ ] Final E2E, upgrade test
- [ ] Runbooks (Heart deployment, backup/restore), device checklist
- **Gate:** [ ] A20 · [ ] A01–A24 and A26–A32 automated where applicable · [ ] A25 physical iPhone (or explicitly pending)

---

## Acceptance tests at a glance

| ID | What | Checkpoint | Status |
| --- | --- | --- | --- |
| A01 | Clean Compose startup, migrations, owner bootstrap, persistence | 1 | ✅ |
| A02 | 401 unauthenticated; other households' IDs inaccessible | 1 (+4, 5) | ✅ (checkout and cook cases included) |
| A03 | Product with two lots, grouped view | 2 | ✅ |
| A04 | Unit conversion 1.5 kg → 1500 g; bad input rejected | 2 | ✅ |
| A05 | Consume, zero closes lot, no overdraw | 2 | ✅ |
| A06 | Two parallel 800 g consumers on 1000 g | 2 | ✅ |
| A07 | Idempotent retries; conflicting key → 409 | 2 | ✅ |
| A08 | Partial move keeps totals, no duplicate spend | 2 | ✅ |
| A09 | Unknown-quantity lots | 2 | ✅ |
| A10 | Corrections with reason | 2 | ✅ |
| A11 | Barcode lookup paths and fallbacks | 3 | ✅ |
| A12 | Expiry buckets across timezones and DST | 2 | ✅ |
| A13 | Low-stock suggestions | 4 | ✅ |
| A14 | Shopping checkout | 4 | ✅ |
| A15 | Recipe scaling, FEFO, partial cook | 5 | ✅ |
| A16 | Cook stale/insufficient fails cleanly; replay safe | 5 | ✅ |
| A17 | Analytics correctness | after MVP | ⬜ |
| A18 | Auth hardening (local ✅; OIDC pending) | 1 / 7 | 🟨 |
| A19 | Mobile + desktop usability, keyboard, no overflow | 3+ | 🟨 (inventory + shopping screens: E2E at 375px; keyboard on inventory; settings checked) |
| A20 | PWA manifest, offline, no private caching | 8 | ⬜ |
| A21 | Toolbar/catalog safety and fallback | 7 | ⬜ |
| A22 | Backup → restore to separate DB | 8 | ⬜ |
| A23 | Production Compose exposure, secrets, images | 7 | ⬜ |
| A24 | Upgrade preserves data; generated client matches | 8 | ⬜ (0001→…→0006 upgrades on the real volume done; drift check passing) |
| A25 | Physical iPhone test | 8 | ⬜ |
| A26 | Packages under one product row; "about 1½ boxes" | 2 | ✅ |
| A27 | Estimates, quick updates, pre-cook amount check | 2 / 5 | ✅ |
| A28 | Batch scanning session and atomic commit | 3 | ✅ |
| A29 | Unknown barcode → name (common items in 8); match saved | 3 / 8 | 🟨 (name fallback ✅; common items in 8) |
| A30 | Make now / use up / unlock ranking | 5 | ✅ |
| A31 | Leftovers quick add + reminders | 3 | ✅ |
| A32 | Campus food finds | 3 | ✅ |

## Open items carried forward

- [ ] Run the CI workflow once (needs a push, which needs owner approval); add Playwright to CI
- [ ] Re-check secret-file permissions on the Linux Heart host
- [ ] Revisit "no password rules" (DECISIONS D17) before any public exposure
- [ ] Create the baseline tag/branch and commit, when the owner approves
- [ ] Owner decisions (spec §18): Open Food Facts contact (lookup off until then); common-items contents (Checkpoint 8). Starter recipes and snack format decided (D42)
