# Cesium Kitchen

Mobile-first kitchen inventory and planning PWA: what food you have and where, what to
use first, what to buy, what you can cook, and how much is wasted or spent.

**Status:** Kitchen v2 rewrite, **Checkpoint 3 (scanning & quick capture)**. You can sign
in, add groceries as packages (measured, rough estimates, or "no idea how much"), scan them
one at a time or as a whole batch, track leftovers with reminders, log campus food finds,
and see what to use soon on Home. Shopping comes next. Online barcode lookup is off until a
contact is configured (DECISIONS D29). The installable phone app and UI polish come last. Progress checklist: [docs/CHECKLIST.md](docs/CHECKLIST.md); details in
[docs/IMPLEMENTATION_STATUS.md](docs/IMPLEMENTATION_STATUS.md).
The full specification is `Cesium-Kitchen-Implementation-Spec.md`.

| Layer    | Stack                                                                      |
| -------- | -------------------------------------------------------------------------- |
| Frontend | React 19, TypeScript (strict), Vite, React Router, TanStack Query, Tailwind |
| Backend  | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2 (sync), Alembic, psycopg 3  |
| Database | PostgreSQL 17 (15+ required)                                                |
| Runtime  | Docker Compose: `db`, one-shot `migrate`, `api`, `web` (nginx)              |

## Prerequisites

- Python 3.12 and [uv](https://docs.astral.sh/uv/) 0.14+
- Node.js 22 LTS (npm 10)
- PostgreSQL 17 server tools for local tests (or Docker)
- Docker with Compose v2 for the containerised stack (optional for development)

On macOS with Homebrew: `brew install uv node@22 postgresql@17`. `node@22` and
`postgresql@17` are keg-only, so add them to `PATH`:

```bash
export PATH="/opt/homebrew/opt/node@22/bin:/opt/homebrew/opt/postgresql@17/bin:$PATH"
```

## Run with Docker Compose

```bash
make secrets                 # random dev secrets in ./secrets (git-ignored)
cp .env.example .env         # adjust if needed; no secrets go in .env
docker compose up --build -d # db -> migrate (once) -> api -> web
docker compose ps            # all services healthy; migrate "exited (0)"

# Create the first owner account and household (prompts for the password twice):
docker compose exec api python -m app.cli bootstrap-owner \
  --email you@example.test --display-name "You" --timezone America/Los_Angeles
docker compose exec api python -m app.cli seed-demo   # optional synthetic demo catalog

open http://localhost:8080
docker compose logs --tail 100 api
```

There is no default account and no sign-up page. More people are added with
`python -m app.cli add-member --household-id <id> --email … --display-name … [--role owner]`.
Passwords are read interactively, from `--password-file`, or from one line of stdin
(`--password-stdin`), never from arguments.

Only `web` publishes a port, bound to `127.0.0.1:${WEB_PORT:-8080}`. The database sits on
an internal network with no outside route. `docker compose down` keeps the database
volume; `docker compose down -v` **deletes it**. Run that only against a local dev stack.

On macOS, a Homebrew `docker` needs the Compose plugin and an engine, for example
`brew install docker docker-compose colima`, `colima start`, and
`{"cliPluginsExtraDirs": ["/opt/homebrew/lib/docker/cli-plugins"]}` in
`~/.docker/config.json`. Docker Desktop and OrbStack include both.

### Everyday commands

| Command | What it does |
| --- | --- |
| `make rebuild-web` | Rebuild and restart only the frontend. No database changes. |
| `make rebuild-api` | Rebuild and restart only the API, without migrations. If the new code adds a migration, the API reports "not ready" until you run `make update`. |
| `make update` | Back up, then rebuild everything and run migrations. |
| `make backup` | Back up the database to `backups/` (owner-only files): a `pg_dump`, its SHA-256, and a manifest with the schema revision and every table's row count. |
| `make backup-test` | Restore the newest backup into a separate, disposable database on the local PostgreSQL (`make db-start`), check the checksum, revision and every table count against the manifest, then drop it. The Compose database is only read. |
| `make ps` | Service health. |

These start Colima first when the Docker engine isn't running. To test a specific
backup: `scripts/restore-test.sh backups/<name>.dump`. Backups contain your household
data; `backups/` is git-ignored, so keep copies somewhere safe. Restoring over the live
database isn't scripted yet; that's Checkpoint 8's runbook.

## Develop without Docker

```bash
make install     # uv sync --locked + npm ci
make db-start    # disposable PostgreSQL in ./.local/pg on 127.0.0.1:55432
make dev-api     # migrates, then uvicorn --reload on 127.0.0.1:8000
make dev-web     # (second terminal) Vite on http://127.0.0.1:5173, proxies /api
```

- Create a local account once (uses `DATABASE_URL` from the Makefile defaults):

  ```bash
  cd backend && DATABASE_URL=postgresql+psycopg://kitchen@127.0.0.1:55432/kitchen_dev \
    uv run python -m app.cli bootstrap-owner --email you@example.test \
    --display-name You --timezone America/Los_Angeles
  ```

- API docs (development only): http://127.0.0.1:8000/api/v1/docs
- Health: `curl http://127.0.0.1:8000/api/v1/health/ready`
- `scripts/local-postgres.sh reset` wipes and recreates the local dev/test cluster.
  It only ever touches `./.local/pg`.

## Testing

```bash
make verify            # everything below
make lint-backend      # ruff check, ruff format --check, mypy --strict
make test-backend      # pytest + coverage (needs TEST_DATABASE_URL)
make lint-frontend     # eslint, tsc --noEmit, prettier --check
make test-frontend     # vitest + production build
make check-api-drift   # openapi.json and generated TS client match the code
make test-e2e          # Playwright: Chromium desktop + WebKit mobile (not part of verify)
```

E2E needs the local PostgreSQL (`make db-start`) and the browser engines, installed
once with `cd frontend && npx playwright install chromium webkit` (about 900 MB in
`~/Library/Caches/ms-playwright`). `scripts/e2e-api.sh` recreates a throwaway
`kitchen_e2e` database with a synthetic owner each run.

Backend integration tests run against real PostgreSQL. `TEST_DATABASE_URL` must point at
a server where the role may `CREATE DATABASE`. The Makefile defaults to the local
cluster from `make db-start`. Each run creates `kitchen_test_*` databases and drops
them afterwards. Tests clear all app configuration variables, so your real settings
are never read.

## API types

The frontend client is generated, never hand-written. After changing the API, run
`make openapi`. That rewrites `backend/openapi.json` and
`frontend/src/api/schema.d.ts`; commit both. CI fails when either is stale.

## Migrations

```bash
cd backend
uv run alembic revision -m "describe change"   # write upgrade/downgrade by hand
uv run alembic upgrade head
```

The app never calls `create_all`. In Compose, the `migrate` job runs once before the API
starts, and the API waits for it to succeed. Tests check stepwise upgrade, a round trip,
and that the models match the migrations.

## Repository layout

```text
backend/    FastAPI app (app/), Alembic migrations, tests (unit/, integration/)
frontend/   React PWA (src/platform = shared shell, src/features = product modules)
scripts/    local-postgres.sh
docs/       architecture, API, data model, security, decisions, implementation status
```

## License

No license has been chosen yet; the repository's existing visibility is unchanged. See
docs/DECISIONS.md.
