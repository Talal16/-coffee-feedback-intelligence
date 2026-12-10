# WhatsApp owner channel (Cloud API)

Status: **backend, dashboard panel and tests are implemented; a live Meta connection is NOT verified** until a business owner connects their own number. Nothing in this document has been run against Meta's live Graph API.

## What it does

- Lets the owner and team talk to the CFI assistant from WhatsApp, and lets the owner approve messages to team members and opted-in customers.
- Sends **free-form text only inside the 24-hour customer-service window** (opened by the contact's last inbound message). Outside it, only **approved templates** can be sent.
- Every outbound message is **approved by an owner or admin** before it is sent, unless the owner has enabled a standing rule (for example a daily brief to the owner). Standing rules are re-checked against opt-in and template status on every run.
- Customers must have **opted in** (`opted_in`, with a source and timestamp) before any message is sent. Marketing templates go only to opted-in customers.
- Inbound messages from unknown numbers are refused and audited (only a SHA-256 prefix of the number is logged). Customer text is stored as data and is never treated as an instruction.
- Every send, decision, opt-in change and inbound message is written to the audit log. Audit entries never contain message bodies or raw phone numbers.

## Scope

- **Cloud API only.** The On-Premises API and unofficial libraries (whatsapp-web.js, Baileys and similar) are explicitly not supported and must not be added.
- **Each owner uses his own Meta app and WhatsApp Business Account (WABA)** and pays Meta directly. No Tech Provider or BSP is needed.
- **Coexistence is out of scope.** The number must not be active in the WhatsApp or WhatsApp Business app; delete it there first.

## Owner setup (summary)

The business analyst agent walks the owner through this in `.agents/skills/cfi-business-analyst/SKILL.md`. In short:

1. Connect Meta's official MCP servers (`https://mcp.facebook.com/devtools`, `https://mcp.facebook.com/whatsapp_business_tools`) or follow the guidance on developers.facebook.com and business.facebook.com.
2. Create or select the owner's Meta app with the `WHATSAPP_BUSINESS_MESSAGING` use case.
3. The owner links his own Business Portfolio and completes business verification himself.
4. The owner provides a **new** phone number that is not active in WhatsApp or WhatsApp Business.
5. The owner enters the SMS or voice code himself. The agent never asks for codes, passwords or payment details.
6. Register the number, subscribe the webhook to the CFI deployment, and send a test message.
7. Generate a **permanent system-user token** and paste it directly into the Railway or environment secret store as `WHATSAPP_ACCESS_TOKEN`. Store the phone-number ID and WABA ID as non-secret settings (dashboard settings screen or `PUT /api/v1/whatsapp/settings`).

Tokens, app secrets and verify tokens must never appear in chat, Git, logs or the dashboard.

## Environment variables

| Variable | Secret | Purpose |
| --- | --- | --- |
| `WHATSAPP_ACCESS_TOKEN` | yes | Graph API system-user token |
| `WHATSAPP_APP_SECRET` | yes | Verifies `X-Hub-Signature-256` on webhook POSTs; webhook returns 503 if unset |
| `WHATSAPP_VERIFY_TOKEN` | yes | Answers the webhook verification handshake |
| `WHATSAPP_GRAPH_VERSION` | no | Graph API version, default `v21.0` |
| `WHATSAPP_SEND_PER_HOUR_LIMIT` | no | Per-tenant outbound send limit per hour, default 200 |
| `ASSISTANT_NAME` | no | Display name of the assistant, default `Rafiq` (Arabic «رفيق») |

## Pricing

Meta charges per conversation and per template message, and the rates vary by country and category. CFI does not hardcode rates. See Meta's current pricing page: https://developers.facebook.com/docs/whatsapp/pricing

## Endpoints (all under `/api/v1/whatsapp`)

- `GET/PUT /settings`: status without secrets; PUT (owner only) saves phone-number ID and WABA ID.
- `GET/POST /contacts`, `PUT /contacts/{id}/opt-in`: contacts and explicit opt-in state (admin).
- `GET /templates`, `POST /templates/sync`: template list and sync from Meta (admin).
- `POST /messages`, `GET /messages`, `POST /messages/{id}/decision`: request, list and approve or reject outbound messages (admin; approval triggers the send).
- `GET/POST /rules`, `POST /rules/{id}/enable`, `POST /rules/run`: standing rules; creating and enabling is owner only.
- `GET/POST /webhook`: verification handshake and signed event delivery (statuses and inbound text).

## Verification

- Automated tests use a mocked Graph client (`tests/test_whatsapp_owner.py`). **CI makes no real Meta calls.**
- Covered: 24-hour window logic, opt-in enforcement, approval gate, template-only sends outside the window, inbound sender verification, webhook signature refusal, tenant isolation.
- Not covered by CI: real Meta registration, webhook delivery from Meta, template approval, and actual message delivery. These need an owner to run the setup above.

## Known limits
- Approval and send are atomic: a decision is a conditional UPDATE from `pending_approval`, and the send claims `approved` -> `sending` before the Graph call, committed first. A concurrent second approval or send is refused (409). A row left in `sending` after a crash is never re-sent automatically and needs manual reconciliation.
- The per-hour rate limit is checked before the claim, so two simultaneous sends can both pass it. Only messages in `sending` or `sent` count toward it, not the in-flight claims.

- Migration `0020_whatsapp_owner_channel` was written but its up/down run on a scratch database was not completed at the time of writing (shared Postgres was not running). Re-run before release.
