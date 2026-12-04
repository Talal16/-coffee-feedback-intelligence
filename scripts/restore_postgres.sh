#!/usr/bin/env bash
set -euo pipefail

: "${DATABASE_URL:?DATABASE_URL must be set}"
: "${BACKUP_FILE:?BACKUP_FILE must point to a verified .dump file}"
: "${CFI_CONFIRM_RESTORE:?Set CFI_CONFIRM_RESTORE=YES to acknowledge destructive restore}"
: "${CFI_RESTORE_CONFIRM_DATABASE:?Set this to the exact target database name}"

if [[ "$CFI_CONFIRM_RESTORE" != "YES" ]]; then
  echo "Restore cancelled: CFI_CONFIRM_RESTORE must equal YES" >&2
  exit 2
fi
command -v pg_restore >/dev/null || { echo "pg_restore is required" >&2; exit 127; }
command -v sha256sum >/dev/null || { echo "sha256sum is required" >&2; exit 127; }

case "$DATABASE_URL" in
  postgresql://*|postgres://*|postgresql+psycopg://*) ;;
  *) echo "Only PostgreSQL DATABASE_URL values are supported" >&2; exit 2 ;;
esac

PG_URL="${DATABASE_URL/postgresql+psycopg:/postgresql:}"
target_database="${PG_URL%%\?*}"
target_database="${target_database##*/}"
if [[ "$target_database" != "$CFI_RESTORE_CONFIRM_DATABASE" ]]; then
  echo "Restore cancelled: confirmation database does not match DATABASE_URL target" >&2
  exit 2
fi
if [[ ! -f "$BACKUP_FILE" || ! -f "$BACKUP_FILE.sha256" ]]; then
  echo "Backup or checksum file not found" >&2
  exit 2
fi

backup_dir="$(cd "$(dirname "$BACKUP_FILE")" && pwd)"
backup_name="$(basename "$BACKUP_FILE")"
(
  cd "$backup_dir"
  sha256sum -c "$backup_name.sha256"
)

restore_file="$BACKUP_FILE"
if [[ "$BACKUP_FILE" == *.age ]]; then
  : "${CFI_BACKUP_IDENTITY_FILE:?CFI_BACKUP_IDENTITY_FILE must point to the age recovery identity file}"
  [[ -r "$CFI_BACKUP_IDENTITY_FILE" ]] || { echo "Age identity file is not readable" >&2; exit 2; }
  if identity_mode="$(stat -c '%a' "$CFI_BACKUP_IDENTITY_FILE" 2>/dev/null)"; then
    :
  elif identity_mode="$(stat -f '%Lp' "$CFI_BACKUP_IDENTITY_FILE" 2>/dev/null)"; then
    :
  else
    echo "Could not verify age identity file permissions" >&2
    exit 2
  fi
  if [[ ! "$identity_mode" =~ ^[0-7]{3,4}$ ]] || (( (8#$identity_mode & 077) != 0 )); then
    echo "Age identity file must not be group- or world-readable" >&2
    exit 2
  fi
  command -v age >/dev/null || { echo "age is required to decrypt this backup" >&2; exit 127; }
  umask 077
  restore_file="$(mktemp "${TMPDIR:-/tmp}/cfi-restore.XXXXXX.dump")"
  trap 'rm -f "$restore_file"' EXIT
  age --decrypt --identity "$CFI_BACKUP_IDENTITY_FILE" --output "$restore_file" "$BACKUP_FILE"
else
  if [[ "${CFI_ALLOW_UNENCRYPTED_RESTORE:-}" != "YES" ]]; then
    echo "Refusing unencrypted backup; set CFI_ALLOW_UNENCRYPTED_RESTORE=YES only for an approved legacy restore" >&2
    exit 2
  fi
  echo "WARNING: restoring an unencrypted legacy backup" >&2
fi

pg_restore --list "$restore_file" >/dev/null

echo "Restoring $BACKUP_FILE into database '$target_database'. Existing archived objects may be dropped/replaced."
pg_restore --clean --if-exists --exit-on-error --no-owner --no-acl \
  --dbname="$PG_URL" "$restore_file"
echo "Restore command completed. Run application smoke tests before switching traffic."
