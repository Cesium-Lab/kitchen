# Security

Status as of Checkpoint 1. OIDC, the production Compose file and reverse-proxy hardening
arrive in Checkpoint 7.

## Authentication (local mode)

- **No default account and no self-sign-up.** Accounts are created only by an operator
  with `python -m app.cli bootstrap-owner` (first owner and household) or `add-member`.
  Passwords come from an interactive prompt, `--password-file`, or one line of stdin
  (`--password-stdin`). They are never accepted as command-line arguments, which would
  leak into shell history and `ps`.
- **Password storage:** Argon2id via `argon2-cffi` (t=3, m=64 MiB, p=4, the RFC 9106
  low-memory profile). Hashes are upgraded on login if parameters change. No strength
  rules, by owner decision (DECISIONS D17): any non-empty password up to 1024
  characters. The cap stops oversized inputs from tying up the server while hashing.
- **Generic failures:** unknown email, wrong password, inactive account and SSO-only
  account all return the same 401 `Email or password is incorrect.` A dummy hash is
  verified for unknown users so timing does not reveal whether an account exists.
- **Throttling:** 5 failures per account and 20 per client address within 15 minutes give
  429 `RATE_LIMITED` with `Retry-After` (all configurable). A successful login clears the
  account counter. Counters live **in memory, per API process**: the deployment runs one
  API process, and restarting the API resets them.
- **Client address:** uvicorn honours `X-Forwarded-For` only from `FORWARDED_ALLOW_IPS`
  (`TRUSTED_PROXY_CIDRS` in `.env`). The web container overwrites, not appends, that
  header with the real peer address.
- **No password reset** over any unauthenticated route. An operator resets passwords
  out of band (CLI support for this comes later).

## Sessions

- Opaque random token (`secrets.token_urlsafe(32)`) in a cookie. Only its SHA-256 is
  stored (`sessions.token_hash`).
- Cookie flags: `HttpOnly`, `SameSite=Lax`, `Path=/`, host-only (no `Domain`). With
  `SESSION_COOKIE_SECURE=true` (required in production) it is also `Secure`, and is
  named `__Host-kitchen_session` so browsers enforce those properties.
- Lifetime: 14 days idle (`last_seen_at`, refreshed at most every 5 minutes) and 30 days
  absolute. Both are configurable.
- Rotation: logging in revokes any session presented with the login request. Logout
  revokes the session server-side. Deactivating a user (`users.active = false`) ends
  all of their sessions on the next request.
- Tokens never appear in URLs, `localStorage`, or logs.

## CSRF

- Unsafe methods (POST/PUT/PATCH/DELETE) on authenticated routes require **both**:
  1. an `Origin` header in the trusted set: the origin of `PUBLIC_BASE_URL`,
     `TRUSTED_ORIGINS_EXTRA`, and in development the Vite dev server; and
  2. `X-CSRF-Token` equal to `HMAC-SHA256(session secret, session id)`. The frontend
     gets it from `/auth/me` or the login response and keeps it in memory only.
- Login (no session yet) requires the trusted `Origin` and a JSON body. A cross-site
  HTML form can send neither without a CORS preflight, and preflights are never
  granted because there is no CORS configuration.
- The session secret comes from `SESSION_SECRET_FILE` (required in production; at least
  32 random bytes and not a placeholder). Outside production, a missing file means a
  random per-process key, so CSRF tokens change on restart and clients refetch them.

## Authorization

| Capability                                               | Owner | Member |
| -------------------------------------------------------- | :---: | :----: |
| Read household settings                                  |   ✓   |   ✓    |
| Change household name, time zone, currency, expiry days  |   ✓   |   —    |
| Manage locations, categories, products (later: stock, shopping, recipes) | ✓ | ✓ |
| Manage members                                           | CLI only for now | — |

- Every household route resolves `/households/{household_id}` against the caller's
  memberships first. A household you don't belong to returns **404**, exactly like one
  that doesn't exist.
- Every nested ID (location, category, product) is looked up with
  `household_id = <path household>`, so another household's IDs are also 404.
  References in request bodies (`category_id`, `default_location_id`) get the same
  check.
- Defence in depth: catalog children use composite foreign keys `(household_id, id)`,
  so the database itself rejects cross-household references.
- Tests: `tests/integration/test_authorization.py` checks 401 for every non-public
  operation (enumerated from OpenAPI so new routes cannot be missed), and 404 for
  foreign IDs in paths, nested paths and request bodies.

## External lookup (Open Food Facts)

Off by default (`PRODUCT_LOOKUP_ENABLED=false`; enabling it requires
`PRODUCT_LOOKUP_CONTACT`). When on:
- **Fixed endpoint:** a fixed HTTPS origin; only digits are interpolated into the path,
  with a 3 s timeout and a 256 KiB response cap.
- **Minimal data:** each request carries only the barcode and the app's User-Agent
  with the configured contact. Never household IDs, inventory or user data.
- **Untrusted results:** responses are parsed defensively (control characters
  stripped, lengths capped) and stored only as public metadata in
  `product_lookup_cache`. They're only suggestions the user must confirm. Quantity,
  expiry, allergens and nutrition are never inferred.
- **Rate limit:** 30 lookups per minute per household. Any failure degrades to manual
  naming.

## Food-find photos (D37)

- **Who can view:** any signed-in user, by URL; signed-out requests get 401. This is a
  deliberate exception to household isolation that the owner asked for, and it
  covers only the image bytes. Adding and deleting photos stay household-scoped (404
  across households, CSRF required).
- **Processing:** every upload is decoded and re-encoded server-side as a JPEG with
  no metadata, which removes GPS and camera details. Only JPEG/PNG/WebP are accepted,
  so no SVG. Decompression bombs are refused, the longest edge is capped at 1600 px,
  and uploads are capped at 8 MB (nginx allows 9 MB on that path only).
- **Serving:** `image/jpeg` with `nosniff`, `Content-Security-Policy: default-src
  'none'` and `Cache-Control: no-store`.

## Camera

The camera starts only after a user gesture, prefers the rear camera, decodes retail
symbologies (EAN-13/8, UPC-A/E) on the device, and stops every track on Stop, single-scan
completion, navigation or unmount. No images leave the device. Production needs HTTPS,
because browsers only allow cameras in secure contexts.

## Logging

Access logs record method, **route template**, status, latency and request ID. They
never contain raw paths, query strings, bodies, cookies, emails or passwords. Auth
events log only `login succeeded / failed / throttled`. A test checks that the password,
email, session token and CSRF token never appear in log records.

## Known limitations

- Login throttling is per process and in memory (see above).
- OIDC/SSO is not implemented yet (Checkpoint 7).
- Production hardening (HSTS, proxy header trust, the production Compose file) is
  Checkpoint 7.
