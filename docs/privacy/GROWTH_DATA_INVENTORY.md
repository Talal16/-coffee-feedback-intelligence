# Rafiq Growth Intelligence — data inventory, retention and disclosure

Status: implemented in code, **collection off by default** (`CFI_GROWTH_COLLECTION_ENABLED=false`).
Retention periods below are provisional and must be confirmed after legal review before collection is enabled.
This is engineering documentation, not legal advice.

## What is collected

| Table | Content | Personal data? | Retention (provisional) | Who can read |
| --- | --- | --- | --- | --- |
| `growth_daily_counts` | One counter per UTC day and combination of closed-list dimensions (event name, platform, channel, campaign slug, product, skill, status, problem / industry / research category, experiment status, language, identity and package version) | No identifiers and no free text. Small segments could still point to one business, so the dashboard suppresses segments below `CFI_GROWTH_MIN_COHORT` (default 5) | `CFI_GROWTH_AGGREGATE_RETENTION_DAYS` = 760 (about 25 months) | Founder, through the token-protected dashboard |
| `growth_event_receipts` | `event_id` (random UUID per event) and receive time, only to drop duplicates | Operational identifier; not linked to anything | `CFI_GROWTH_RECEIPT_RETENTION_DAYS` = 7 | Nobody through the API |
| `growth_rate_buckets` | HMAC of client address + minute, request count | Pseudonymous; the raw IP is never stored | 1 day | Nobody through the API |
| `growth_access_log` | Founder-dashboard action, allowed/denied, query parameters | No | `CFI_GROWTH_ACCESS_LOG_RETENTION_DAYS` = 365 | Database operator |

Never collected: names, emails, phone numbers, account or tenant ids, chat transcripts, customer review text,
uploaded files, API keys or secrets, precise locations, employee-level activity, cookies, localStorage ids,
device fingerprints. The schema rejects unknown fields (`extra="forbid"`), so a page cannot add them.

Retention is enforced by `purge_expired()` on every accepted event batch and by
`POST /api/v1/growth-intelligence/founder/purge`.

## Sources of events

- **Rafiq-owned pages** (`client.js`): only `landing_opened`, `product_viewed`, `install_clicked`,
  `quick_win_selected`, `research_accepted`, `result_feedback_*`, `workflow_abandoned`. A page cannot record an
  installation, an analysis, a research completion or a verified outcome.
- **Rafiq server** (observed, not reported by users): `feedback_analysis_completed/failed` (analysis jobs and
  on-demand analysis), `action_approved`, `action_completed` (first transition to resolved/closed),
  `outcome_verified` (first time the recorded outcome meets its target), `skill_invoked` (MCP tool call).
  Synthetic demo tenants are skipped. No tenant id is written.
- **Text-only skills** in ChatGPT, Claude, Codex and Antigravity send nothing. See
  `docs/product/RAFIQ_HOST_MATRIX.md`.

## Separation of purposes

- Product analytics (this system) is separate from any permission to use a business's results in marketing.
  Named case studies or testimonials need a separate, explicit opt-in from that business; nothing here records it.
- The dashboard's marketing statements are totals with period, definition and coverage. Demo data must never be
  published as customer results.
- Raw telemetry is never sent to an external AI provider; insights are deterministic rules.

## Known limitations

- Suppression is per segment. Because totals are shown, a suppressed segment can sometimes be worked out by
  subtraction (complementary suppression is not implemented). The dashboard is founder-only for this reason;
  do not publish segment tables.
- Counts cover only surfaces that report events; they are a lower bound, not market totals.

## Before enabling collection (founder checklist)

1. Publish a disclosure on every page that loads `client.js` (what is counted, that no identifiers are kept,
   and the retention periods), and link it from the page footer.
2. Legal review under Egypt's Personal Data Protection Law No. 151 of 2020 and its Executive Regulations
   (Ministerial Decree No. 816 of 2025, issued November 2025, with a one-year compliance window). Confirm the lawful
   basis, the records-of-processing entry, and whether hosting outside Egypt needs a cross-border transfer permit
   for the short-lived rate-limit and receipt data.
3. Confirm each host's rules (ChatGPT, Claude, Codex, Antigravity marketplaces) before adding any in-host telemetry.
4. Set `CFI_RATE_LIMIT_SECRET`, `CFI_GROWTH_FOUNDER_TOKEN_SHA256` (SHA-256 of a long random token kept by the
   founder), add the Rafiq page origins to `CFI_CORS_ORIGINS`, then set `CFI_GROWTH_COLLECTION_ENABLED=true`.
