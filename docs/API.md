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
  `STALE_BATCH_VERSION` / `BATCH_NOT_ACTIVE` / `INSUFFICIENT_STOCK` /
  `IDEMPOTENCY_CONFLICT` 409, `VALIDATION_ERROR` 422, `RATE_LIMITED` 429,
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

## Endpoints (Checkpoints 1–2)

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
| GET | `/households/{H}/inventory` | One row per in-stock product: combined `measured_total`, `approx_packages` (to ¼, when a package size is set), counts, earliest expiry and bucket, packages in FEFO order. Filters: `search`, `category_id`, `location_id`, `expiry` (repeatable bucket), `sort=expiry\|name`. |
| GET / POST | `/households/{H}/batches` | List packages (`product_id`, `location_id`, `include_closed`) / stock-in. Stock-in body: `product_id`, `location_id`, `quantity_mode` measured\|unknown, `quantity` + `unit` (per package), `quantity_estimated` (default true), `package_count` (1–50, one batch each), `expires_on`, `kind` purchase\|initial_stock\|adjustment, `purchase_total` (split exactly across packages). |
| GET / PATCH | `/households/{H}/batches/{id}` | Package / edit `expires_on`, `opened_at`, `notes`, `quantity_estimated` (needs `expected_version`). |
| POST | `/households/{H}/batches/{id}/consume` | Exactly one of `quantity`+`unit`, `all_remaining`, or `close_unknown` (unknown-quantity packages). 409 on overdraw or a stale version. |
| POST | `/households/{H}/batches/{id}/discard` | Same shape plus optional `reason`; recorded as waste. |
| POST | `/households/{H}/batches/{id}/move` | `destination_location_id` with `all_remaining` or a partial `quantity`. Returns `{source, destination}`; the destination inherits dates and provenance. |
| POST | `/households/{H}/batches/{id}/correct` | `target_quantity`+`unit` or `remaining_fraction` ("0.5"), plus a required `reason`. |
| GET | `/households/{H}/events` | History, newest first: `batch_id`, `product_id`, `event_type` (repeatable), `occurred_from`/`occurred_to`. |

## Example: sign in and create a location

```bash
curl -c jar -H 'Origin: http://localhost:8080' -H 'Content-Type: application/json' \
  -d @login.json http://localhost:8080/api/v1/auth/login      # → {"csrf_token": "…", …}

curl -b jar -H 'Origin: http://localhost:8080' -H "X-CSRF-Token: $CSRF" \
  -H 'Content-Type: application/json' -d '{"name":"Fridge door","kind":"fridge"}' \
  http://localhost:8080/api/v1/households/$HID/locations       # → 201
```

Keep credentials in a file (`login.json`) rather than on the command line.
