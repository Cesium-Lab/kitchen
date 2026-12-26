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
  `METHOD_NOT_ALLOWED` 405, `ALREADY_EXISTS` 409, `VALIDATION_ERROR` 422,
  `RATE_LIMITED` 429, `INTERNAL_ERROR` 500. Validation errors list field locations but
  never echo submitted values.
- **Caching:** every API response is `Cache-Control: no-store`.

## Endpoints (Checkpoint 1)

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

## Example: sign in and create a location

```bash
curl -c jar -H 'Origin: http://localhost:8080' -H 'Content-Type: application/json' \
  -d @login.json http://localhost:8080/api/v1/auth/login      # → {"csrf_token": "…", …}

curl -b jar -H 'Origin: http://localhost:8080' -H "X-CSRF-Token: $CSRF" \
  -H 'Content-Type: application/json' -d '{"name":"Fridge door","kind":"fridge"}' \
  http://localhost:8080/api/v1/households/$HID/locations       # → 201
```

Keep credentials in a file (`login.json`) rather than on the command line.
