# Agent Development Workflow

1 Business Partner clarifies problem/outcome/constraints.
2 Product Manager writes PRD, stories, acceptance criteria, non-goals.
3 UX Agent defines flows and empty/loading/error/accessibility states.
4 Architect/Tech Lead writes design, contracts, threat model, ADRs, migration/rollback.
5 Engineering Manager splits bounded tasks, assigns dependencies and context/token budgets.
6 Implementation Agents work within scope.
7 QA runs unit/integration/e2e/regression, tenant, retry/failure tests.
8 Security Agent reviews threat model, secrets/dependencies, authz, prompt injection.
9 Release Manager verifies gates, changelog, migration, rollback, monitoring, requests approval.
10 For Railway delivery, use the Railway Deployment Agent runbook. Account creation/verification stays with the business owner; infrastructure plans and potentially billable production changes require explicit owner approval.

No agent approves its own high-risk action. Production deploy, paid resources, bulk imports, DNS, external sends, destructive DB changes, deletion require explicit human approval. Keep task context minimal and update durable docs.

For each product sprint, define its outcome, acceptance criteria, owner, dependencies, and verification evidence. Update `docs/demo/sprints.json` only when status or evidence is verified, and include the tracker change in the same PR as the sprint work. A sprint is complete only when acceptance criteria pass and the evidence is reviewable; an open PR or green CI alone does not mean merged/released. Keep `docs/HANDOVER.md`, `docs/IMPLEMENTATION_STATUS.md`, and the sprint record aligned.
