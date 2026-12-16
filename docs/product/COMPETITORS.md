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

## Comparison
`GET /competitors/comparison`. Deterministic and local: fixed Arabic and English word lists per topic (speed, staff,
quality, price, cleanliness, comfort, Wi-Fi, parking, delivery, variety), read clause by clause. No model, no external call.
- **Per competitor:** strengths (60% or more praise), weaknesses (40% or less), and the offers or features listed.
- **Against the owner:** better or worse needs a difference of at least 20 points. A gap is a topic people complain
  about in at least two measured businesses, and nobody does well.
- **Minimums:** 10 opinions per business and 3 mentions per topic, from the last 365 days. Below that: `not_enough_data`.
- Every answer is labelled "Public opinion, not verified fact" and carries sample counts and links.
- Word matching misses sarcasm and unusual phrasing. Read the linked evidence before acting.

## Actions
`GET /competitors/actions` suggests up to five: close a gap with a competitor, lead where everyone is weak, keep a
strength, or try an offer of your own. If the evidence supports fewer than two, fewer are shown. Nothing is padded.

`POST /competitors/actions` sends chosen ones to the normal approval gate as *proposed* issues. After the owner approves,
tasks and before/after work as for any action. `origin` and `evidence_links` (migration `0030_issue_origin`) show where it
came from. `evidence_ids` holds only the owner's own complaints, because resolving an action tells those customers it is fixed.

Wordings are fixed templates about the owner's own business, so collected text cannot write an action. Rafiq never
suggests fake reviews, attacking a competitor, approaching its customers, or copying its protected material.

## Where it shows
- **Dashboard:** the Competitors tab (Arabic and English).
- **Rafiq's MCP server:** `list_competitors`, `compare_competitors`, `get_competitor_actions`. Read-only, with no collected wording.
- **On the owner's computer:** `scripts/try_my_business.py --competitors competitors.csv --confirm-competitors "A,B"`.
  The file takes the upload columns above plus the research columns `area`, `type`, `price_level`, `reason`, `evidence_url`, `link`.
- **Demo:** `python scripts/demo.py` includes invented competitors.
