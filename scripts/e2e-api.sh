#!/usr/bin/env bash
# Start the API for Playwright against a fresh, disposable, seeded database.
# Synthetic data and credentials only. Requires the local PostgreSQL from
# scripts/local-postgres.sh (or E2E_ADMIN_URL pointing at another disposable server).
set -euo pipefail
umask 077
export LC_ALL="${LC_ALL:-C}"

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PORT="${E2E_API_PORT:-8001}"
WEB_ORIGIN="${E2E_WEB_ORIGIN:-http://127.0.0.1:5174}"
PG_PORT="${KITCHEN_PG_PORT:-55432}"
DB="kitchen_e2e"
# Synthetic E2E credentials; mirrored in frontend/e2e/fixtures.ts.
E2E_EMAIL="e2e-owner@example.test"
E2E_PASSWORD="e2e synthetic password"

for candidate in /opt/homebrew/opt/postgresql@17/bin /usr/local/opt/postgresql@17/bin /usr/lib/postgresql/17/bin; do
  [[ -x "$candidate/psql" ]] && PATH="$candidate:$PATH" && break
done
"$ROOT/scripts/local-postgres.sh" start >/dev/null
psql -h 127.0.0.1 -p "$PG_PORT" -U kitchen -d postgres -qc "DROP DATABASE IF EXISTS $DB WITH (FORCE)"
psql -h 127.0.0.1 -p "$PG_PORT" -U kitchen -d postgres -qc "CREATE DATABASE $DB"

cd "$ROOT/backend"
export APP_ENV=test
export DATABASE_URL="postgresql+psycopg://kitchen@127.0.0.1:$PG_PORT/$DB"
export PUBLIC_BASE_URL="$WEB_ORIGIN"
export ALLOWED_HOSTS="127.0.0.1,localhost"
export SESSION_COOKIE_SECURE=false
export APP_LOG_LEVEL=WARNING

uv run alembic upgrade head >/dev/null
printf '%s\n' "$E2E_PASSWORD" | uv run python -m app.cli bootstrap-owner \
  --email "$E2E_EMAIL" --display-name "E2E Owner" --household-name "E2E Kitchen" \
  --timezone America/Los_Angeles --password-stdin >/dev/null
uv run python -m app.cli seed-demo >/dev/null
exec uv run uvicorn app.main:app --host 127.0.0.1 --port "$PORT"
