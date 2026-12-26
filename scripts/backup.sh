#!/usr/bin/env bash
# Back up the Compose database (spec §13.1, A22).
#
#   scripts/backup.sh [label]        # label defaults to "manual"
#
# Writes three owner-only files to $BACKUP_DIR (default ./backups):
#   <label>-<UTC time>.dump          pg_dump custom format
#   <label>-<UTC time>.dump.sha256   checksum of the dump
#   <label>-<UTC time>.json          manifest: schema revision and exact row counts
# The manifest lets scripts/restore-test.sh prove a restore is complete.
# Read-only against the database. Never prints data.
set -euo pipefail
umask 077

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
LABEL="${1:-manual}"
[[ "$LABEL" =~ ^[A-Za-z0-9_-]{1,40}$ ]] || { echo "label: letters, digits, - or _ only" >&2; exit 2; }
DIR="${BACKUP_DIR:-$ROOT/backups}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
BASE="$DIR/$LABEL-$STAMP"

sha256() { if command -v sha256sum >/dev/null; then sha256sum "$@"; else shasum -a 256 "$@"; fi; }
db_sql() { docker compose exec -T db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -X -At -v ON_ERROR_STOP=1' ; }

docker compose exec -T db true 2>/dev/null || { echo "the db service isn't running (try: make up)" >&2; exit 1; }
mkdir -p "$DIR"
trap 'rm -f "$BASE.dump.partial"' EXIT

# One snapshot for counts and dump would need a shared transaction; instead count
# first and dump second, then re-count: if anything changed in between, say so.
COUNTS_SQL="SELECT json_build_object(
  'revision', (SELECT version_num FROM alembic_version),
  'tables', (SELECT json_object_agg(t.table_name, (xpath('/row/c/text()', query_to_xml(
      format('SELECT count(*) AS c FROM public.%I', t.table_name), false, true, '')))[1]::text::bigint
      ORDER BY t.table_name)
    FROM information_schema.tables t
    WHERE t.table_schema = 'public' AND t.table_type = 'BASE TABLE'))"

before="$(db_sql <<<"$COUNTS_SQL")"
docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$BASE.dump.partial"
after="$(db_sql <<<"$COUNTS_SQL")"
[[ -s "$BASE.dump.partial" ]] || { echo "backup failed: empty dump" >&2; exit 1; }
mv "$BASE.dump.partial" "$BASE.dump"

(cd "$DIR" && sha256 "$(basename "$BASE.dump")") > "$BASE.dump.sha256"
consistent=true
[[ "$before" == "$after" ]] || consistent=false
printf '{"created_at":"%s","dump":"%s","consistent_counts":%s,"source":%s}\n' \
  "$STAMP" "$(basename "$BASE.dump")" "$consistent" "$after" > "$BASE.json"

echo "backup written: ${BASE#"$ROOT"/}.dump ($(wc -c <"$BASE.dump" | tr -d ' ') bytes)"
$consistent || echo "note: rows changed while backing up; the manifest has the later counts" >&2
