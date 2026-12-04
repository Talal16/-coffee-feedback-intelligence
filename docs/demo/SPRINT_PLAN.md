# CFI Sprint Plan

This plan turns the verified project state and remaining release gates into reviewable delivery slices. The live board is [sprint-board.html](sprint-board.html); its canonical, reviewable data is [sprints.json](sprints.json). Sprints are ordered by risk and product dependency. Parallel work can move forward when it does not bypass a security gate.

## Current position (2026-12-04)

- Core platform work from PRs #1, #2, #4, and #6–#12 is recorded as merged in `main`.
- Sprint S01, PR #13, is in review. Its latest reported CI run passed 6/6 jobs and covers analysis/webhook deletion lock races. It is not merged yet.
- Sprint S02 has started in parallel on isolated P0 slices that do not bypass the S01 merge gate: PR #15 (webhook crash recovery/fencing), PR #16 (AI governance RBAC), PR #17 (API response cache isolation), and PR #18 (validated Assistant evidence). CI passed 6/6 on #15–#18; all remain open for review. The full route/resource audit and PostgreSQL failure-injection remain open.
- Backup continuity preparation is tracked separately in PR #19. CI [run 47442427376](https://github.com/Talal16/-coffee-feedback-intelligence/actions/runs/47442427376) passed 7/7, including an encrypted backup and restore of a synthetic row into a separate PostgreSQL 16 database. S03 is not considered complete or production-ready; no real remote storage, schedule, retention policy or recovery-key ceremony was configured.
- The P0 production readiness issue remains open. A PR's green checks are evidence for that PR revision, not production readiness.
- No live deployment, paid infrastructure provisioning, or real customer/Cilantro data import is part of this plan.

The fetched local `main` snapshot is `6d60bd4`. PR #13 was confirmed open on GitHub on 2026-12-04; refresh the PR before changing its status.

## Delivery slices

| Sprint | Outcome | Exit evidence |
| --- | --- | --- |
| S00 — Core platform | Tenant-aware API, ingestion, quality/analysis, jobs, actions, webhooks, privacy, SDK and deployment packaging | Merged implementation PRs and CI evidence linked from the board |
| S01 — Deletion/worker races | Close the confirmed race between tenant deletion and analysis/webhook claims | Independent review, merged PR, PostgreSQL ordering tests and green merge-head CI |
| S02 — Tenant/worker boundary review | Inspect all tenant-owned resources and retry/crash paths, including browser/cache, assistant, API, workers and webhooks | Route/resource matrix, regression evidence, documented limits and reviewed fixes |
| S03 — Backup continuity | Protect off-site backups and prove a recoverable restore path | Encryption/key recovery, retention/schedule, isolated restore report, measured recovery targets |
| S04 — Security operations | Detect risky dependencies/configuration and operational failure quickly | CI scans triaged, actionable metrics/alerts and incident runbook |
| S05 — Integrated product demo | Show the customer-feedback-to-improvement loop with synthetic data only | Repeatable E2E flow, evidence links, accessible responsive screens and demo guide |
| S06 — Business Owner setup | Give an owner a guided Codex Business Analyst setup for their actual business | Business profile, workflows, source consent, approved tenant config, verified handoff |
| S07 — Improvement measurement | Track approved actions against a baseline and verify outcomes | Assigned action, time window, evidence, outcome record and causality limits |
| S08 — Pilot integrations/release | Select one authorized source and finish identity and release gates | Provider scopes, resumable sync, human approval, reviewed E2E/rollback evidence |

## Definition of done

1. Acceptance criteria are met and the exact result is verifiable.
2. Relevant regression and failure-path checks are recorded; CI evidence is tied to the current PR head or merged main commit.
3. Security, privacy, tenant ownership and approval boundaries have been reviewed for the changed surface.
4. Product, API and operational documentation match the implemented behavior.
5. Changes are merged to the intended base branch before the board calls the sprint complete.
6. The same PR updates `sprints.json` with status, progress, and evidence links, and updates `IMPLEMENTATION_STATUS.md`/`HANDOVER.md` when those records change.

## Board behavior and source of truth

The HTML board reads `sprints.json`, displays sprint cards and evidence links, and can filter by phase/status. Checklist completion drives progress. Closing a sprint requires every acceptance item checked plus an HTTPS evidence link; the next `next` sprint is then promoted to `in progress`. Status edits are intentionally local and can be exported as JSON. They do not mutate the Git repository or GitHub automatically. The project owner/maintainer records accepted sprint updates in a PR; no external webhook or privileged GitHub write token is embedded in the page.

Serve it from the repository root so the relative manifest can load:

```powershell
python -m http.server 8000
```

Then open `http://localhost:8000/docs/demo/sprint-board.html`.

## Owner onboarding experience

The repository includes a starter [CFI Business Analyst skill](../../.agents/skills/cfi-business-analyst/SKILL.md). It defines discovery and approval behavior for Codex after the owner clones the repository. The end-to-end owner setup product (tenant persistence, source OAuth, progress UI, and verified connector execution) remains Sprint S06 scope; the skill alone is not evidence those product capabilities exist.

## Cilantro pilot boundary

Cilantro should be a separate private customer repository/fork only when the owner creates and authorizes it. Keep the public CFI repository free of private menus, reviews, customer/order records, employee details, credentials, and other Cilantro-only configuration. Use synthetic fixtures in this repository and the official authorized source/permission process for any future customer setup. Do not read or reuse excluded Google Maps review files or create a Maps scraper.
