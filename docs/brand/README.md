# Rafiq brand

Rafiq (Arabic: رفيق, "companion") is the assistant name for CFI and the parent brand of the Rafiq products.
Identity v2, approved by Talal Ibrahim on 2026-12-24. Decision record: [ADR 0003](../decisions/0003-rafiq-identity-v2.md).

| Read | For |
| --- | --- |
| [STORY.md](STORY.md) | What the mark means. Canonical wording, Arabic and English |
| [BRAND_DNA.md](BRAND_DNA.md) | Mission, pillars, voice |
| [DESIGN_PRINCIPLES.md](DESIGN_PRINCIPLES.md) | How to extend the identity |
| [rafiq-identity.json](rafiq-identity.json) | Names, headers and rules that skills and code read |

## Marks

All files are drawn by `scripts/build_brand_assets.py`, which also writes every copy in the apps and skills. Do not edit an SVG by hand: change the script, run it, and `--check` in the tests keeps the copies identical.

| File | Use |
| --- | --- |
| `mark.svg` | main mark on its tile: favicon, header, app icon |
| `mark-on-light.svg`, `mark-on-dark.svg` | the mark without a tile |
| `mono.svg` | single colour |
| `avatar.svg` | square with a safe margin for round avatars (WhatsApp, Instagram, TikTok) |
| `lockup.svg`, `lockup-on-dark.svg` | mark, both wordmarks and the attribution line, all outlined |
| `wordmark-ar.svg`, `wordmark-en.svg` | the lettering alone |

### Products: same frame, a shape for each

| File | Product | Shape |
| --- | --- | --- |
| `product-finance.svg` | Rafiq Finance, رفيق المال | equals sign: a balanced account |
| `product-feedback.svg` | Rafiq Feedback Intelligence | speech bubble |
| `product-growth.svg` | Rafiq Growth Intelligence | rising steps |
| `product-rd.svg` | Rafiq R&D | search lens |

Rafiq Business Improvement has no approved shape yet; it uses `mark.svg`.
At 16 px the product shapes start to look alike. Use `mark.svg` for browser tabs.

### Assistant states

| File | Use |
| --- | --- |
| `state-thinking.svg` | analysis running |
| `state-happy.svg` | good news, a check passed |
| `state-celebrate.svg` | verified improvement |
| `state-alert.svg` | approval needed or an alert |
| `state-away.svg` | outside hours or paused |
| `state-tip.svg` | tips and reminders |

## Palette

| Token | Hex | Use |
| --- | --- | --- |
| ink | #12211F | body text, dark surfaces, the "you" letter on light |
| brand | #0F5E5A | primary buttons, links, the Rafiq letter on light |
| brand-light | #5FB8AE | the Rafiq letter on dark |
| accent | #D99A1E | the value: one highlight at a time, never small text on light |
| surface | #EEF1F0 | page background |
| muted | #55625F | secondary text |
| success | #3F7D5A | validated and positive states |
| danger | #B3412E | errors and destructive states |

Product colours: finance #5E9C2E, feedback #E8765A, growth #6C8CF5, R&D #B58AE8. They only support the shapes. Never tell products apart by colour alone.

Font: IBM Plex Sans Arabic, listed first in both apps. It is not bundled yet. Until it is self-hosted, browsers fall back to the system font. Do not load it from a third-party CDN: that sends visitors' requests to the provider.

## Rules

- Use the state that matches the message type. Default to `mark.svg` when no type applies. The mapping is in `apps/dashboard/src/brand.tsx` (`expressionFor`).
- Do not recolour the marks, add effects, stretch them or put a dot above the ر (it becomes ز).
- In text-only places use ◆, the diamond, before the name: `◆ رفيق | Feedback Intelligence`.
- Show "Powered by Coffee Feedback Intelligence" with a link to https://github.com/Talal16/-coffee-feedback-intelligence wherever a dashboard, portal or report is shown. Do not remove it.
- Do not use a state to claim a result that has not been verified. Celebrate only after a verified improvement.

## Still open

- Similarity and trademark search. Not done; do not claim the mark is registered or unique.
- Recognition test with people who do not know the project. If anyone reads it as a scanner or QR app, revisit the mark.
