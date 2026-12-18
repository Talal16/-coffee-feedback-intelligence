# Rafiq Hub — one product family, two access planes

**Status:** architecture decision / proposed implementation; not a claim that a unified app, private founder backend, or social listening integrations are deployed.

## Goal

Make **one public entry point** for every verified Rafiq specialty, and **one restricted founder workspace** for Talal. Keep source-of-truth product metadata in version control. Product catalog is not the same thing as shared customer data.

Current public product source of truth: `docs/product/RAFIQ_PRODUCTS.json` (currently Business and Finance). The public finance companion is linked from the repo at `https://rafiq-finance-2027.brownscone1024.chatgpt.site/products`. The separate companion code under `examples/rafiq-finance-journey` is a sample/source and should not be assumed to match the deployed site without verification.

## Public navigation (/)

- **Rafiq products (/products):** only verified entries from the product registry, with accurate beta/source/live labels; one click to each verified app.
- **Rafiq Business (/business):** feedback → intelligence → action → improvement, demos and owner onboarding; no customer's review data is publicly exposed.
- **Rafiq Finance (/finance):** link to the existing standalone financial companion; clear limits and privacy disclosure.
- **Rafiq Radar (/radar):** *research / waitlist only* until authorized discovery, coverage, terms and data-source quality have been validated. Do not advertise universal access to every Instagram/TikTok/Facebook/YouTube/X mention.
- Public help, privacy, terms, contact and product feedback.
- Branding and required attribution preserved.

## Founder navigation (/founder) — private

Require server-side authenticated founder identity and authorization on **every** page and API request, never just a hidden URL or frontend gate.

- **Overview:** status of Business, Finance, Radar, launches, unresolved blockers, errors, research and release gates.
- **Product registry:** propose, validate and publish product metadata only after an explicit approval/deployment workflow. Do not automatically copy an unreviewed feature into the public catalog.
- **R&D:** proposals, evaluation reports, experiments, source provenance and references; owner-only unpublished research stays in a separate private repo/store.
- **Feedback & metrics:** permitted site-level aggregate counters, suppression thresholds, opt-in product feedback, performance and error trends. Do not imply access to users' private ChatGPT conversations.
- **Radar operations:** approved source coverage, API costs/quotas, sync freshness, rate-limit failures, consent status, platform restrictions, provider evaluations, test datasets and publication checklist.
- **Releases & deployments:** GitHub PR/check statuses and a manual-approved release checklist; never store deploy credentials here in plaintext.
- **Billing & costs:** license/API/compute cost and plan experiments; segregate founder billing from tenant/customer financial records.
- **Owner controls:** access logs, audit, token revocation, export/delete requests, incident/backup status.

## Data and access boundaries

| Plane | Who | Data allowed | Storage |
| --- | --- | --- | --- |
| Public catalog | anyone | verified descriptions, links, non-sensitive content | public repo + deployed site |
| Product app | relevant authenticated/authorized customer | tenant-owned reviews, approvals, specific opted-in records | tenant-scoped CFI datastore |
| Founder analytics | verified founder only | aggregates and permitted operational metadata; no cross-tenant raw feedback by default | restricted backend/store |
| Founder R&D / strategy | founder only | unpublished roadmap, competitive research, partner offers, pricing assumptions | **private** repository/storage |
| Secrets | scoped service processes | credentials / OAuth tokens / signing secrets | managed secrets vault only |

**Non-negotiable:** This GitHub repository is **public**. A `private/` folder, ignored file, or hidden frontend route is NOT a private data boundary. Never commit commercial secrets, raw customer feedback, private pricing negotiations, credentials, customer identifiers or confidential R&D here. Use a separate private GitHub repository (e.g. `rafiq-founder-private`) and proper access controls or a founder-authorized service database. Link public design decisions back to sanitized summaries only. Keep Finance and Business records isolated, and use explicit separate consent for cross-product imports.

## Current verified implementation vs intended hub

- Implemented in the public repository: Business product code (FastAPI/React/tenant boundaries), feedback/quality/analysis framework, approved source connector scaffolding, Rafiq Manager agent routing skill, Finance standalone skill, versioned product registry, public site source example and documentation of an owner dashboard.
- In docs, the Finance companion's `/founder` area is described as requiring ChatGPT sign-in and configured founder identity. **This is a documented claim about the deployed companion, not a verified end-to-end access test.** The checked-in Next example does not contain a founder route. Verify and reconcile the deployed code and current source before reuse or promotion.
- Not verified here: direct access to local `C:\talal\-coffee-feedback-intelligence`, deployed site contents/runtime, deployed founder authentication, production connector credentials or live social platform coverage.
- Missing: a unified application shell and SSO/identity model, restricted founder backend, private source store, product publishing pipeline, cross-product aggregate metrics contracts and real Radar provider connections.

## Implementation slices

1. **Inventory and reconcile:** audit `main`, the actual deployed finance site, and any local-only changes; identify canonical source and release revision of each product; no overwrite of newer deployed code.
2. **Public unified catalog:** consume the registry server-side or at build time, render bilingual verified product cards with statuses and public policies, preserve links/branding. Add a contract test for all entries and link targets.
3. **Founder auth and private store:** verify server-side OIDC subject and allowlist; CSRF/session security; private API and DB; no anonymous access to `/founder` or aggregate endpoints intended as private. Require automated 401/403 and tenant-leak tests.
4. **Founder workspace:** build summary, product publishing approvals, R&D and private strategic notes from actual source data; no fake KPIs.
5. **Radar research MVP:** first inventory the available collection stages and `docs/integrations/CONNECTOR_POLICY.md`; use official APIs and explicitly permitted public pages; preserve consent, source URLs, rights, freshness, deduplication and evidence. Measure recall/precision against a labeled Cilantro-style sample of **synthetic or lawfully obtained data** before promising coverage.
6. **Release:** tests/security, privacy review, manual approval, deploy and verified smoke tests; document site URL and commit/ref afterward.

## Acceptance criteria

- Users find **all verified** Rafiq products in one public directory; unreleased modules clearly marked.
- Founder can reach private dashboard after identity verification; non-founder cannot load route *or API response*.
- Confidential R&D and credentials are not present in public git history/client bundles.
- No shared customer records between Finance, Business or Radar without explicit per-product legal basis/consent.
- Product registry changes and public site releases have explicit version/check status and are testable.
- Radar presents real discovered coverage and missing-source limitations instead of claiming 100% of web mentions.
