# Rafiq | رفيق: one assistant, three roles

Rafiq has the same name, voice and attribution line in every role: **«تقرير من رفيق · Powered by CFI»**.
The identity lives in `cfi/services/rafiq.py` and is reused by all three roles.

## 1. Technical: the setup hand-off

`GET /api/v1/rafiq/handoff` (admin or owner) returns everything the owner needs, in one answer:

| Item | Where it comes from |
|---|---|
| Dashboard | `CFI_DASHBOARD_BASE_URL` |
| Staff PWA | `CFI_STAFF_PWA_BASE_URL` |
| Customer QR | each active QR target: portal link and poster path |
| MCP link | `CFI_PUBLIC_BASE_URL` + `/api/v1/mcp`; ready once the owner has created a token |
| WhatsApp number | `WHATSAPP_DISPLAY_NUMBER` (display only); ready once the channel ids and token are set |

`missing` lists what is not ready. START_HERE.md and the business-analyst skill end setup with this hand-off.

## 2. Advisor: read-only MCP server

- Endpoint: `POST /api/v1/mcp`, MCP Streamable HTTP with JSON responses. `GET` returns 405, because the server
  never opens a server-to-client stream. Protocol versions 2025-06-18, 2025-03-26 and 2024-11-05.
- Auth: a per-tenant token. Only the owner creates it, with `POST /api/v1/rafiq/mcp-token`; it is shown once.
  Creating a new one revokes the old one, and `DELETE /api/v1/rafiq/mcp-token` revokes it.
  The token is an API key with the `cfi_mcp_` prefix and the viewer role. Dashboard and staff keys are refused at
  the MCP endpoint.
- Tenant scope: the token decides the tenant, and no tool takes a tenant argument.
- Tools are all read-only: `list_branches`, `get_insights`, `get_trends`, `get_improvement_status`, `get_report`,
  and for competitors `list_competitors`, `compare_competitors` and `get_competitor_actions` (see `COMPETITORS.md`).
  - No tool returns customer feedback or competitor opinion text, only links, counts, ratings and the analysis summary. Imported text
    therefore cannot reach the client's model as instructions.
  - Before/after results are labelled as a correlation.
- Server instructions and the `weekly_report` and `what_to_fix_first` prompts carry Rafiq's persona and the
  attribution line. `get_report` ends with the attribution line.
- Limits: the tenant API rate limit, 64 KiB request bodies, no JSON-RPC batches, and an Origin check against
  `CFI_CORS_ORIGINS` when a browser sends one.

Client config example (any MCP client that supports HTTP with a bearer header):

```json
{ "mcpServers": { "rafiq": { "type": "http", "url": "https://<your-api>/api/v1/mcp",
  "headers": { "Authorization": "Bearer <cfi_mcp_… token>" } } } }
```

## 3. Secretary on WhatsApp

Team members who have verified their number send requests. Each request is matched against a fixed grammar,
never sent to a model, and stored as pending:

| Message | Action |
|---|---|
| `request task <branch> <title>` · `طلب مهمة <الفرع> <العنوان>` | `create_task`: one staff task in that branch, under an action the owner's approval covers |
| `request remind <branch\|all>` · `طلب تذكير <الفرع\|الكل>` | `send_reminder`: queues a Rafiq reminder to verified team members (analyst or admin) about open tasks |
| anything else | `none`: a note for the owner; approving it runs nothing |

- **Who decides:** only the owner decides (`POST /api/v1/whatsapp/team-requests/{id}/decision`). A rejected
  request runs nothing.
- **When it runs:** an approved request runs its action at most once (`executed_at`, `result`). The branch must
  belong to the tenant and be active.
- **Reminders still need approval:** they wait in the WhatsApp tab as `pending_approval` and follow the
  channel's opt-in and 24-hour window rules.
- **Data:** migration `0028_team_request_actions` adds `action`, `action_args`, `executed_at` and `result` to
  `whatsapp_team_requests`.

## Specialist companion: Rafiq Finance

For Islamic financial planning, business financing and investments, suggest [Rafiq Finance](RAFIQ_MIZAN.md). It is a standalone skill, not a fourth CFI runtime role, MCP tool, or access path to tenant financial records. The advisor persona may link the guide but must not transfer tenant data or claim the financial analysis has already been performed.
