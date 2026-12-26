# API

JSON over HTTP under `/api/v1`, same origin as the web app. The machine-readable
contract is [`backend/openapi.json`](../backend/openapi.json); the frontend's types
are generated from it (`make openapi`). In development, interactive docs live at
`http://127.0.0.1:8000/api/v1/docs`.

## Conventions

- **Auth:** session cookie from `POST /auth/login`. Unsafe methods also need
  `Origin` and `X-CSRF-Token` (see [SECURITY.md](SECURITY.md)).
- **Household scope:** business routes live under `/households/{household_id}`. A
  household you don't belong to, or another household's entity ID, returns 404.
- **Lists:** `{"items": [...], "next_cursor": "<opaque>" | null}`. `limit` defaults to 50
  (max 100). Pass `cursor` back to get the next page. Order is stable:
  `lower(name)`, then `id`.
- **Errors:** every non-2xx body is the §5.3 envelope:

  ```json
  {"error": {"code": "ALREADY_EXISTS", "message": "A location with this name already exists.",
             "details": {"field": "name"}, "request_id": "…"}}
  ```

  Codes in use: `NOT_AUTHENTICATED` 401, `FORBIDDEN` 403, `NOT_FOUND` 404,
  `METHOD_NOT_ALLOWED` 405, `ALREADY_EXISTS` / `HAS_INVENTORY` /
  `STALE_BATCH_VERSION` / `STALE_ITEM_VERSION` / `BATCH_NOT_ACTIVE` /
  `INSUFFICIENT_STOCK` / `IDEMPOTENCY_CONFLICT` / `CONFLICT` 409, `VALIDATION_ERROR` 422, `RATE_LIMITED` 429,
  `INTERNAL_ERROR` 500. Validation errors list field locations but never echo
  submitted values.
- **Quantities and money are decimal strings** (`"1.5"`, `"7.49"`); JSON numbers are
  rejected. Responses use the product's base unit with six decimals
  (`"1500.000000"`).
- **Stock mutations** (stock-in, consume, discard, move, correct) need an
  `Idempotency-Key: <uuid>` header. Retrying with the same key and body returns the
  original response (`Idempotent-Replayed: true`); the same key with a different body
  gets 409 `IDEMPOTENCY_CONFLICT`. Explicit actions also need `expected_version`.
- **Caching:** every API response is `Cache-Control: no-store`.

## Endpoints (Checkpoints 1–4)

| Method | Path | Notes |
| ------ | ---- | ----- |
| GET | `/health/live` | Process check. |
| GET | `/health/ready` | 200 when the DB is reachable and the schema is at head; else 503. |
| POST | `/auth/login` | `{email, password}` → `MeResponse` + cookie. 401 generic; 429 throttled. |
| POST | `/auth/logout` | 204; revokes the session. |
| GET | `/auth/me` | `{user, memberships[], csrf_token}`. |
| GET | `/households` | The caller's memberships. |
| GET / PATCH | `/households/{H}` | Settings; PATCH is owner-only (`name`, `timezone`, `currency`, `expiry_warning_days`). |
| GET / POST | `/households/{H}/locations` | `include_archived`, `limit`, `cursor`. Create `{name, kind}`. |
| PATCH / DELETE | `/households/{H}/locations/{id}` | Rename or change kind / archive (204, idempotent). |
| GET / POST | `/households/{H}/categories` | Same shape as locations, without `kind`. |
| PATCH / DELETE | `/households/{H}/categories/{id}` | |
| GET / POST | `/households/{H}/products` | Filters: `search` (name or brand, case-insensitive), `barcode` (any GTIN form), `category_id`, `include_archived`. |
| GET / PATCH / DELETE | `/households/{H}/products/{id}` | PATCH: omitted fields unchanged, explicit `null` clears. |
| POST | `/households/{H}/products/{id}/restore` | Un-archive. |
| GET | `/households/{H}/inventory` | One row per in-stock product: combined `measured_total`, `approx_packages` (to ¼, when a package size is set), counts, earliest expiry and bucket, packages in FEFO order. Filters: `search`, `category_id`, `location_id`, `expiry` (each repeatable, any-of), `sort=expiry\|name\|name_desc\|recent\|packages`. |
| GET / POST | `/households/{H}/batches` | List packages (`product_id`, `location_id`, `include_closed`) / stock-in. Stock-in body: `product_id`, `location_id`, `quantity_mode` measured\|unknown, `quantity` + `unit` (per package), `quantity_estimated` (default true), `package_count` (1–50, one batch each), `expires_on`, `kind` purchase\|initial_stock\|adjustment, `purchase_total` (split exactly across packages). |
| GET / PATCH | `/households/{H}/batches/{id}` | Package / edit `expires_on`, `opened_at`, `notes`, `quantity_estimated` (needs `expected_version`). |
| POST | `/households/{H}/batches/{id}/consume` | Exactly one of `quantity`+`unit`, `all_remaining`, or `close_unknown` (unknown-quantity packages). 409 on overdraw or a stale version. |
| POST | `/households/{H}/batches/{id}/discard` | Same shape plus optional `reason`; recorded as waste. |
| POST | `/households/{H}/batches/{id}/move` | `destination_location_id` with `all_remaining` or a partial `quantity`. Returns `{source, destination}`; the destination inherits dates and provenance. |
| POST | `/households/{H}/batches/{id}/correct` | `target_quantity`+`unit` or `remaining_fraction` ("0.5"), plus a required `reason`. |
| GET | `/households/{H}/events` | History, newest first: `batch_id`, `product_id`, `event_type` (repeatable), `occurred_from`/`occurred_to`. |
| GET | `/households/{H}/barcodes/{code}` | `format=ean_13\|ean_8\|upc_a\|upc_e`. Returns `status` local (saved product; no network), cached/provider (suggestion), not_found, disabled (lookup off, the default) or unavailable. 422 for a bad check digit or length. |
| POST | `/households/{H}/scan-sessions` | Open a batch scan. |
| GET / DELETE | `/households/{H}/scan-sessions/{id}` | Session with items / abandon. |
| POST | `/households/{H}/scan-sessions/{id}/items` | `{code, format?}`. The same code again increments `count`. Items are prefilled from the product (package size, else last stock-in; usual location, else last location). |
| PATCH / DELETE | `/households/{H}/scan-sessions/{id}/items/{item}` | Set `product_id`, `quantity`+`unit` or `quantity_mode: unknown`, `count`, `expires_on`, `location_id` / remove. |
| POST | `/households/{H}/scan-sessions/{id}/commit` | Idempotency-Key. All items must be `ready`. Stocks everything atomically and saves confirmed barcodes on products. |
| POST | `/households/{H}/leftovers` | Idempotency-Key. `{name, location_id, quantity_mode (default unknown), quantity?, unit?, expires_on?, remind_on?}`. Reuses the leftover product with that name. |
| GET | `/households/{H}/reminders` | `{today, due_count, due[], upcoming[]}`, active packages only, by household-local date. Snooze or clear with PATCH `/batches/{id}` `remind_on`. |
| GET / POST | `/households/{H}/food-finds` | `scope=upcoming\|recent` / create `{title, location_text, starts_at, ends_at?, notes?}`. |
| PATCH / DELETE | `/households/{H}/food-finds/{id}` | Edit or set `status` attended/dismissed / archive. |
| POST | `/households/{H}/food-finds/{id}/images` | multipart `file` (JPEG/PNG/WebP, ≤ 8 MB) → `{id, url, width, height}`. Re-encoded without metadata; at most 4 per find (409); 413 if too large; 422 if not a usable photo. |
| DELETE | `/households/{H}/food-finds/{id}/images/{image}` | Remove a photo (household only). |
| GET | `/food-find-images/{image}` | The JPEG. **Any signed-in user**; 401 when signed out (D37). |
| GET | `/households/{H}/dashboard` | Stock counts, expiry counts, up to 8 use-soon packages, due reminders, today's food finds, and up to 8 low-stock products (`low_stock`, `low_stock_count`). |
| GET / PUT / DELETE | `/households/{H}/products/{id}/threshold` | Low-stock alert. GET returns `{threshold (or null), stock, low}`. PUT `{min_quantity, unit, enabled}`, where `unit` is `package` (needs a package size) or a unit of the product's dimension. DELETE removes it. |
| GET | `/households/{H}/thresholds` | Every product with an alert, by name, with stock and `low`. |
| GET / POST | `/households/{H}/shopping-lists` | Active lists, oldest first (the first is the default); `include_archived`. Create `{name}`. |
| GET / PATCH / DELETE | `/households/{H}/shopping-lists/{id}` | List with open and ticked `items` plus up to 20 `recently_purchased` / rename / archive (keeps history). |
| POST | `/households/{H}/shopping-lists/{id}/items` | `{label?, product_id?, quantity?, unit?, notes?}`, where `unit` may be `package`. A product already open on the list returns 409 `ALREADY_EXISTS` with `item_id`. |
| PATCH / DELETE | `/households/{H}/shopping-lists/{id}/items/{item}` | PATCH needs `expected_version` (409 `STALE_ITEM_VERSION`); fields `label`, `product_id` (null unlinks), `quantity`+`unit` (null clears), `notes`, `checked`. Ticking never changes stock. Bought items return 409. DELETE removes, or hides an item with purchase history. |
| GET | `/households/{H}/shopping-lists/{id}/suggestions` | Low-stock products still short after every active list's open and ticked items (§7.1); `suggested` rounds up to whole packages; `confidence: incomplete` when unknown-amount packages exist. Never edits a list. |
| POST | `/households/{H}/shopping-lists/{id}/checkout` | Idempotency-Key. `{merchant?, purchased_at?, lines[]}`. Each line has `shopping_item_id`, `expected_version`, `stock` (false only for free-text items), `product_id` (resolves free text), `location_id`, `quantity_mode`, `quantity`+`unit` per package, `package_count`, `expires_on`, `purchase_total`, `currency`, `mark_complete`. All or nothing. Returns `{receipt_id, batches, event_ids, items}`. |
| GET | `/households/{H}/purchases` | Shopping trips, newest first: lines, `recorded_total` (recorded spend only), `priced_line_count` / `line_count`. |

## Example: sign in and create a location

```bash
curl -c jar -H 'Origin: http://localhost:8080' -H 'Content-Type: application/json' \
  -d @login.json http://localhost:8080/api/v1/auth/login      # → {"csrf_token": "…", …}

curl -b jar -H 'Origin: http://localhost:8080' -H "X-CSRF-Token: $CSRF" \
  -H 'Content-Type: application/json' -d '{"name":"Fridge door","kind":"fridge"}' \
  http://localhost:8080/api/v1/households/$HID/locations       # → 201
```

Keep credentials in a file (`login.json`) rather than on the command line.
