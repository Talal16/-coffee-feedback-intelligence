# QR Feedback Portal

Mobile-first feedback without mandatory accounts. Dynamic QR identity per branch/table/receipt/product/business location; stable IDs allow survey changes without reprinting. Short flow: rating, optional topic, optional free text, optional product/branch/order context. Anonymous by default. Optional identity/order association requires transparent purpose, consent, retention, and access controls. Preserve QR source ID/campaign. Provide branded printable PDF templates and Powered by Coffee Feedback Intelligence attribution. Rate-limit abuse without blocking legitimate customers.
## Owner branding and QR posters (shipped)

- **Logo:** Dashboard → "Logo & QR" (admin/owner). `PUT /api/v1/branding/logo` accepts PNG or SVG up to 512 KB.
  PNGs are decoded and re-encoded (metadata stripped, capped at 1024 px). SVGs are parsed with defusedxml (no DTD/entities)
  and rebuilt from an allow-list: no scripts, event handlers, `foreignObject`, external `href`/`url()` or CSS imports.
  Logos are served with `Content-Security-Policy: default-src 'none'; sandbox` and `nosniff`. For SVG logos the dashboard
  also uploads a browser-rendered PNG so posters can print it. Stored per tenant in `tenant_brand_assets`.
- **Poster:** `GET /api/v1/qr/targets/{id}/poster?format=pdf|png&size=a4|a5|share`. Business logo at the top, the QR in
  the middle, Rafiq and «رفيق بيسمعك · Powered by Coffee Feedback Intelligence» at the bottom. PDFs are exact A4/A5 pages
  at 200 dpi. The fixed Arabic/English artwork lives in `cfi/assets/poster/` and is regenerated with
  `scripts/render_poster_assets.mjs` (the server has no Arabic text shaping, so it never draws text itself).
- **Public:** the portal reads `GET /api/v1/public/qr/{token}/branding` and `/logo`; access is by QR token, never tenant id.
- The dashboard offers PDF A4, PDF A5, PNG, copy link and share (Web Share API with the PNG, falling back to the link).

## Branch review · QR availability

An owner or admin can use `PUT /api/v1/qr/targets/{id}/availability` with a JSON boolean
`{"active":false}` to pause a target. Use `GET /api/v1/qr/targets?include_paused=true`
to list its status and the same PUT with `true` to resume after checking the branch and product.
The default list omits paused targets. Pausing makes the public QR portal unavailable for
new requests, including follow-up through that QR, and disables new posters and images.
Prior feedback remains stored. Requests already in progress can finish. Resuming reuses
the same link. Pause is not token rotation or deletion. Use only with owner authorization.
This endpoint is available for review on the branch. No dashboard switch or production rollout yet.
