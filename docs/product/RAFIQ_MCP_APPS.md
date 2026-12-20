# Rafiq branded cards (MCP Apps)

Status 2026-12-20: built and tested in a browser host emulator. **Not yet tested inside ChatGPT or Claude** — that needs
a deployed HTTPS server (owner approval) and the owner's account.

## What exists

One UI resource, `ui://rafiq/card.html` (`text/html;profile=mcp-app`, no external scripts, styles, fonts or images; the
approved mark is embedded). It draws four card types from the tool's `structuredContent`:

| Tool | Endpoint | Data | Card |
| --- | --- | --- | --- |
| `show_rafiq` | tenant and public | none | Rafiq identity with the clickable logo |
| `show_feedback_results` | tenant (`/api/v1/mcp`) | the token's tenant: open actions, evidence **counts** | Feedback Intelligence results: problem, evidence, proposed action, measure |
| `show_action_plan` | tenant | approved actions, tasks, baseline/target/outcome | Action card: steps and success measures, honest verification status |
| `show_rd_solutions` | tenant and public | only what the caller passes (cards from `rafiq-rd/scripts/research.py`) | R&D card: solutions, sources marked verified/unverified, pilot plan |
| `show_feedback_cards` | public (`/api/v1/mcp/public`) | only what the caller passes (X-Ray `report.json` cards) | Feedback Intelligence results from a local run |

Every tool also returns a Markdown fallback in `content` (header as a link, items, signature, attribution) for hosts
that do not render UI. Tools are read-only and declare `_meta.ui.resourceUri` plus ChatGPT's `openai/outputTemplate`.

**Logo:** the header button sends `ui/open-link` with the platform URL. The URL is the founder-confirmed canonical one
(`platform_url.canonical` in `docs/brand/rafiq-identity.json`); until it is set, it is the public GitHub project.

**Data protection:** the tenant endpoint keeps the existing per-tenant token, isolation and read-only scope, and never
returns customer review text. The public endpoint has no tenant and no database access (only an HMAC'd per-minute
rate-limit bucket), does not show feedback ids, is limited to 60 requests per minute per client, and is **off** unless
`CFI_PUBLIC_MCP_ENABLED=true`.

## Tested here

- `tests/test_mcp_apps_cards.py`: resource and tool metadata, structured content and text fallback, tenant isolation,
  no customer text, R&D sources flagged, public endpoint off by default / data-free / rate limited.
- `tests/test_mcp_apps_cards_browser.py`: the card in a sandboxed iframe inside a minimal MCP Apps host
  (`tests/fixtures/mcp_apps_host.html`): `ui/initialize` → `ui/notifications/initialized` → tool result → render,
  `size-changed`, HTML in data shown as text, logo click sends `ui/open-link` with the platform URL; desktop and 380 px.

## Limits that block testing in ChatGPT today

1. **Hosting:** ChatGPT and Claude reach MCP servers over public HTTPS only. Deploying is pending owner approval.
2. **Authentication:** ChatGPT developer-mode apps support OAuth, no authentication, or mixed; they cannot send the
   static per-tenant bearer token Rafiq uses now. So:
   - the **public** endpoint (no auth, no business data) can be tested as soon as it is deployed;
   - the **tenant** endpoint needs an OAuth 2.1 authorization server (PKCE, client registration, protected-resource
     metadata) in front of the existing tokens. Not built; needs a decision.
3. **Plans:** developer mode is available on web for paid ChatGPT plans; check the owner's plan and workspace settings.

## Manual test in ChatGPT (after deployment is approved)

1. Deploy with `CFI_PUBLIC_MCP_ENABLED=true`; confirm `POST https://<api>/api/v1/mcp/public` answers `ping`.
2. ChatGPT → Settings → turn on Developer mode → create an app with the URL above, authentication **No authentication**.
3. In a **new** conversation, enable the app and ask: «اعرض كارت رفيق» → expect the identity card; click the logo →
   ChatGPT should ask to open the platform link.
4. Run the X-Ray locally, then ask ChatGPT to show `report.json` cards with `show_feedback_cards` → expect the
   feedback card; then R&D cards with `show_rd_solutions` → unverified sources must show as unverified.
5. Record for each step: rendered or text only, logo opened or blocked, Arabic RTL correct, attribution visible.
Repeat in Claude (custom connector) — same limits on authentication.
