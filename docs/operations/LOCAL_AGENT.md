# Local Agent

Python CLI connects only explicitly selected local files/directories/databases. Read-only and narrow by default. Never scan arbitrary home directories, browser profiles, SSH folders, environment files, or secret stores. Preview paths and record counts before import. Store local secrets in OS keychain. For unattended cloud sync, cloud runtime needs credentials or an online local agent tunnel; never claim tokens remain local if transmitted to cloud. Approval required for writes/deletes/shell/broad filesystem access.
## Current CLI
- `cfi health` checks API availability.
- `cfi import preview ./selected.csv` previews one explicitly selected CSV.
- `cfi import csv ./selected.csv --confirm-permission` uploads it after explicit authorization.
- `cfi support diagnostics` prints redacted environment metadata.

Set `CFI_API_URL` and `CFI_TENANT_API_KEY` in the shell environment. Do not pass keys as command-line arguments (they may be saved in shell history). Broader source discovery, OS keychain integration, DB connectors, unattended sync, and approval broker remain planned.
