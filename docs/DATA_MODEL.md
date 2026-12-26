# Data model

PostgreSQL 15+ (developed on 17). Schema revision **0009**. All IDs are UUIDs with a
`gen_random_uuid()` default. Timestamps are `timestamptz` in UTC. Nothing is
hard-deleted: catalog rows are archived with `archived_at`.

## Identity

| Table               | Notes |
| ------------------- | ----- |
| `users`             | `login_email` is unique and must be stored lower-cased and trimmed (CHECK). `password_hash` (Argon2id) is NULL for SSO-only users. `(issuer, external_subject)` is unique and both-or-neither (CHECK). Each user needs an email or an external subject. `active` gates login and existing sessions. |
| `households`        | `timezone` is an IANA name (validated in the app). `currency` matches `^[A-Z]{3}$` (default `USD`). `expiry_warning_days` is 0–60 (default 7). |
| `household_members` | PK `(household_id, user_id)`; `role` is `owner` or `member`. |
| `sessions`          | `token_hash` (SHA-256 hex, unique), `created_at`, `expires_at` (absolute), `last_seen_at` (idle), `revoked_at`. |

## Catalog (household-scoped)

Each table has `household_id NOT NULL` and `UNIQUE (household_id, id)`. Children
reference parents through composite foreign keys, so a row can only point at a parent
in the same household.

| Table        | Notes |
| ------------ | ----- |
| `categories` | `name` is trimmed and non-empty (CHECK); unique per household on `lower(name)`. |
| `locations`  | Like categories, plus `kind` ∈ fridge/freezer/pantry/counter/other. |
| `products`   | `base_unit` ∈ each/g/ml. `barcode` is canonical GTIN-14 (`^[0-9]{14}$`), unique per household **including archived rows** (partial unique index `WHERE barcode IS NOT NULL`) so a restore never collides. `category_id` → `categories (household_id, id)`; `default_location_id` → `locations (household_id, id)`. `source` ∈ manual/open_food_facts. Indexed on `(household_id, lower(name))`. |

### Barcodes

`app/services/barcodes.py` accepts EAN-8, UPC-A, EAN-13 and GTIN-14. It strips spaces
and hyphens, accepts ASCII digits only, checks the GS1 check digit, and left-pads to 14
digits. So UPC-A `036000291452` and EAN-13 `0036000291452` both become
`00036000291452` and match one product. UPC-E expansion comes with the scanner
(Checkpoint 3). Produce and unlabelled items simply have no barcode; GTINs are never
fabricated.

## Inventory (Checkpoint 2)

| Table | Notes |
| ----- | ----- |
| `inventory_batches` | One **package** of a product in one location. `quantity_mode` measured/unknown; `quantity_remaining` NUMERIC(18,6) in the product's base unit; `quantity_estimated` (rough vs weighed/counted); `status` active/depleted/discarded/closed; `purchased_at`, `expires_on` (DATE), `opened_at`, `origin_batch_id` (provenance for moves/splits), `version`, `notes`. One CHECK enforces the row-local rules: unknown ⇒ NULL amount and not estimated; measured and active ⇒ amount > 0; measured and not active ⇒ amount = 0. Composite FKs to products, locations and the origin batch. Indexes: (household, status, expires_on), (household, product, status), (household, location, status). |
| `stock_events` | Append-only ledger (a trigger rejects UPDATE/DELETE). `event_type` is one of stock_in, consume, waste, correct, move_in, move_out, unknown_close. `delta` is signed (removals negative) and NULL for unknown-quantity activity, with `unit` NULL in step. `previous_quantity` and `resulting_quantity` record the state; `correct` requires a `reason`. `related_event_group` pairs move_out/move_in and groups multi-package stock-ins. `recipe_cook_id` is reserved (FK in Checkpoint 5). |
| `purchase_lines` | The **only** source of spending: one per purchased package (UNIQUE `batch_id`); `recorded_total` NUMERIC(14,2) and `currency` are both set or both NULL. Indexed on (household, occurred_at). |
| `idempotency_records` | PK (household, actor, operation, key); `request_hash`; stored `response_status`/`response_json`; `created_at` (purge after ≥ 30 days). |
| `products` (added) | `package_quantity` (> 0, base unit, user-entered) and `package_label` (e.g. "bag"), used only to show "about 1½ bags". |

### Invariants checked by tests

- Each measured batch's `quantity_remaining` equals the sum of its event deltas.
- Moves keep the product total; their two events sum to zero and share a group.
- Concurrent writers serialise on `SELECT … FOR UPDATE`; a writer holding a stale
  `expected_version` gets 409 instead of overwriting.

## Capture (Checkpoint 3)

| Table | Notes |
| ----- | ----- |
| `products` (added) | `kind` ingredient/leftover (CHECK). Leftovers are ordinary products and stock. |
| `inventory_batches` (added) | `remind_on` DATE (optional in-app reminder; partial index for active rows with a date); `recipe_cook_id` (leftover origin; FK in Checkpoint 5). Both are inherited on moves. |
| `product_lookup_cache` | PK `normalized_barcode` (GTIN-14); `source`; `status` found/not_found; `metadata` JSONB (name, brand, printed quantity text, source ref: public data only); `fetched_at`, `expires_at`. No household columns. |
| `scan_sessions` | Household-scoped batch scan; `status` open/committed/abandoned; `actor_user_id`; `committed_at`. |
| `scan_session_items` | `raw_code`, `normalized_barcode`, optional `product_id` / `location_id` (composite FKs), `candidate` JSONB (provider suggestion), `quantity_mode`, per-package `quantity` (base unit, > 0), `quantity_estimated`, `expires_on`, `count` 1–50, `sort_order`. Nothing here is inventory until commit. |
| `food_find_images` | Up to 4 per find (enforced in the API). `food_find_id` → `food_finds (household_id, id)`; `content_type` image/jpeg only; `data` BYTEA (re-encoded, no metadata, ≤ 1600 px, `byte_size` ≤ 3 MiB); `width`, `height`, `sha256`, `created_by`. Viewable by any signed-in user by ID (D37). |
| `food_finds` | `title`, `location_text`, `starts_at`, optional `ends_at` (≥ start), `notes`, `status` upcoming/attended/dismissed, `created_by`, `archived_at`. Never creates stock. "Over" means `COALESCE(ends_at, starts_at + 3 h)` has passed. |

## Shopping (Checkpoint 4)

| Table | Notes |
| ----- | ----- |
| `stock_thresholds` | "Keep at least" per product: UNIQUE (household, product); `min_quantity` > 0 in the product's base unit; `display_unit` (`package` or an input unit) remembers how it was entered; `enabled`. None by default. |
| `shopping_lists` | `name`, `status` active/archived, `created_by` (NULL for the list created with the household). One default list per household (D40). |
| `shopping_items` | `list_id` and optional `product_id` (composite FKs); `label`; `target_quantity` (> 0, base unit) with `unit` each/g/ml and `display_unit`, all three set or all NULL; `purchased_quantity` (NULL, or > 0 and ≤ target); `status` open/checked/purchased/removed; `notes`; `version`; `created_by`; `purchased_at`. Ticking (`checked`) never changes stock. Items with purchase history are never deleted (`removed`). |
| `purchase_receipts` | One per checkout (a shopping trip): `merchant`, `occurred_at`, `actor_user_id`, `updated_at` (0009; editable store and date). Not OCR. |
| `purchase_receipt_images` | Receipt photos (0009): `receipt_id` → `purchase_receipts (household_id, id)`; JPEG only, re-encoded without metadata, ≤ 2400 px, ≤ 3 MiB; at most 6 per trip (API). Household members only. |
| `purchase_lines` (changed) | Added `receipt_id` and `shopping_item_id` (composite FKs) and `label`. `batch_id` is now nullable for "bought, don't stock" lines, which carry the item label instead (CHECK: a batch or a label). Still one line per purchased package. |

## Recipes (Checkpoint 5)

| Table | Notes |
| ----- | ----- |
| `recipes` | `title`, `description`, `base_servings` NUMERIC(8,2) > 0, `yield_text` (e.g. "¾ cup"), `instructions`, `tags` text[], `cuisine` (≤ 40, nullable) and `flavors` text[] (0008, D45), `total_minutes` (1–10080), `source` manual/starter with `source_ref` (starter slug), `archived_at`, `version`. Index on (household, lower(title)). |
| `recipe_ingredients` | `recipe_id`, optional `product_id` and `linked_recipe_id` (composite FKs; no self-link), `label`, `note`, `quantity` (> 0) + `unit` (input unit, both or neither, stored as written), `optional`, `sort_order`. Replaced as a whole on edit. |
| `recipe_cooks` | `recipe_id`, `recipe_version`, `servings`, `mode` complete/partial, `actor_user_id`, `cooked_at`, `snapshot` JSONB (lines, requirements, allocations, acknowledged past-date packages, not-deducted items). |
| `inventory_batches.recipe_cook_id`, `stock_events.recipe_cook_id` | Now FKs to `recipe_cooks (household_id, id)`. Cook deductions are `consume` events with the cook ID; leftovers can point at the cook they came from. |

Starter recipes are bundled data (`backend/app/data/starter_recipes.json`), not tables (D42).

## Archival rules

- Archiving a location or category keeps existing product references; new references
  to archived rows are rejected (422).
- Archived products are hidden from lists unless `include_archived=true`, and can be
  restored (`POST .../restore`).
- Archiving a location or product with active stock is rejected (409
  `HAS_INVENTORY`), and so is changing a product's `base_unit` once it has any
  inventory history, or while it has a low-stock threshold or open shopping-list
  amounts (those are stored in the old unit). A product's stock-in takes a `FOR SHARE` lock on the product and a
  unit change takes `FOR UPDATE`, so the two can't race.

## Migrations

| Revision | Contents |
| -------- | -------- |
| `0001`   | Baseline; requires PostgreSQL ≥ 15. |
| `0002`   | Identity and catalog tables above. The downgrade **drops them and all their data**. |
| `0003`   | Inventory tables, append-only trigger, product package size. The downgrade **drops all inventory history**. |
| `0004`   | Lookup cache, scan sessions, food finds; `products.kind`, `batches.remind_on` / `recipe_cook_id`. The downgrade drops those tables and reminder dates. |
| `0005`   | `food_find_images`. The downgrade drops all photos. |
| `0009`   | `purchase_receipt_images`, `purchase_receipts.updated_at`. The downgrade drops all receipt photos. |
| `0008`   | `recipes.cuisine` and `recipes.flavors` (additive). The downgrade drops both columns. |
| `0007`   | Recipes, ingredients, cook records; FKs from packages and stock events to cooks. The downgrade drops recipes and cook history. |
| `0006`   | Thresholds, shopping lists and items, purchase receipts; purchase-line links and untracked lines; a default list for every household. The downgrade drops the shopping tables and deletes untracked purchase lines. |

Tests check fresh upgrade, stepwise upgrade with a downgrade/upgrade round trip,
and `alembic check` (models match migrations). Every upgrade (0001 → … → 0009)
was also run on the persisted Compose volume, each since 0003 after a `pg_dump` backup
(see IMPLEMENTATION_STATUS).
