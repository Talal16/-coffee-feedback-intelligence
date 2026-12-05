# Security Scanning and Triage

**Workflow:** `.github/workflows/security.yml`
**Owner decisions required:** see "Open decisions" below.

## Jobs

| Job | Scope | Gate |
|---|---|---|
| `secrets` | Gitleaks over full git history (`.gitleaks.toml`) | Blocking |
| `npm-audit` | `apps/dashboard`, `apps/customer-portal` lockfiles, production deps, `--audit-level=high` | Blocking |
| `python-audit` | `pip-audit` over installed Python deps, dev tooling included | Report-only (`continue-on-error`) |
| `container-config` | Trivy misconfiguration scan of Dockerfiles and Compose | Report-only |

Lockfiles: `apps/dashboard/package-lock.json` and `apps/customer-portal/package-lock.json` are committed so `npm ci` and `npm audit` are reproducible. Python dependencies are declared with ranges in `pyproject.toml`; there is no Python lockfile yet.

## Current Python findings (`pip-audit`, run locally on 2026-12-05)

- `starlette 0.46.2` (transitive via `fastapi>=0.115,<0.116`): 10 advisories with fixes in 0.47.2 through 1.3.1. Fixing requires moving FastAPI off the 0.115 line. That is a runtime change and needs a test pass first. **Not fixed in this PR.**
- `pip 26.1.2`: fix in 26.2. Tooling only; not shipped at runtime.
- `pytest 8.4.2`: fix in 9.0.3. Dev-only.

Accepted risk until upgraded: the starlette advisories affect the running API. Track the upgrade as an owner-approved change, not an automatic one.

## Triage rule

Every finding must be fixed, or recorded here with: advisory ID, affected package and version, exposure, decision (fix / accept / not applicable), reason, owner, and review date. A blocking gate is not relaxed to pass CI.

## Open decisions for the owner

1. Approve upgrading FastAPI/Starlette to clear the starlette advisories, which changes the runtime stack.
2. Decide whether `python-audit` should become blocking after the upgrade.
3. Confirm whether Trivy container-config findings should become blocking.
