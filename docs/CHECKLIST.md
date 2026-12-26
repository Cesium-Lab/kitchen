# Checkpoint checklist

A quick view of progress through the spec's checkpoints (§15) and acceptance tests
(§14). Details, test output and caveats are in
[IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md). Updated at the end of every
checkpoint.

Legend: `[x]` done and verified · `[~]` partly done / verified with caveats · `[ ]` not started

**Current:** Checkpoint 1 complete. Next is Checkpoint 2.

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
- [~] Products UI deferred to Checkpoint 2 (DECISIONS D15)
- **Gate:** [x] A01 · [x] A02 · [x] A18 local parts

## [ ] 2: Inventory vertical slice

- [ ] Measured and unknown-quantity lots (batches)
- [ ] Add/edit stock, expiry filters, activity history
- [ ] Consume / discard / move / correct
- [ ] Row locks + idempotency keys
- [ ] Inventory and product UI (`/inventory`, `/inventory/new`, `/inventory/products/:id`)
- [ ] Rules deferred from Checkpoint 1: block base-unit change with history; block archive with active stock
- [ ] First Playwright E2E tests
- **Gate:** [ ] A03 · [ ] A04 · [ ] A05 · [ ] A06 · [ ] A07 · [ ] A08 · [ ] A09 · [ ] A10 · [ ] A12 · [ ] concurrent integration tests

## [ ] 3: Mobile/PWA & scanning

- [ ] Dashboard (stock, expiring soon, low stock, quick add)
- [ ] Manifest, icons, service worker, offline state
- [ ] Barcode scanner + manual fallback, UPC-E
- [ ] Product lookup adapter (Open Food Facts) + cache
- [ ] Camera limitations documented
- **Gate:** [ ] A11 · [ ] A19 inventory parts · [ ] A20 inventory parts

## [ ] 4: Shopping

- [ ] Low-stock thresholds
- [ ] Shopping lists and items
- [ ] Suggestions
- [ ] Atomic checkout → batches + purchase history
- **Gate:** [ ] A13 · [ ] A14 · [ ] shopping UI E2E

## [ ] 5: Recipes

- [ ] Recipe CRUD, ingredient mapping, serving scaling
- [ ] Preview (FEFO allocation) and cook transactions
- **Gate:** [ ] A15 · [ ] A16 · [ ] recipe UI E2E

## [ ] 6: Analytics

- [ ] Spending + price coverage
- [ ] Waste / consumption by unit, date filters, empty states
- **Gate:** [ ] A17 · [ ] cost/move and incomplete-data tests

## [ ] 7: Platform & production

- [ ] Toolbar / Heart catalog adapter
- [ ] Optional OIDC
- [ ] `compose.prod.yaml`, Caddy template, Heart registration example
- [ ] Secrets handling + production hardening (HSTS, proxy trust)
- **Gate:** [ ] A18 remaining (OIDC) · [ ] A21 · [ ] A23

## [ ] 8: Release readiness

- [ ] Backup / restore scripts, tested restore
- [ ] Final E2E, upgrade test
- [ ] Runbooks (Heart deployment, backup/restore), device checklist
- **Gate:** [ ] A01–A24 automated where applicable · [ ] A25 physical iPhone (or explicitly pending)

---

## Acceptance tests at a glance

| ID | What | Checkpoint | Status |
| --- | --- | --- | --- |
| A01 | Clean Compose startup, migrations, owner bootstrap, persistence | 1 | ✅ |
| A02 | 401 unauthenticated; other households' IDs inaccessible | 1 (+4, 5) | ✅ (checkout/cook cases in 4–5) |
| A03 | Product with two lots, grouped view | 2 | ⬜ |
| A04 | Unit conversion 1.5 kg → 1500 g; bad input rejected | 2 | ⬜ |
| A05 | Consume, zero closes lot, no overdraw | 2 | ⬜ |
| A06 | Two parallel 800 g consumers on 1000 g | 2 | ⬜ |
| A07 | Idempotent retries; conflicting key → 409 | 2 | ⬜ |
| A08 | Partial move keeps totals, no duplicate spend | 2 | ⬜ |
| A09 | Unknown-quantity lots | 2 | ⬜ |
| A10 | Corrections with reason | 2 | ⬜ |
| A11 | Barcode lookup paths and fallbacks | 3 | ⬜ |
| A12 | Expiry buckets across timezones and DST | 2 | ⬜ |
| A13 | Low-stock suggestions | 4 | ⬜ |
| A14 | Shopping checkout | 4 | ⬜ |
| A15 | Recipe scaling, FEFO, partial cook | 5 | ⬜ |
| A16 | Cook stale/insufficient fails cleanly; replay safe | 5 | ⬜ |
| A17 | Analytics correctness | 6 | ⬜ |
| A18 | Auth hardening (local ✅; OIDC pending) | 1 / 7 | 🟨 |
| A19 | Mobile + desktop usability, keyboard, no overflow | 3+ | ⬜ (settings page checked at 375px) |
| A20 | PWA manifest, offline, no private caching | 3 | ⬜ |
| A21 | Toolbar/catalog safety and fallback | 7 | ⬜ |
| A22 | Backup → restore to separate DB | 8 | ⬜ |
| A23 | Production Compose exposure, secrets, images | 7 | ⬜ |
| A24 | Upgrade preserves data; generated client matches | 8 | ⬜ (0001→0002 upgrade on a real volume done) |
| A25 | Physical iPhone test | 8 | ⬜ |

## Open items carried forward

- [ ] Run the CI workflow once (needs a push, which needs owner approval)
- [ ] Re-check secret-file permissions on the Linux Heart host
- [ ] Revisit "no password rules" (DECISIONS D17) before any public exposure
- [ ] Create the baseline tag/branch and commit, when the owner approves
