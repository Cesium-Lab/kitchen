# Data model

PostgreSQL 15+ (developed on 17). Schema revision **0002**. All IDs are UUIDs with a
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

## Archival rules

- Archiving a location or category keeps existing product references; new references
  to archived rows are rejected (422).
- Archived products are hidden from lists unless `include_archived=true`, and can be
  restored (`POST .../restore`).
- From Checkpoint 2: archiving a location or product with active stock is rejected,
  and so is changing a product's `base_unit` once it has inventory history.

## Migrations

| Revision | Contents |
| -------- | -------- |
| `0001`   | Baseline; requires PostgreSQL ≥ 15. |
| `0002`   | Identity and catalog tables above. The downgrade **drops them and all their data**. |

Tests check fresh upgrade, stepwise upgrade with a downgrade/upgrade round trip,
and `alembic check` (models match migrations). The 0001 → 0002 upgrade was also run on
the persisted Compose volume (see IMPLEMENTATION_STATUS).
