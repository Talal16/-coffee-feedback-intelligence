# PostgreSQL Backup and Restore Runbook

## Backup

The repository includes a custom-format PostgreSQL backup script. It requires [`age`](https://age-encryption.org/) and a public age recipient; plaintext backup artifacts are not produced. Create and protect a recovery identity outside the backup host, record its recovery-key ID, and store the matching public recipient in the scheduled backup environment:

```bash
age-keygen -o /secure/recovery/cfi-backup-identity.txt
chmod 600 /secure/recovery/cfi-backup-identity.txt
age-keygen -y /secure/recovery/cfi-backup-identity.txt
```

The `age-keygen -y` output is a public recipient. Store the private identity separately from backups and make a tested recovery copy. Do not put either value in Git. Then run the backup from an environment with PostgreSQL client tools and `age` installed:

```bash
DATABASE_URL="$DATABASE_URL" \
BACKUP_DIR=/secure/cfi-backups \
CFI_BACKUP_RECIPIENT="age1..." \
CFI_BACKUP_KEY_ID="cfi-recovery-2026" \
bash scripts/backup_postgres.sh
```

The script:
- accepts PostgreSQL URLs (including SQLAlchemy's `postgresql+psycopg://` form);
- writes an age-encrypted custom-format `.dump.age` archive;
- checks the temporary custom-format dump with `pg_restore --list`, then deletes the temporary plaintext file;
- writes a SHA-256 checksum and a JSON manifest;
- applies restrictive local directory/file permissions.

The manifest intentionally contains no database credentials or private key; it records the non-secret recovery-key ID and checksum of the encrypted artifact. Use an encrypted filesystem for `BACKUP_DIR` and its temporary plaintext window. Unless the remote and per-run confirmation are explicitly set, the script writes only to `BACKUP_DIR`. It does not schedule backups or apply retention; configure those through owner-approved infrastructure after selecting a storage provider and access policy.

An operator can opt into provider-neutral off-site transfer through a preconfigured `rclone` remote. The repository does not create a storage account, configure credentials, or select a provider. `CFI_CONFIRM_REMOTE_UPLOAD=YES` is required on every run that sets `CFI_BACKUP_REMOTE`; the encrypted archive and checksum upload first, and the manifest uploads last as a completion marker:

```bash
DATABASE_URL="$DATABASE_URL" \
BACKUP_DIR=/secure/cfi-backups \
CFI_BACKUP_RECIPIENT="age1..." \
CFI_BACKUP_KEY_ID="cfi-recovery-2026" \
CFI_BACKUP_REMOTE="approved:cfi-backups" \
CFI_CONFIRM_REMOTE_UPLOAD=YES \
bash scripts/backup_postgres.sh
```

## Restore (destructive)

Restore first into a separate staging database and run the full smoke-test procedure. This operation can drop/replace objects contained in the archive.

```bash
DATABASE_URL="$STAGING_DATABASE_URL" \
BACKUP_FILE=/secure/cfi-backups/cfi-YYYYMMDDTHHMMSSZ.dump.age \
CFI_CONFIRM_RESTORE=YES \
CFI_RESTORE_CONFIRM_DATABASE=cfi_restore_staging \
CFI_BACKUP_IDENTITY_FILE=/secure/recovery/cfi-backup-identity.txt \
bash scripts/restore_postgres.sh
```

The script verifies the exact database name confirmation, checksum, decryption and archive readability before invoking `pg_restore --clean --if-exists`. The identity file must not be group- or world-readable. The decrypted temporary archive is created with restrictive permissions and deleted on exit. Never point it at production during a routine drill. Confirm the database name from the URL path exactly.

Legacy `.dump` backups are refused unless `CFI_ALLOW_UNENCRYPTED_RESTORE=YES` is set explicitly for an approved migration/recovery. Prefer decrypting or re-encrypting them using the organization's key-management procedure before routine use.

## Required operational policy

- Define RPO/RTO with the business owner; choose backup frequency and retention to meet them.
- Keep encrypted off-site copies in a separate account/project with restricted access.
- Keep encryption keys separate from backup storage and test key recovery.
- Monitor backup age and failure status; a script existing is not proof that backups are running.
- Run scheduled restore drills into isolated databases and verify row counts, tenant isolation, migrations, API health, worker processing and customer portal behavior.
- Record drill date, source backup checksum, duration, data-loss window and remediation.
- Test point-in-time recovery/WAL archiving separately if the chosen RPO requires it.

These scripts are operational primitives, not a managed backup service. Encryption and opt-in `rclone` upload are implemented, but no scheduler, configured remote credentials/account, retention enforcement, key escrow/recovery drill or verified production restore drill is included yet.

## Freshness monitoring and retention (added on `s03-backup-retention`)

Both scripts use only local files. They send no notifications and make no network calls.

Freshness check (`scripts/check_backup_freshness.sh`) exits 0 when the newest `cfi-*.dump.age` is within `MAX_AGE_HOURS` (default 26) and its SHA-256 matches. It exits 1 with `BACKUP_STALE`, `BACKUP_UNVERIFIED` or `BACKUP_CORRUPT`. Connect that exit code to an alert channel the owner approves. No channel is configured in this repository.

```bash
BACKUP_DIR=/secure/cfi-backups MAX_AGE_HOURS=26 bash scripts/check_backup_freshness.sh
```

Retention (`scripts/prune_backups.sh`) is a dry run by default. It deletes only when `CFI_CONFIRM_PRUNE=YES` is set for that run. It never removes the newest `KEEP_MIN` backups (default 7), and it removes expired artifacts with their `.sha256` and manifest sidecars. Run it only after a human reviews the dry-run output.

```bash
BACKUP_DIR=/secure/cfi-backups RETENTION_DAYS=30 KEEP_MIN=7 bash scripts/prune_backups.sh
BACKUP_DIR=/secure/cfi-backups RETENTION_DAYS=30 KEEP_MIN=7 CFI_CONFIRM_PRUNE=YES bash scripts/prune_backups.sh
```

Still owner decisions: the off-site storage provider and account, the alert channel, the schedule, and the RPO/RTO targets. Until these are chosen, the off-site, scheduling, alerting and RPO/RTO items in `docs/demo/sprints.json` S03 stay open.
