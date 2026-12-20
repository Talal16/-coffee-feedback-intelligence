# Rafiq brand

Rafiq (Arabic: رفيق, "companion") is the assistant name for CFI. Approved by Talal Ibrahim.

## Palette

| Token | Hex | Use |
| --- | --- | --- |
| brand | #0F5E5A | primary buttons, favicon background, links |
| surface | #F5EDE3 | page background |
| ink | #2B1E17 | body text, sidebar background |
| accent | #D99A1E | stars and highlights |
| success | #3F7D5A | validated and positive states |
| danger | #B3412E | errors and destructive states |

Font: IBM Plex Sans Arabic, listed first in both apps. It is not bundled yet. Until it is self-hosted, browsers fall back to the system font. Do not load it from a third-party CDN: that sends visitors' requests to the provider.

## Marks

| File | Use |
| --- | --- |
| `2a-ra-eyes.svg` | main mark: favicon and header logo |
| `lockup.svg` | mark with wordmark, for wide headers and print |
| `mono.svg` | single colour, for places where colour is not available |
| `2c-ra-bubble-eyes.svg` | WhatsApp avatar |
| `2b-ra-wink.svg` | tips and reminders |
| `e-happy.svg` | good news |
| `e-celebrate.svg` | verified improvement |
| `e-thinking.svg` | analysis running |
| `e-alert.svg` | approval needed or an alert |
| `e-away.svg` | outside hours or paused |

Copies live in `apps/dashboard/public/brand/`, `apps/customer-portal/public/brand/` and here. Keep them identical when you update the originals.

## Rules

- Use the expression that matches the message type. Default to `2a-ra-eyes.svg` when no type applies. The mapping is in `apps/dashboard/src/brand.tsx` (`expressionFor`).
- Do not recolour the marks, add effects or stretch them.
- Show "Powered by Coffee Feedback Intelligence" with a link to https://github.com/Talal16/-coffee-feedback-intelligence wherever a dashboard, portal or report is shown. Do not remove it.
- Do not use an expression to claim a result that has not been verified. Celebrate only after a verified improvement.

## Brand philosophy and future design direction
Read [Brand DNA](BRAND_DNA.md) and [Arabic-first design principles](DESIGN_PRINCIPLES.md). These guide future work without replacing the approved assets above.
