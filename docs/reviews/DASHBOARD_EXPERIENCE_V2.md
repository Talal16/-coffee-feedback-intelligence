# Rafiq Dashboard Experience V2 — Local Product Review

**Review date:** 2026-12-17  
**Branch:** `feat/dashboard-experience-v2`  
**Base:** `origin/feat/staff-pwa` at `3f4125895e1226e550c1e7255b62fa073b70f233`  
**Environment:** local development API on port 8100, Vite dashboard on port 5176, isolated SQLite file `rafiq-v2-demo.db` (ignored by Git). No external deployment.

## What changed

- Replaced overview-card calculations based on the latest 50 feedback rows with a tenant-scoped API summary over database records.
- Added 30-day daily feedback volume, validated branch comparisons, a recurring-word count labeled as an unclassified signal, action status counts, overdue count, and a bounded evidence-linked recent-feedback list.
- Added a responsive overview layout, a synthetic-data notice, and Arabic labels for the new sections. Branch and customer-authored text remains as stored.
- Added a generator for reproducible, explicitly synthetic, source-ID-bearing CSV demo records.

The summary endpoint returns total feedback by quality status and an all-time average rating across rated validated feedback. Trend, branch comparisons and recurring words cover the requested time window and use validated records only. The recent list is capped at eight records. The endpoint and issue query filter by the authenticated tenant. Recurring terms are word counts, not semantic themes or causal findings.

## Synthetic data and live API evidence

The local review workspace has 96 generated feedback records across three catalog branches and two catalog products. All feedback text carries `[SYNTHETIC DEMO]`; source IDs begin with `SYNTHETIC-RAF-`. They were imported through the authorized CSV endpoint and processed by quality validation. The action is explicitly marked synthetic and cites three imported feedback IDs.

Observed API response values:

- 96 total and validated feedback records; 0 pending; 0 quarantined.
- Average rating: 3.48/5 across 96 rated validated records (the UI rounds to one decimal place).
- 90 validated records in the last 30 days.
- Branch counts: Zamalek 31, New Cairo 30, Nasr City 29.
- One open issue/action; zero overdue.

Reproduce a CSV with `python scripts/generate_dashboard_demo.py --as-of 2026-12-16 --output output/playwright/rafiq-synthetic-demo.csv`. Use the existing authorized CSV import flow and confirm source permissions only for a local synthetic workspace.

## Screenshots

Captured from the running local dashboard with Playwright CLI after API-key connection:

- Desktop, 1440 × 1000: [dashboard-v2-desktop.png](../../output/playwright/dashboard-v2-desktop.png)
- Mobile English, 390 × 844: [dashboard-v2-mobile.png](../../output/playwright/dashboard-v2-mobile.png)
- Mobile Arabic RTL, 390 × 844: [dashboard-v2-mobile-ar.png](../../output/playwright/dashboard-v2-mobile-ar.png)

Screenshots and the generated CSV are local review artifacts under the Git-ignored `output/playwright/` directory. They contain synthetic feedback only.

## Browser review

- English desktop layout at 1440 px: `documentWidth=1440`, `viewport=1440`.
- English mobile layout at 390 px: `documentWidth=390`, `viewport=390`.
- Arabic RTL mobile layout at 390 px: `documentWidth=390`, `viewport=390`, root `lang=ar`, `dir=rtl`.
- The actions view showed the synthetic improvement action, current status, assigned demo owner, and the existing owner approval workflow.
- Before the local API key was connected, the browser logged two expected 401 responses from the existing `/auth/session` checks. The dashboard loaded tenant data after the API key was connected. React DevTools and an input/form accessibility notice also appeared in the local console.

## Verification

- `python -m pytest tests/test_dashboard_summary.py tests/test_synthetic_e2e_pipeline.py -q` — 2 passed.
- `ruff check cfi/api/routes/dashboard.py tests/test_dashboard_summary.py apps/api/main.py` — passed.
- `npm ci` in `apps/dashboard` — completed; npm reported 2 high-severity advisories in the dependency tree.
- `npm run build` in `apps/dashboard` — passed after the final translation changes.
- The synthetic generator produced 96 rows; a local inspection confirmed every row has the synthetic label and stable synthetic ID prefix, with three branch IDs and two product IDs.

## Limits and next review

- This is a local product-review slice on a feature branch; it is not merged, deployed, or a production readiness certification.
- The visible list and branch comparison currently do not expose date-range or branch filters. The summary API accepts a bounded 7–90 day window; the initial dashboard requests 30 days.
- Recurring terms are simple word counts and may include generic words; they are intentionally not represented as classified themes.
- The broader customer, staff PWA, analyst, authorization-by-role visual states, and all dashboard journeys need their own review before calling the whole V2 experience complete.
- No CI run or PR was created in this task.

## Agent-Native redesign review

The overview surfaces pending owner approvals and overdue actions. The action board reads persisted issue and task records and displays five stages, role and branch context, a branch filter, and the next permitted action. The local synthetic workspace has an example in each stage. From the feedback inbox, a validated record can open a proposal with its evidence ID attached.

- [Latest overview, English desktop](../../output/playwright/rafiq-agent-overview-desktop.png)
- [Action board, English desktop](../../output/playwright/rafiq-action-board-desktop.png)
- [Action board, Arabic mobile](../../output/playwright/rafiq-action-board-mobile-ar.png)
- [Design and implementation stages](../product/AGENT_NATIVE_RAFIQ.md)

Playwright verified that submitting a draft from a validated record persisted one evidence ID. The owner approved the issue, created a branch task, marked it done and verified it. Browser checks found a saved card in every lane and no document overflow at 1440 px and Arabic RTL 390 px. API regression run had 9 passing tests. The dashboard build passed. The synthetic marker on the overview now requires explicit development configuration via VITE_RAFIQ_SYNTHETIC_DEMO=true.

The current role-based task API scopes records to tenants. The branch selector filters what the board displays. Named membership assignments, authorization by branch, and recurring agent runs are planned. The Rafiq Business Developer skill is available to coding agents through the repository start page.

## Workspace redesign review

The [workspace screen plan](../product/RAFIQ_WORKSPACE_DESIGN.md) precedes the implementation. The overview now shows a briefing, an approval queue with task phase counts, feedback trends with 7/30/90 day windows, a branch comparison and evidence links. The customer inbox searches the tenant's feedback on the server and supports branch and quality filters and pagination. A record opened from the overview, analysis or a task resolves to the same tenant-scoped detail. Validated records can create linked improvement drafts.

Current browser captures from the local synthetic workspace:

- [Operations overview on desktop](../../output/playwright/rafiq-workspace-overview.png)
- [Customer inbox on desktop](../../output/playwright/rafiq-workspace-inbox.png)
- [Action board on desktop](../../output/playwright/rafiq-workspace-board.png)
- [Operations overview in Arabic on mobile](../../output/playwright/rafiq-workspace-overview-mobile-ar.png)
- [Action board in Arabic on mobile](../../output/playwright/rafiq-workspace-board-mobile-ar.png)

Verification covered live period switching, evidence drilldown from the overview and a board proposal, search with an empty result, validation filter, pagination, a draft with a linked record and 1440 px English desktop / 390 px Arabic RTL layouts. The tested overview displayed 97 feedback records and 96 rated validated records. Focused pytest: 9 passed with one dependency deprecation warning. Dashboard build and focused Ruff passed.

Task routing is still role-based within a tenant. Branch selection filters the board display. Personal responsibility, branch authorization and scheduled business developer runs remain separate delivery steps.

## Quality Journey product review

[Storyboard](../product/QUALITY_JOURNEY_STORYBOARD.md) · [Research handoff for agents](../business-analyst/DISCOVERY_HANDOFF.md)

The first screen presents a problem, the proposed change, its evidence and the next action. Four chapters follow Feedback → Intelligence → Action → Improvement. The action screen shows one stage at a time with explicit responsibility and next steps. On a phone, opening feedback replaces the list with the record until the owner returns.

- [Desktop journey](../../output/playwright/rafiq-quality-story-desktop.png)
- [Arabic mobile journey](../../output/playwright/rafiq-quality-story-mobile-ar.png)
- [Arabic mobile proposal and next action](../../output/playwright/rafiq-quality-action-mobile-ar.png)
- [Arabic mobile research handoff](../../output/playwright/rafiq-quality-research-mobile-ar.png)

Playwright verified a 390 px RTL layout without horizontal overflow, stage switching, evidence navigation, completed-work navigation and persisted research. A separate 390 px run verified a linked draft, owner approval, branch assignment, recording the work and verification. The repository guide and skill now instruct agents to inventory, collect through approved sources and hand off what was learned. The local example uses synthetic first-party feedback and marks the competitor source as awaiting permission. It makes no claim to have collected competitor data.

## Bilingual visual journey

Each phase has a numbered icon tile, its own color, a short action prompt and a visible selected state. Desktop shows a connected row with arrows that mirror in RTL. Mobile uses a two-by-two layout in reading order. All stage labels and prompts follow the chosen app language, and the browser keeps that choice after reconnection.

- [English desktop](../../output/playwright/rafiq-journey-visual-desktop-en.png)
- [Arabic desktop](../../output/playwright/rafiq-journey-visual-desktop-ar.png)
- [English phone](../../output/playwright/rafiq-journey-visual-mobile-en.png)
- [Arabic phone](../../output/playwright/rafiq-journey-visual-mobile-ar.png)

## Authorized research review

The latest dashboard connects automatically to a synthetic workspace when the explicit loopback development flag is set. The **Run research** control refreshes eligible approved business connectors and competitor pages, saves source outcomes, and produces evidence-linked proposed changes with a measurement window. Business validation and competitor data remain separate. The local browser run used synthetic records and no live provider access. Automated integration tests supplied fixture responses through the production collector paths.

- [Journey on port 5176](../../output/playwright/rafiq-main-journey-local.png)
- [Research report on desktop](../../output/playwright/rafiq-main-research-desktop.png)
- [Research report in Arabic on mobile](../../output/playwright/rafiq-main-research-mobile-ar.png)
- [Message for the next demo chat](RAFIQ_DEMO_CHAT_HANDOFF.md)
