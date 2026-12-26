#!/usr/bin/env bash
# Disposable local PostgreSQL for development and tests without Docker.
# Data lives in ./.local/pg (git-ignored); listens on 127.0.0.1 only.
#   scripts/local-postgres.sh start|stop|status|reset
set -euo pipefail
umask 077
# PostgreSQL refuses to start when the process locale is unset ("postmaster became
# multithreaded during startup"); the cluster uses the C locale anyway.
export LC_ALL="${LC_ALL:-C}"

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DATA_DIR="${KITCHEN_PG_DATA:-$ROOT/.local/pg}"
PORT="${KITCHEN_PG_PORT:-55432}"
ROLE="kitchen"

if ! command -v pg_ctl >/dev/null 2>&1; then
  for candidate in /opt/homebrew/opt/postgresql@17/bin /usr/local/opt/postgresql@17/bin /usr/lib/postgresql/17/bin; do
    if [[ -x "$candidate/pg_ctl" ]]; then PATH="$candidate:$PATH"; break; fi
  done
fi
command -v pg_ctl >/dev/null 2>&1 || { echo "pg_ctl not found; install PostgreSQL 17 client/server tools" >&2; exit 1; }

start() {
  if [[ ! -f "$DATA_DIR/PG_VERSION" ]]; then
    mkdir -p "$DATA_DIR"
    # Trust auth is acceptable only because the server listens on loopback with no
    # Unix socket, and holds synthetic development/test data.
    initdb -D "$DATA_DIR" -U "$ROLE" --auth=trust -E UTF-8 --locale=C >/dev/null
  fi
  if pg_ctl -D "$DATA_DIR" status >/dev/null 2>&1; then
    echo "already running on 127.0.0.1:$PORT"
  else
    pg_ctl -D "$DATA_DIR" -l "$DATA_DIR/server.log" -w \
      -o "-p $PORT -c listen_addresses=127.0.0.1 -c unix_socket_directories=''" start >/dev/null
    echo "started on 127.0.0.1:$PORT"
  fi
  if ! psql -h 127.0.0.1 -p "$PORT" -U "$ROLE" -d postgres -tAc \
      "SELECT 1 FROM pg_database WHERE datname='kitchen_dev'" | grep -q 1; then
    createdb -h 127.0.0.1 -p "$PORT" -U "$ROLE" kitchen_dev
  fi
  echo "DATABASE_URL=postgresql+psycopg://$ROLE@127.0.0.1:$PORT/kitchen_dev"
  echo "TEST_DATABASE_URL=postgresql+psycopg://$ROLE@127.0.0.1:$PORT/postgres"
}

case "${1:-}" in
  start) start ;;
  stop) pg_ctl -D "$DATA_DIR" -w stop ;;
  status) pg_ctl -D "$DATA_DIR" status ;;
  reset)
    pg_ctl -D "$DATA_DIR" -w stop >/dev/null 2>&1 || true
    [[ "$DATA_DIR" == "$ROOT/.local/pg" ]] || { echo "refusing to delete custom KITCHEN_PG_DATA" >&2; exit 1; }
    rm -rf -- "$DATA_DIR"
    start
    ;;
  *) echo "usage: $0 start|stop|status|reset" >&2; exit 2 ;;
esac
