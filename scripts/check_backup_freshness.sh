#!/usr/bin/env bash
# Monitoring primitive: exits non-zero when the newest encrypted backup is missing,
# older than MAX_AGE_HOURS, or fails its SHA-256 check. Wire the exit code to an
# owner-approved alert channel; this script sends no notifications itself.
set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:?BACKUP_DIR must be set}"
MAX_AGE_HOURS="${MAX_AGE_HOURS:-26}"
[[ "$MAX_AGE_HOURS" =~ ^[0-9]+$ ]] || { echo "MAX_AGE_HOURS must be an integer" >&2; exit 2; }
command -v sha256sum >/dev/null || { echo "sha256sum is required" >&2; exit 127; }

newest="$(ls -1 "$BACKUP_DIR"/cfi-*.dump.age 2>/dev/null | sort | tail -n 1 || true)"
if [[ -z "$newest" ]]; then
  echo "BACKUP_STALE: no encrypted backups found in $BACKUP_DIR" >&2
  exit 1
fi

name="$(basename "$newest")"
stamp="${name#cfi-}"
stamp="${stamp%.dump.age}"
if [[ ! "$stamp" =~ ^([0-9]{8})T([0-9]{6})Z$ ]]; then
  echo "BACKUP_UNVERIFIED: unexpected backup name $name" >&2
  exit 1
fi
iso="${BASH_REMATCH[1]:0:4}-${BASH_REMATCH[1]:4:2}-${BASH_REMATCH[1]:6:2}T${BASH_REMATCH[2]:0:2}:${BASH_REMATCH[2]:2:2}:${BASH_REMATCH[2]:4:2}Z"
created_epoch="$(date -u -d "$iso" +%s)"
now_epoch="$(date -u +%s)"
age_hours=$(( (now_epoch - created_epoch) / 3600 ))
if (( age_hours > MAX_AGE_HOURS )); then
  echo "BACKUP_STALE: newest backup $name is ${age_hours}h old (limit ${MAX_AGE_HOURS}h)" >&2
  exit 1
fi

if [[ ! -f "$newest.sha256" ]]; then
  echo "BACKUP_UNVERIFIED: missing checksum file for $name" >&2
  exit 1
fi
(cd "$BACKUP_DIR" && sha256sum --check --status "$name.sha256") || {
  echo "BACKUP_CORRUPT: checksum mismatch for $name" >&2
  exit 1
}

echo "BACKUP_OK: $name is ${age_hours}h old and checksum verified"
