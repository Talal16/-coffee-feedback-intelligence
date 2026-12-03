# Roadmap & Epics

Planning baseline only; an item is shipped only after code, tests, security review, and acceptance evidence.

## Foundation
E01 Monorepo/context/agent instructions; E02 domain model and tenant boundary; E03 FastAPI, configuration, migrations; E04 React dashboard/design system; E05 CI, tests, lint, dependency and secret scans.

## Ingestion and intelligence
E06 connector catalog/auth; E07 strict Data Collection Agent; E08 historical import/incremental sync; E09 immutable raw records/lineage; E10 Data Quality Agent; E11 Data Analysis Agent; E12 provider abstraction; E13 scheduled/incremental analysis and cost governance; E14 evidence-linked insights/anomalies; E15 feedback inbox.

## Actions and assistant
E16 issue lifecycle/owners/deadlines/verification; E17 notifications/audit; E18 tenant-scoped GPT Business Assistant; E19 read-only query tools/evidence citations; E20 approval-gated external actions.

## QR/customer intelligence
E21 QR portal; E22 dynamic QR/print templates; E23 optional customer identity/consent; E24 orders/products/branches API; E25 REST API/webhooks/SDK.

## Operations/commercial
E26 Railway deployment; E27 affiliate attribution; E28 domain/TLS guidance; E29 Local Agent; E30 Drive/Sheets and CSV/XLSX; E31 multi-source ingestion (social, messaging, app stores, support, POS, CRM); E32 onboarding/Business Partner Agent; E33 central lead registry/consent; E34 customer success/support diagnostics; E35 support settings/Telegram; E36 privacy/retention/deletion/export; E37 improvement tracking.

## Security/governance
E38 OWASP/API/LLM threat model; E39 credential vault/broker; E40 agent approval policy; E41 backup/restore; E42 observability/audit/cost.

Each epic requires user stories, acceptance criteria, migration/rollback plan, tenant tests, failure/retry tests, docs, proportional security review, and completion evidence.