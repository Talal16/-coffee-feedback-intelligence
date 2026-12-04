# PostgreSQL Backup and Restore Runbook

## Backup

The repository includes a custom-format PostgreSQL backup script. Run it from the repository root in an environment with PostgreSQL client tools installed:

```bash
DATABASE_URL="$DATABASE_URL" BACKUP_DIR=/secure/cfi-backups bash scripts/backup_postgres.sh
```

The script:
- accepts PostgreSQL URLs (including SQLAlchemy's `postgresql+psycopg://` form);
- writes a custom-format `.dump` archive;
- verifies that `pg_restore --list` can read the archive;
- writes a SHA-256 checksum and a JSON manifest;
- applies restrictive local directory/file permissions.

The manifest intentionally contains no database credentials. Store backups outside the application host and encrypt them with the organization's KMS/encryption tooling before off-site transfer. The script itself does not encrypt archives or upload them to object storage.

## Restore (destructive)

Restore first into a separate staging database and run the full smoke-test procedure. This operation can drop/replace objects contained in the archive.

```bash
DATABASE_URL="$STAGING_DATABASE_URL" \
BACKUP_FILE=/secure/cfi-backups/cfi-YYYYMMDDTHHMMSSZ.dump \
CFI_CONFIRM_RESTORE=YES \
CFI_RESTORE_CONFIRM_DATABASE=cfi_restore_staging \
bash scripts/restore_postgres.sh
```

The script verifies the exact database name confirmation, checksum and archive readability before invoking `pg_restore --clean --if-exists`. Never point it at production during a routine drill. Confirm the database name from the URL path exactly.

## Required operational policy

- Define RPO/RTO with the business owner; choose backup frequency and retention to meet them.
- Keep encrypted off-site copies in a separate account/project with restricted access.
- Keep encryption keys separate from backup storage and test key recovery.
- Monitor backup age and failure status; a script existing is not proof that backups are running.
- Run scheduled restore drills into isolated databases and verify row counts, tenant isolation, migrations, API health, worker processing and customer portal behavior.
- Record drill date, source backup checksum, duration, data-loss window and remediation.
- Test point-in-time recovery/WAL archiving separately if the chosen RPO requires it.

These scripts are operational primitives, not a managed backup service. No scheduler, object-storage integration, encryption, retention enforcement or verified production restore drill is included yet.


## Verified CI drill

PR #9 adds an automated integration drill using a disposable PostgreSQL 16 service:
1. Create a synthetic source table and row.
2. Run the custom-format backup script and verify the archive, checksum and JSON manifest.
3. Attempt restore with a mismatched database confirmation and require the script to reject it.
4. Restore to a separate empty disposable database and assert the synthetic row is present.

Latest successful run: https://github.com/Talal16/-coffee-feedback-intelligence/actions/runs/47347720003 (all 7 CI jobs passed; backup/restore job completed; Python 66 tests passed).

This is a CI integration drill, not proof of production backup policy. Encryption, off-site copies, key recovery, retention, scheduling, alerting and a production-like staging restore remain operational work.
