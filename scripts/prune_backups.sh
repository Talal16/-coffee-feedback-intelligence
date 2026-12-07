#!/usr/bin/env bash
# Retention for local encrypted backups. Dry run by default: nothing is deleted unless
# CFI_CONFIRM_PRUNE=YES is set for this run (destructive operation, human-invoked).
# The newest KEEP_MIN backups are never removed, regardless of age.
set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:?BACKUP_DIR must be set}"
RETENTION_DAYS="${RETENTION_DAYS:-30}"
KEEP_MIN="${KEEP_MIN:-7}"
[[ "$RETENTION_DAYS" =~ ^[0-9]+$ ]] || { echo "RETENTION_DAYS must be an integer" >&2; exit 2; }
[[ "$KEEP_MIN" =~ ^[0-9]+$ && "$KEEP_MIN" -ge 1 ]] || { echo "KEEP_MIN must be an integer >= 1" >&2; exit 2; }

mapfile -t backups < <(ls -1 "$BACKUP_DIR"/cfi-*.dump.age 2>/dev/null | sort || true)
total=${#backups[@]}
if (( total == 0 )); then
  echo "No encrypted backups found in $BACKUP_DIR"
  exit 0
fi

cutoff_epoch="$(date -u -d "-${RETENTION_DAYS} days" +%s)"
mode="DRY RUN"
[[ "${CFI_CONFIRM_PRUNE:-}" == "YES" ]] && mode="DELETE"

removed=0
for index in "${!backups[@]}"; do
  file="${backups[$index]}"
  # Never delete the newest KEEP_MIN backups.
  if (( total - index <= KEEP_MIN )); then
    continue
  fi
  name="$(basename "$file")"
  stamp="${name#cfi-}"; stamp="${stamp%.dump.age}"
  if [[ ! "$stamp" =~ ^([0-9]{8})T([0-9]{6})Z$ ]]; then
    echo "Skipping unexpected name: $name" >&2
    continue
  fi
  iso="${BASH_REMATCH[1]:0:4}-${BASH_REMATCH[1]:4:2}-${BASH_REMATCH[1]:6:2}T${BASH_REMATCH[2]:0:2}:${BASH_REMATCH[2]:2:2}:${BASH_REMATCH[2]:4:2}Z"
  file_epoch="$(date -u -d "$iso" +%s)"
  if (( file_epoch >= cutoff_epoch )); then
    continue
  fi
  echo "[$mode] $name (older than ${RETENTION_DAYS} days)"
  if [[ "$mode" == "DELETE" ]]; then
    rm -f -- "$file" "$file.sha256" "$file.manifest.json"
  fi
  removed=$((removed + 1))
done

echo "$mode complete: $removed candidate(s); newest $KEEP_MIN always kept"
