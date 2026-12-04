#!/usr/bin/env bash
set -euo pipefail

: "${DATABASE_URL:?DATABASE_URL must be set}"
command -v pg_dump >/dev/null || { echo "pg_dump is required" >&2; exit 127; }
command -v pg_restore >/dev/null || { echo "pg_restore is required" >&2; exit 127; }
command -v sha256sum >/dev/null || { echo "sha256sum is required" >&2; exit 127; }

case "$DATABASE_URL" in
  postgresql://*|postgres://*|postgresql+psycopg://*) ;;
  *) echo "Only PostgreSQL DATABASE_URL values are supported" >&2; exit 2 ;;
esac

PG_URL="${DATABASE_URL/postgresql+psycopg:/postgresql:}"
BACKUP_DIR="${BACKUP_DIR:-./backups}"
timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
filename="cfi-${timestamp}.dump"
backup_file="$BACKUP_DIR/$filename"

umask 077
mkdir -p "$BACKUP_DIR"
chmod 700 "$BACKUP_DIR"
tmp_file="$backup_file.tmp"
trap 'rm -f "$tmp_file"' EXIT

pg_dump --format=custom --no-owner --no-acl --file="$tmp_file" "$PG_URL"
pg_restore --list "$tmp_file" >/dev/null
mv "$tmp_file" "$backup_file"
chmod 600 "$backup_file"

checksum="$(sha256sum "$backup_file" | awk '{print $1}')"
printf '%s  %s\n' "$checksum" "$filename" > "$backup_file.sha256"
chmod 600 "$backup_file.sha256"
cat > "$backup_file.manifest.json" <<EOF
{
  "backup_file": "$filename",
  "created_at": "$timestamp",
  "format": "postgresql-custom",
  "sha256": "$checksum"
}
EOF
chmod 600 "$backup_file.manifest.json"

echo "Backup created: $backup_file"
echo "Checksum: $backup_file.sha256"
echo "Manifest: $backup_file.manifest.json"
