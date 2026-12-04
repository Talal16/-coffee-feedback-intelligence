#!/usr/bin/env bash
set -euo pipefail

: "${DATABASE_URL:?DATABASE_URL must be set}"
: "${CFI_BACKUP_RECIPIENT:?CFI_BACKUP_RECIPIENT must be set to an age recipient}"
: "${CFI_BACKUP_KEY_ID:?CFI_BACKUP_KEY_ID must label the recovery key (not the key itself)}"
command -v pg_dump >/dev/null || { echo "pg_dump is required" >&2; exit 127; }
command -v pg_restore >/dev/null || { echo "pg_restore is required" >&2; exit 127; }
command -v age >/dev/null || { echo "age is required for encrypted backups" >&2; exit 127; }
command -v sha256sum >/dev/null || { echo "sha256sum is required" >&2; exit 127; }

if [[ ! "$CFI_BACKUP_KEY_ID" =~ ^[A-Za-z0-9._-]{1,80}$ ]]; then
  echo "CFI_BACKUP_KEY_ID may contain only letters, digits, dot, underscore, and hyphen" >&2
  exit 2
fi

if [[ -n "${CFI_BACKUP_REMOTE:-}" && "${CFI_CONFIRM_REMOTE_UPLOAD:-}" != "YES" ]]; then
  echo "Remote upload is disabled unless CFI_CONFIRM_REMOTE_UPLOAD=YES is set for this run" >&2
  exit 2
fi
if [[ -n "${CFI_BACKUP_REMOTE:-}" ]]; then
  command -v rclone >/dev/null || { echo "rclone is required for the configured backup remote" >&2; exit 127; }
fi

case "$DATABASE_URL" in
  postgresql://*|postgres://*|postgresql+psycopg://*) ;;
  *) echo "Only PostgreSQL DATABASE_URL values are supported" >&2; exit 2 ;;
esac

PG_URL="${DATABASE_URL/postgresql+psycopg:/postgresql:}"
BACKUP_DIR="${BACKUP_DIR:-./backups}"
timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
filename="cfi-${timestamp}.dump.age"
backup_file="$BACKUP_DIR/$filename"

umask 077
mkdir -p "$BACKUP_DIR"
chmod 700 "$BACKUP_DIR"
tmp_file="$backup_file.tmp"
plain_file="$(mktemp "$BACKUP_DIR/.cfi-plaintext.XXXXXX.dump")"
chmod 600 "$plain_file"
trap 'rm -f "$tmp_file" "$plain_file"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

pg_dump --format=custom --no-owner --no-acl --file="$plain_file" "$PG_URL"
pg_restore --list "$plain_file" >/dev/null
age --encrypt --recipient "$CFI_BACKUP_RECIPIENT" --output "$tmp_file" "$plain_file"
rm -f "$plain_file"
trap 'rm -f "$tmp_file"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
mv "$tmp_file" "$backup_file"
chmod 600 "$backup_file"

checksum="$(sha256sum "$backup_file" | awk '{print $1}')"
printf '%s  %s\n' "$checksum" "$filename" > "$backup_file.sha256"
chmod 600 "$backup_file.sha256"
cat > "$backup_file.manifest.json" <<EOF
{
  "backup_file": "$filename",
  "created_at": "$timestamp",
  "format": "postgresql-custom+age",
  "encryption": "age",
  "recovery_key_id": "$CFI_BACKUP_KEY_ID",
  "sha256": "$checksum"
}
EOF
chmod 600 "$backup_file.manifest.json"

echo "Backup created: $backup_file"
echo "Checksum: $backup_file.sha256"
echo "Manifest: $backup_file.manifest.json"

if [[ -n "${CFI_BACKUP_REMOTE:-}" ]]; then
  remote="${CFI_BACKUP_REMOTE%/}"
  rclone copyto "$backup_file" "$remote/$filename"
  rclone copyto "$backup_file.sha256" "$remote/$filename.sha256"
  # Publish the manifest last; monitoring can treat it as the completed-upload marker.
  rclone copyto "$backup_file.manifest.json" "$remote/$filename.manifest.json"
  echo "Encrypted artifacts uploaded to: $remote"
fi
