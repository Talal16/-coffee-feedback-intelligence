"""Generate every Rafiq identity copy from the single canonical definition.

Source of truth: docs/brand/rafiq-identity.json
Generated (do not edit by hand):
  - .agents/skills/<skill>/references/identity-kit.md   for every skill listed under "skills"
  - cfi/services/rafiq_identity_data.py                 identity constants for the API and MCP server
  - examples/rafiq-finance-journey/app/identity.ts      identity constants for the Rafiq Finance site

Each SKILL.md must also link references/identity-kit.md and name the canonical JSON; --check verifies that too.

Usage:
  python scripts/build_rafiq_identity.py          # write the generated files
  python scripts/build_rafiq_identity.py --check  # exit 1 if any copy is missing, stale or unlinked
"""

from __future__ import annotations

import json
import pprint
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CANONICAL = ROOT / "docs" / "brand" / "rafiq-identity.json"
SKILLS_DIR = ROOT / ".agents" / "skills"
PY_DATA = ROOT / "cfi" / "services" / "rafiq_identity_data.py"
SITE_TS = ROOT / "examples" / "rafiq-finance-journey" / "app" / "identity.ts"
# Identity for standalone skill scripts that run on the owner's computer (they cannot import the cfi package).
SCRIPT_IDENTITY = [SKILLS_DIR / "rafiq-business-xray" / "scripts" / "identity.json",
                   SKILLS_DIR / "rafiq-rd" / "scripts" / "identity.json"]
# The finance copy, referenced by tests and docs.
SKILL_REF = SKILLS_DIR / "financial-advisor" / "references" / "identity-kit.md"

GENERATED_NOTE = "Generated from docs/brand/rafiq-identity.json by scripts/build_rafiq_identity.py."
SKILL_LINK = "references/identity-kit.md"
CANONICAL_REL = "docs/brand/rafiq-identity.json"


def load() -> dict:
    return json.loads(CANONICAL.read_text(encoding="utf-8"))


def header(identity: dict, product_key: str, lang: str = "ar") -> str:
    product = identity["products"][product_key][lang]
    return identity["header_template"][lang].format(product=product)


def signature(identity: dict, product_key: str, lang: str = "ar") -> str:
    product = identity["products"][product_key][lang]
    return identity["signature_template"][lang].format(product=product)


def destination(identity: dict, product_key: str) -> str:
    urls = identity["platform_url"]
    return urls["canonical"] or urls["fallbacks"].get(product_key) or urls["fallbacks"]["family"]


def skill_reference(identity: dict, skill_id: str) -> str:
    v = identity["identity_version"]
    spec = identity["skills"][skill_id]
    key = spec["product"]
    product = identity["products"][key]
    contract = "\n".join(f"{i}. {item}" for i, item in enumerate(identity["response_contract"], 1))
    rules = "\n".join(f"- {rule}" for rule in identity["rules"])
    announcements = "\n".join(
        f"- {identity['products'][k]['display_en']}: «{text}»"
        for k, text in identity["announcements"].items()
    )
    headers = "\n".join(
        f"- {p['display_en']}: `{header(identity, k, 'ar')}` / `{header(identity, k, 'en')}`"
        for k, p in identity["products"].items() if not p.get("internal")
    )
    return f"""<!-- {GENERATED_NOTE} -->
# Rafiq identity kit — {product["display_en"]} (identity v{v})

Skill `{skill_id}` ({spec["role"]}) is part of the Rafiq family ({identity["family"]["ar"]} | {identity["family"]["en"]}).
Its product line is **{product["display_ar"]} | {product["display_en"]}**.
Brand promise: **{identity["promise"]["ar"]}** — {identity["promise"]["en"]}

If someone asks what the logo means, use this wording only: **{identity["story"]["ar"]}** {identity["story"]["detail_ar"]}
({identity["story"]["en"]} {identity["story"]["detail_en"]})

This file is generated. Do not restate or change Rafiq's name, branding, attribution or response rules
inside the skill; change `{CANONICAL_REL}` and regenerate.

## Header and signature for this skill

- Arabic header: `{header(identity, key, "ar")}`
- English header: `{header(identity, key, "en")}`
- Arabic signature: `{signature(identity, key, "ar")}`
- English signature: `{signature(identity, key, "en")}`
- Where links are allowed, link the signature to [{identity["family"]["ar"]}]({destination(identity, key)}).
  No canonical platform URL is confirmed yet; this is a verified temporary destination.
- Text-only hosts: use the lines above as plain text. Never claim to change the host's colours or UI.

When another Rafiq capability does the work, use that capability's header instead:

{headers}

## New conversation

When this skill is loaded in a new conversation, the first substantive reply starts with the header
for the language the user writes in, then one short welcome line with the promise, then the first
useful question or the answer. Example (wording may vary, no figures):

> {header(identity, key, "ar")}
> أهلاً بيك في {product["display_ar"]} — {identity["promise"]["ar"]}

## Announce a capability only when it is really used

{announcements}

## Response contract for substantial answers

{contract}

## Rules

{rules}

## Attribution

Keep "{identity["attribution"]["text"]}" linking to {identity["attribution"]["url"]} on every website,
dashboard, portal or report. Creator: {identity["attribution"]["creator"]}.
"""


def py_data(identity: dict) -> str:
    data = {
        "version": identity["identity_version"],
        "family": identity["family"],
        "promise": identity["promise"],
        "default_product": identity["default_product"],
        "headers": {k: {"ar": header(identity, k, "ar"), "en": header(identity, k, "en")}
                    for k in identity["products"]},
        "signatures": {k: {"ar": signature(identity, k, "ar"), "en": signature(identity, k, "en")}
                       for k in identity["products"]},
        "platform_url": identity["platform_url"]["canonical"],
        "attribution": identity["attribution"],
    }
    body = pprint.pformat(data, indent=4, width=100, sort_dicts=False)
    return f'''"""{GENERATED_NOTE}

Do not edit by hand; change the canonical JSON and re-run the script.
"""

IDENTITY = {body}
'''


def site_ts(identity: dict) -> str:
    data = {
        "version": identity["identity_version"],
        "family": identity["family"],
        "promise": identity["promise"],
        "product": identity["products"]["finance"],
        "header": {"ar": header(identity, "finance", "ar"), "en": header(identity, "finance", "en")},
        "signature": {
            "ar": signature(identity, "finance", "ar"),
            "en": signature(identity, "finance", "en"),
        },
        "platformUrl": identity["platform_url"]["canonical"],
        "attribution": identity["attribution"],
        "palette": identity["palette"],
    }
    body = json.dumps(data, ensure_ascii=False, indent=2)
    return f"""// {GENERATED_NOTE}
// Do not edit by hand; change the canonical JSON and re-run the script.
export const RAFIQ_IDENTITY = {body} as const;
"""


def script_identity(identity: dict) -> str:
    data = {
        "_generated": GENERATED_NOTE,
        "version": identity["identity_version"],
        "promise": identity["promise"],
        "headers": {k: {"ar": header(identity, k, "ar"), "en": header(identity, k, "en")}
                    for k, p in identity["products"].items() if not p.get("internal")},
        "signatures": {k: {"ar": signature(identity, k, "ar"), "en": signature(identity, k, "en")}
                       for k, p in identity["products"].items() if not p.get("internal")},
        "destination": destination(identity, "feedback-intelligence"),
        "attribution": identity["attribution"],
    }
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def targets(identity: dict) -> dict[Path, str]:
    out = {SKILLS_DIR / s / "references" / "identity-kit.md": skill_reference(identity, s)
           for s in identity["skills"]}
    out[PY_DATA] = py_data(identity)
    for path in SCRIPT_IDENTITY:
        out[path] = script_identity(identity)
    out[SITE_TS] = site_ts(identity)
    return out


def unlinked_skills(identity: dict) -> list[str]:
    """Skills whose SKILL.md does not point at the generated kit and the canonical JSON."""
    missing = []
    for skill_id in identity["skills"]:
        text = (SKILLS_DIR / skill_id / "SKILL.md").read_text(encoding="utf-8")
        if SKILL_LINK not in text or CANONICAL_REL not in text:
            missing.append(skill_id)
    return missing


def unregistered_skills(identity: dict) -> list[str]:
    """Skill folders present on disk but missing from the canonical registry."""
    on_disk = {p.parent.name for p in SKILLS_DIR.glob("*/SKILL.md")}
    return sorted(on_disk - set(identity["skills"]))


def main(argv: list[str]) -> int:
    identity = load()
    problems = []
    for path, content in targets(identity).items():
        if "--check" in argv:
            if not path.exists() or path.read_text(encoding="utf-8") != content:
                problems.append(f"stale or missing: {path.relative_to(ROOT)}")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
    problems += [f"SKILL.md does not link the identity kit: {s}" for s in unlinked_skills(identity)]
    problems += [f"skill not in {CANONICAL_REL} 'skills': {s}" for s in unregistered_skills(identity)]
    if problems:
        print("Rafiq identity check failed (run scripts/build_rafiq_identity.py and link each skill):")
        for problem in problems:
            print(f"  {problem}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
