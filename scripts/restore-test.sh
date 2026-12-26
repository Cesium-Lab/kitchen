#!/usr/bin/env bash
# Prove a backup restores (spec §13.1, A22), without touching the original.
#
#   scripts/restore-test.sh [backups/<name>.dump]   # default: newest dump in $BACKUP_DIR
#
# 1. Verifies the checksum (if a .sha256 file exists).
# 2. Restores into a separate, disposable database on the local PostgreSQL
#    (scripts/local-postgres.sh, 127.0.0.1:55432), never into the Compose database.
# 3. Compares the schema revision and the exact row count of every table with the
#    backup's manifest (.json from scripts/backup.sh). Older dumps without a manifest
#    are restored and summarised, but can't be compared.
# 4. Drops the disposable database (set KEEP_RESTORE=1 to keep it for inspection).
# Prints table names and counts only, never data.
set -euo pipefail
umask 077
export LC_ALL="${LC_ALL:-C}"

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DIR="${BACKUP_DIR:-$ROOT/backups}"
PG_PORT="${KITCHEN_PG_PORT:-55432}"
TARGET_DB="kitchen_restore_test"

for candidate in /opt/homebrew/opt/postgresql@17/bin /usr/local/opt/postgresql@17/bin /usr/lib/postgresql/17/bin; do
  [[ -x "$candidate/pg_restore" ]] && PATH="$candidate:$PATH" && break
done
command -v pg_restore >/dev/null || { echo "pg_restore not found (install PostgreSQL 17)" >&2; exit 1; }

DUMP="${1:-}"
if [[ -z "$DUMP" ]]; then
  DUMP="$(ls -t "$DIR"/*.dump 2>/dev/null | head -1 || true)"
  [[ -n "$DUMP" ]] || { echo "no dumps in $DIR (run: make backup)" >&2; exit 1; }
fi
[[ -s "$DUMP" ]] || { echo "not found or empty: $DUMP" >&2; exit 1; }
MANIFEST="${DUMP%.dump}.json"
echo "restore test: ${DUMP#"$ROOT"/}"

# 1. Checksum.
if [[ -f "$DUMP.sha256" ]]; then
  if command -v sha256sum >/dev/null; then check() { sha256sum -c --status "$@"; }
  else check() { shasum -a 256 -c --status "$@"; }; fi
  (cd "$(dirname "$DUMP")" && check "$(basename "$DUMP").sha256") \
    || { echo "FAIL: checksum mismatch" >&2; exit 1; }
  echo "  checksum: ok"
else
  echo "  checksum: none recorded (older backup)"
fi
pg_restore -l "$DUMP" >/dev/null || { echo "FAIL: not a readable pg_dump archive" >&2; exit 1; }

# 2. Restore into a disposable database.
"$ROOT/scripts/local-postgres.sh" start >/dev/null
psql_admin() { psql -h 127.0.0.1 -p "$PG_PORT" -U kitchen -d postgres -X -q -v ON_ERROR_STOP=1 "$@"; }
cleanup() {
  [[ "${KEEP_RESTORE:-0}" == 1 ]] && { echo "  kept database $TARGET_DB on 127.0.0.1:$PG_PORT"; return; }
  psql_admin -c "DROP DATABASE IF EXISTS $TARGET_DB WITH (FORCE)" >/dev/null 2>&1 || true
}
trap cleanup EXIT
psql_admin -c "DROP DATABASE IF EXISTS $TARGET_DB WITH (FORCE)"
psql_admin -c "CREATE DATABASE $TARGET_DB"
pg_restore -h 127.0.0.1 -p "$PG_PORT" -U kitchen -d "$TARGET_DB" \
  --no-owner --no-acl --exit-on-error "$DUMP"
echo "  restored into $TARGET_DB (separate local server)"

# 3. Compare with the manifest.
COUNTS_SQL="SELECT json_build_object(
  'revision', (SELECT version_num FROM alembic_version),
  'tables', (SELECT json_object_agg(t.table_name, (xpath('/row/c/text()', query_to_xml(
      format('SELECT count(*) AS c FROM public.%I', t.table_name), false, true, '')))[1]::text::bigint
      ORDER BY t.table_name)
    FROM information_schema.tables t
    WHERE t.table_schema = 'public' AND t.table_type = 'BASE TABLE'))"
restored="$(psql -h 127.0.0.1 -p "$PG_PORT" -U kitchen -d "$TARGET_DB" -X -At -v ON_ERROR_STOP=1 -c "$COUNTS_SQL")"

python3 - "$MANIFEST" "$restored" <<'PY'
import json, os, sys
manifest_path, restored = sys.argv[1], json.loads(sys.argv[2])
tables = restored["tables"] or {}
print(f"  revision: {restored['revision']}; {len(tables)} tables, {sum(tables.values())} rows")
if not os.path.exists(manifest_path):
    print("  manifest: none (older backup); restore succeeded but counts can't be compared")
    sys.exit(0)
source = json.load(open(manifest_path))["source"]
problems = []
if source["revision"] != restored["revision"]:
    problems.append(f"revision {restored['revision']} != {source['revision']}")
for name in sorted(set(source["tables"]) | set(tables)):
    want, got = source["tables"].get(name), tables.get(name)
    if want != got:
        problems.append(f"{name}: expected {want}, restored {got}")
if problems:
    print("FAIL:", *problems, sep="\n  ", file=sys.stderr)
    sys.exit(1)
print(f"  manifest: revision and all {len(tables)} table counts match")
PY
echo "restore test: PASS"
