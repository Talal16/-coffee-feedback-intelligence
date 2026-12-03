# ADR 0001: Monorepo and Strict Stage Separation

Status: Accepted.

Use one monorepo for API, dashboard, portal, admin, shared contracts, agents, connectors, local agent, deployment, tests, and docs. Collection, Quality, and Analysis are distinct roles with separate permissions and explicit handoff contracts.

Rationale: coordinated API contracts and deployment are simpler for the initial product team; independently observable stages prevent collection from becoming interpretation and make completeness/quality auditable. Revisit repo boundaries only with measured scaling evidence.