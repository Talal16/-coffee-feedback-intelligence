# Connector Catalog & Policy

For each connector document official method, auth type, scopes, fields, limits, rate limits, webhook/polling, freshness, pagination/checkpoints, retention, revocation, errors, support state. Patterns: OAuth, API keys, signed webhooks, CSV/XLSX, authorized read-only DB, Drive/Sheets, POS/CRM/support, social/messaging APIs, app-store APIs/exports, customer portal, Local Agent. Availability depends on provider API, account eligibility, export, scopes, terms; never promise universal access.

Official APIs/terms first. No scraping behind login, private messages without explicit scope/legal basis, rate-limit bypass, or access-control circumvention. Never read/reuse excluded Google Maps exports, and never scrape any Google product (Maps, Search, Business Profile, goo.gl, g.page). Secrets remain in customer-owned vault; connectors receive least-privilege references.

## Narrow public web collector (allowed under these rules only)
- Only hosts the owner names and attests that their terms permit this use. The collector checks the allowlist itself; the attestation is the owner's responsibility.
- robots.txt must be readable and must allow the path for the collector's user agent. If it cannot be read, nothing is fetched.
- No login, no cookies or credentials, no CAPTCHA or bot-check solving or routing around. The collector stops and reports instead.
- At least 10 seconds between requests to one host, at most 20 pages per run, 1 MB per page.
- Owner approves the source before its first run. Implementation: `cfi/services/connectors/public_web.py`, tests in `tests/test_public_web_collector.py`. No extractor is connected to the scheduler yet.

## Public opinion about competitors
The rules above apply, plus these (implementation: `cfi/services/competitor_collection.py`):
- Nothing is collected about a competitor before the owner confirms it. Rejecting it deletes what was collected.
- The owner approves each page, not just the host, and attests the site's terms. HTTPS only, one page per call.
- Only schema.org reviews, offers and amenities that the page publishes are read. Reviewer names are never read or stored.
- Google properties and app-store pages are refused, and pasted or uploaded rows that came from Google are refused too.
  The official store connectors return reviews only for the owner's own apps, so competitor app reviews are not available.
- Competitor opinion is stored in `competitor_items`, never in `feedback`.
