# Architecture

Kitchen is a modular monolith: one React PWA, one FastAPI API, one PostgreSQL database
(spec §2). Features are code modules, not deployed services.

```text
browser ──HTTPS──> edge proxy (Caddy on Heart, later)
                     └─> web (nginx, :8080)  static assets + /api/* proxy
                           └─> api (uvicorn, :8000)  FastAPI
                                 └─> db (PostgreSQL 17, internal network only)
```

## Runtime boundaries

- **Same origin.** The browser only talks to `/api/v1/*` on the origin that served the app.
  Vite proxies it in development and nginx in containers. There is no CORS
  configuration because none is needed.
- **Networks (Compose).** `db` is only on `backend`, which is `internal: true`. `api` is on
  `backend` and `frontend`. `web` is only on `frontend` and is the only service that
  publishes a port, on loopback by default.
- **Startup order.** `db` healthy → `migrate` (`alembic upgrade head`, runs once, no
  restart) → `api` healthy (`/api/v1/health/ready`) → `web`.
- **Readiness.** `/health/live` is the process check. `/health/ready` returns 200 only when
  the database answers and its Alembic revision equals the code's migration head;
  otherwise 503. Responses never include versions or hostnames.

## Backend layout (`backend/app`)

| Module             | Role                                                                       |
| ------------------ | -------------------------------------------------------------------------- |
| `main.py`          | `create_app(settings, engine)` factory; `app.main:app` is created lazily   |
| `config.py`        | `Settings` (pydantic-settings), secret files, production safety checks     |
| `db.py`            | Engine/session factory, Alembic config, schema-revision check              |
| `errors.py`        | `ApiError`, `ErrorCode`, the §5.3 JSON error envelope handlers             |
| `observability.py` | JSON logs, request IDs, access log, `Cache-Control: no-store`, 500 handling |
| `api/v1/`          | Routers (`health` only at Checkpoint 0)                                    |
| `models/`          | SQLAlchemy `Base` with deterministic constraint naming                     |
| `cli/`             | `python -m app.cli check-config`, `export-openapi`                         |

Later checkpoints add `auth/`, `schemas/*`, `services/` (inventory, shopping, recipes,
analytics, units) and `integrations/` (product lookup, Cesium catalog), following the
spec's §2.2 layout.

## Frontend layout (`frontend/src`)

| Path         | Role                                                                          |
| ------------ | ----------------------------------------------------------------------------- |
| `platform/`  | Cesium shell: `AppShell`, `Toolbar`, `AppLauncher`, icon map, theme, catalog  |
| `app/`       | Router, layout, query client: wiring only                                     |
| `features/*` | Product modules. They import platform code only through `platform/index.ts`   |
| `api/`       | `schema.d.ts` generated from `backend/openapi.json`, plus the `openapi-fetch` client |
| `styles/`    | Tailwind v4 entry and `--cs-*` theme tokens (light/dark)                      |

The platform folder sits behind the `PlatformConfig` / `CesiumApp` contract (spec §9.1),
so a future shared `@cesium-lab/ui` package can replace it without touching features.

## Request handling

`RequestContextMiddleware` is the outermost layer. It assigns or propagates an
`X-Request-ID` and writes one JSON access line per request, containing method, route
template, status and latency. Raw paths and query strings are never logged. It also
adds `Cache-Control: no-store` and `nosniff` to every API response, and turns any
unhandled exception into a 500 envelope that carries the request ID. Domain errors
raise `ApiError`. Validation errors become `VALIDATION_ERROR` with field locations
only; submitted values are never echoed back.
