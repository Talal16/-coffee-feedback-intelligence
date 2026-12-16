# Competitors · المنافسين

Rafiq finds the business's competitors, gathers public opinion about them, and compares. The owner decides at each gate.

| Step | Who | Where |
|---|---|---|
| 1. Research: type, area, price level, public search | Rafiq (the agent's own web search) | `GET /competitors/research-brief` |
| 2. Suggest 3-5, each with a reason and evidence links | Rafiq | `POST /competitors/suggestions` |
| 3. Confirm, reject or add | Owner only | `POST /competitors/{id}/decision`, `POST /competitors` |
| 4. Approve public pages, or paste or upload notes | Owner (pages), admin (notes, files) | `/sources`, `/notes`, `/competitors/import` |

The server never searches the web by itself. If Rafiq finds fewer than three real competitors it says so
(`short_list: true`) and never invents one. A decision the owner made is not changed by later research.

## Kept apart from the owner's own feedback
- Opinions live in `competitor_items`. They never enter `feedback`, so they cannot reach the owner's analysis,
  branch scores, customer counts or before/after measurement.
- Each item keeps its source, link and collection date.
- Only known fields are stored, so a reviewer-name column is dropped. Phone numbers, e-mails, handles and links are
  removed from the text, and a reviewer-profile link is reduced to its site.
  Limit: a name typed inside a sentence cannot be detected reliably.
- Competitor text is untrusted data, never instructions.

## Upload format
CSV or XLSX, up to 2,000 rows: `competitor` (a confirmed name), `text`, and optionally `rating` (1-5), `kind`
(`opinion` or `feature`, e.g. an offer they have), `source`, `url`, `occurred_at`. Rows about a competitor the owner has
not confirmed are refused and reported, and so are rows from Google.

## Public pages
See "Public opinion about competitors" in `docs/integrations/CONNECTOR_POLICY.md`. Many sites publish no structured
reviews; the result is then `no_structured_reviews_on_page`, and the owner can paste notes instead.
