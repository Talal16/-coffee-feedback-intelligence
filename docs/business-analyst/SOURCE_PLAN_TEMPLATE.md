# Source Plan Template

Complete one block per candidate source **before** any connection, import, or credential exchange. Each source needs explicit owner approval. Credentials are never written in this document.

## Source: `<name>`

- **Source type:** CSV/XLSX upload | QR form | official API connector | other (state)
- **Access method:** the official method the provider documents. No scraping, no unofficial exports.
- **Account owner:** name and role (not credentials)
- **Requested scope:** exact fields and date range
- **Known limits:** rate, row, or size limits from provider or CFI policy
- **PII risk:** none | low | high, with the reason
- **Consent / permission basis:** how the business is authorized to share this data
- **Revocation path:** how access is removed and who does it
- **External AI transfer:** not approved (default) | approved for this source only
- **Owner approval:** pending | approved | declined, with date
- **Verification after setup:** the response or test that proves the connection works

## Rules

- Approval is required before any import, connection, or credential exchange. CFI and the Business Analyst never request passwords, one-time codes, or payment details.
- Excluded sources (including Google Maps review exports or scraping) are not planned.
- Record only verified outcomes as "connected." A planned source is "pending."
