# Rafiq Finance companion source overlay

Live beta: https://rafiq-finance-2027.brownscone1024.chatgpt.site. These are the application-specific sources from the Sites Vinext starter. To reproduce, initialize a compatible Vinext + Sites project with D1 binding DB, copy the files into the corresponding app/db/public directories, render the repository's unchanged docs/brand/2a-ra-eyes.svg to public/rafiq.png (512×512), and generate/apply the migration as documented in the starter. The source does not include hosted project IDs, tokens, user data or node_modules. This is an overlay, not a standalone build. License: repository LICENSE.

## Rafiq identity kit (v1.0.0)

Every first-time visitor sees a Rafiq welcome card (header `✦ رفيق | Finance`, the promise «اسمع. افهم. حل. طوّر.», a start-chat button and the copy-instructions fallback). It is shown once per browser per identity version and stored locally only; nothing is sent. Every page uses the shared `RafiqHeader` (clickable, labelled logo) and `RafiqFooter` (signature + attribution) from `app/rafiq-brand.tsx`; the plan card carries the branded card header and signature. The start-chat prompt initialises the same identity in the new ChatGPT conversation.

- `app/identity.ts` is generated: edit `docs/brand/rafiq-identity.json`, then run `python scripts/build_rafiq_identity.py`. `tests/test_rafiq_identity.py` fails if it is stale.
- Logo destination: set `NEXT_PUBLIC_RAFIQ_PLATFORM_URL` once a canonical platform URL is confirmed. Until then the logo opens this site's home page.
