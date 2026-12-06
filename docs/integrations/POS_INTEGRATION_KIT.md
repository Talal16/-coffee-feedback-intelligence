# POS integration kit

Goal: connect any owner's POS with **no new code**. The business analyst (BA) gathers the provider's documentation, fills a declarative spec, and the generic runner in `cfi/services/connectors/declarative.py` does the rest. Reference: `cfi/services/connectors/specs.py` (Loyverse).

## 1. Ask the owner (BA, short round)

1. Which POS or sales system does the business use? (name, version if known)
2. How many branches and devices use it?
3. Is it cloud-based (the vendor's back office) or only on-device?
4. Do you (the owner) control the account and can you create an API token or grant access yourself?
5. Which data do you want: sales receipts, items, or stock?
6. How far back do you need history?

Record unknowns as **unknown**. Do not guess a vendor's API.

## 2. Ask the owner to request from the vendor

Send the owner this list (in Arabic or English):

- The vendor's public API documentation link.
- How to create an API token or an OAuth app for the account, and who must approve it.
- The base URL, the list endpoint for sales receipts, and its pagination method.
- The rate limit and any date/time or store filters.
- Confirmation that read-only access is available for this account.

Do not ask for the owner's password, one-time codes, or payment details. CFI never needs them.

## 3. BA writes the spec

Copy the Loyverse example and fill the fields from the vendor docs. Rules the validator enforces:

- `base_url` must be HTTPS. Localhost, IP literals and IPv6 literals are refused.
- Only read-only `GET` list calls. No write endpoints.
- Cursor pagination only (`cursor_key` and `cursor_param`), with a page size of at most 250 and `max_pages` of at most 100.
- Field paths are dotted names into the response. Transforms are limited to `none`, `number`, `iso_datetime` and `is_set`.
- `external_id` is required. A record without one fails the sync with a code.

## 4. Verify

1. Run `validate_spec` on the spec. It must pass.
2. Test with the owner's token in the vendor's sandbox or on a small date range.
3. Check that personal fields (customer names, phone numbers) are absent from the output. The runner keeps only mapped fields.
4. Record the owner's approval in the source plan (`docs/business-analyst/SOURCE_PLAN_TEMPLATE.md`) before any sync.

## 5. Owner-side steps (what the owner does)

- Create the API token or OAuth app in the vendor back office.
- Enter the client ID and secret in CFI under the connector settings. Secrets are stored encrypted per tenant.
- Approve the scope. Revoke at any time from the vendor back office.

## Limits

- No scraping, no unofficial exports, no sharing of credentials.
- The generic runner does not handle write-back, webhooks, or vendor-specific auth beyond bearer tokens. Those need a reviewed change.
- Sales records are not customer feedback. They feed sales reporting, not the feedback pipeline, until an owner decision says otherwise.
