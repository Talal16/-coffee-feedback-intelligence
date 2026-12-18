# Public Rafiq hub

One public place for the Rafiq products, the Business X-Ray, the skills and the services people can request. Arabic is the main language; English lives under `/en/`.

**Status:** implemented and tested in this repository. It is not hosted yet.

## Run it
```
python scripts/build_hub.py
python -m http.server 8090 --bind 127.0.0.1 --directory apps/hub/dist
```
Then open http://127.0.0.1:8090. The build needs only Python 3.12, and any static host can serve `apps/hub/dist`.

## Where the content comes from
| Content | File |
| --- | --- |
| Products | `docs/product/RAFIQ_PRODUCTS.json` |
| Skills, versions, permissions, install status | `docs/product/RAFIQ_SKILLS.json` |
| Results people can request | `docs/product/RAFIQ_RESULTS.json` |
| Contact link | `docs/CONTACT.md` |
| Example reports | `examples/business-xray/`, rendered by the X-Ray skill |
| Page text and layout | `scripts/build_hub.py`, `apps/hub/static/` |

## What it does with data
Nothing is stored or tracked. The request form builds a WhatsApp message in the visitor's browser; the visitor reads it and sends it. Talal approves scope and price before any commitment, and the site takes no payment.

There is no founder area here. It belongs in a separate service with server-side sign-in, as described in [RAFIQ_UNIFIED_HUB.md](RAFIQ_UNIFIED_HUB.md).

## Skills and the installer
`scripts/rafiq_install.py` copies a skill from this checkout into an agent's skill folder. It checks the files against the registry, shows what it will write, waits for approval, and can undo or remove the install. It downloads nothing and needs no administrator rights.

| Platform | Status |
| --- | --- |
| Claude Code | `rafiq-business-xray` tested on 2026-12-18 with version 2.1.351 on Windows: installed in a project, listed by a new session, then removed. The skill has not been run by the model in that test. |
| Codex, Antigravity | Folder taken from the provider's documentation. Not tested. |
| ChatGPT | The provider documents a manual upload on some plans. Not tested, and the installer does not cover it. |
| Cursor | No official method confirmed. |

The digest catches a changed or damaged checkout. It is not a signature, so it does not prove who published the files.

After editing a skill, raise its `version`, then run `python scripts/rafiq_install.py refresh-registry`.

## Adding a result or product
Add a complete entry in both languages to the registry and run `pytest tests/test_rafiq_hub.py`. The tests check links, required fields, attribution and the [manifesto](RAFIQ_MANIFESTO.md) wording.
