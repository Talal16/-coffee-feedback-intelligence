# Rollback Plan (S08)

Goal: return an owner-facing environment to the last known-good release within 30 minutes, without losing tenant data.

## Before every release

1. Record the current release (commit SHA) and the migration revision at head.
2. Take a database backup and confirm it restores (see [Backup and Restore](BACKUP_RESTORE.md)).
3. Note which per-owner feature switches are on. Feature switches can turn a new feature off without redeploying.

## Rollback steps

1. **Stop the bleeding with a feature switch first** if the problem is confined to one feature: turn it off for the affected owner(s) via `PUT /api/v1/settings/features/{key}`. No redeploy needed.
2. **Redeploy the previous known-good commit** on the same environment, per [Deployment](DEPLOYMENT.md) or [Railway](RAILWAY.md).
3. **Database:** do not roll the schema back by default. Migrations in this repository add tables or nullable columns, so the previous code runs on the newer schema. Only run a downgrade if a migration itself is broken, after a verified backup, and with owner approval.
4. **Verify:** health endpoint responds, the setup status endpoint responds for a test tenant, and the monitoring summary shows no new failures.
5. **Tell the owner** what happened, what was affected, and what is next, in the owner's language.

## Decision rights

- Any rollback that touches data, schema or a paid resource needs the repository owner's approval.
- A feature-switch rollback to protect an owner may be done by the release manager, and must be logged in the audit trail.

## Evidence to record after a rollback

- Commit SHA rolled back from and to.
- Migration revision before and after.
- Time to recover, and the health and monitoring results.
