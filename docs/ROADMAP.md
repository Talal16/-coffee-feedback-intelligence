# Roadmap & Epics

Planning baseline only; an item is shipped only after code, tests, security review, and acceptance evidence.

## Foundation
- E01 Monorepo/context/agent instructions; E02 domain model and tenant boundary; E03 FastAPI, configuration, migrations; E04 React dashboard/design system; E05 CI, tests, lint. Foundation delivered; security automation and deployment hardening remain.

## Ingestion and intelligence
- E06 connector catalog/auth — connector catalog and tenant API-key lifecycle with hashed secrets, expiry, revocation and viewer/analyst/admin/owner role enforcement delivered; OAuth and human identity remain pending.
- E07 strict Data Collection Agent — collection boundary and CSV import delivered; source connectors pending.
- E08 historical import/incremental sync — CSV batch delivered; incremental sync pending.
- E09 immutable raw records/lineage — raw payload and source IDs are retained with provenance; append-only tenant audit events cover key business changes; cryptographic tamper evidence and retention policy remain pending.
- E10 Data Quality Agent — rule-based quality gate delivered; richer quality rules pending.
- E11 Data Analysis Agent — deterministic baseline and optional Gemini delivered; semantic evidence validation remains partial.
- E12 provider abstraction — adapters exist but unified provider interface remains.
- E13 scheduled/incremental analysis and cost governance — durable database-backed worker queue and retries delivered for deterministic baseline; tenant-level external AI opt-in and monthly request budgets delivered; token/currency metering and external AI queue pending.
- E14 evidence-linked insights/anomalies — evidence IDs exist; anomaly detection and full evidence UX pending.
- E15 feedback inbox — dashboard inbox delivered; advanced filtering/search/export pending.

## Actions and assistant
- E16 issue lifecycle/owners/deadlines/verification — basic lifecycle and tenant-owned evidence delivered; verification workflow pending.
- E17 notifications/audit — append-only tenant audit history delivered; event subscriptions and signed outbound webhook notifications now have durable delivery/retry foundations; tamper-evident retention and operational alerting pending.
- E18 tenant-scoped GPT Business Assistant — read-only gated assistant delivered.
- E19 read-only query tools/evidence citations — bounded evidence context delivered; citation validation pending.
- E20 approval-gated external actions — pending.

## QR/customer intelligence
- E21 QR portal — basic portal and dynamic QR delivered.
- E22 QR print templates — pending.
- E23 optional customer identity/consent — pseudonymous customer records and consent state API delivered; consent-aware downstream processing pending.
- E24 orders/products/branches API — branch/product catalog and tenant-scoped order ingestion with server-calculated line/order totals delivered; POS adapters and reconciliation pending.
- E25 REST API/webhooks/SDK — API foundation, signed inbound webhook transport, tenant-managed outbound subscriptions, HMAC-signed deliveries, durable retries, delivery history and an installable synchronous Python SDK delivered; provider-specific adapters, async SDK and OAuth remain pending.

## Operations/commercial
- E26 Railway deployment — full-stack IaC delivered for PostgreSQL, API, worker, dashboard and customer portal; owner-led signup/authentication, project apply, domains and production smoke tests pending.
- E27 affiliate attribution — supplied Railway referral link embedded in dashboard and deployment docs; live attribution/credit confirmation remains account-dependent. E28 domain/TLS guidance — Railway domain, HTTPS and CORS setup documented.
- E29 Local Agent — limited CLI delivered; credential vault and scoped sync pending.
- E30 Drive/Sheets and CSV/XLSX — CSV delivered; other connectors pending.
- E31 multi-source ingestion — provider-dependent.
- E32 onboarding/Business Partner Agent; E33 central lead registry/consent — pending.
- E34 support diagnostics — local redacted diagnostics delivered; support workflow pending.
- E35 support settings/Telegram — pending. E36 privacy/retention/deletion/export — tenant JSON export and explicitly confirmed permanent deletion endpoints delivered, including audit/webhook/customer/order data; scheduled retention and verified deletion recovery controls pending.
- E37 improvement tracking — basic issue/action tracking delivered.

## Security/governance
- E38 OWASP/API/LLM threat model — tenant-wide authenticated API and signed-webhook rate limits plus QR per-IP limits delivered; distributed abuse detection and independent review pending.
- E39 credential vault/broker; E40 agent approval policy; E41 backup/restore — PostgreSQL custom-format backup and guarded restore scripts with checksum/archive validation delivered; encryption, off-site retention, scheduling and restore drills pending. E42 observability/audit/cost — append-only audit and opt-in aggregate Prometheus metrics/readiness queue counts delivered; dashboards, alerting, token/currency metering and independent security review pending.

Each epic requires user stories, acceptance criteria, migration/rollback plan, tenant tests, failure/retry tests, docs, proportional security review, and completion evidence.

## Recommendations / Next steps

- **Call analytics (Call analytics)** — Status: approved by Talal; waiting for more research on the phone systems Egyptian businesses use.
  - Idea: a `call_recordings` connector with three intake paths: manual upload; webhook from Twilio, Telnyx or Aircall; or a folder/FTP drop for 3CX or Asterisk.
  - Transcription through a provider the business chooses: Deepgram, Speechmatics or ElevenLabs, or Cohere Transcribe Arabic running on the business's own machine.
  - Redact sensitive data from transcripts, delete audio after a set period, and require customer consent to recording.
  - Analyze complaints and calls that ended abruptly.
  - ElevenAgents through MCP as a future option.
  - Research still needed: Egyptian phone systems such as Maqsam, and transcription accuracy on Egyptian Arabic.
