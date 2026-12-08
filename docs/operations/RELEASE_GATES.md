# Release Gates (S08)

A release to any owner-facing environment must pass every gate below. A gate marked **evidence** needs a recorded result (CI run link, command output, or screenshot) before it counts as passed. A feature is not "done" until its gates pass.

## Gates

| # | Gate | Evidence required |
|---|------|-------------------|
| 1 | `pytest` passes on PostgreSQL in CI (`python` job) | CI run link |
| 2 | `ruff check .` passes | CI run link |
| 3 | Migrations apply on a fresh database and roll back one step, then re-apply | command output on a scratch database |
| 4 | Dashboard and customer portal build | CI run link |
| 5 | Secret scan (gitleaks) passes; no secrets in Git, prompts, logs or frontend builds | CI run link |
| 6 | Dependency audit (`npm-audit-high`) passes; `pip-audit` findings reviewed and triaged | CI run link and triage note |
| 7 | Attribution check passes (`scripts/check_attribution.py`) | CI run link |
| 8 | Tenant isolation tests pass for every new route | test names in the PR |
| 9 | Role matrix covers every new route (viewer, analyst, admin, owner) | `tests/test_role_matrix.py` rows |
| 10 | AR and EN text present for every new user-facing string | dashboard build and review |
| 11 | Human approval recorded for any external contact, paid resource, production deploy or bulk import | approval note in the PR |
| 12 | `docs/HANDOVER.md` and `docs/IMPLEMENTATION_STATUS.md` updated with verified evidence only | diff in the PR |

## Not yet gated (open items)

- **Invitations, user accounts and MFA.** The repository's API-key RBAC is not human user identity (see [API Keys and Roles](../security/API_KEYS_AND_ROLES.md)). Invitations, MFA, sessions and ownership transfer are **not implemented**. Do not describe them as shipped. Their design needs an identity-provider decision and a threat review first.
- **Browser end-to-end evidence** for import → quality → analysis → issue → verify is not yet recorded.

## Who approves

- The repository owner approves every production release and every paid or external step.
- Gates are checked by the release manager role before the owner is asked to approve.
