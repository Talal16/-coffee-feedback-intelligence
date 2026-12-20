"""Generate Rafiq identity files from the single canonical definition.

Source of truth: docs/brand/rafiq-identity.json
Generated (do not edit by hand):
  - .agents/skills/financial-advisor/references/identity-kit.md
  - examples/rafiq-finance-journey/app/identity.ts

Usage:
  python scripts/build_rafiq_identity.py          # write the generated files
  python scripts/build_rafiq_identity.py --check  # exit 1 if any file is missing or stale
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CANONICAL = ROOT / "docs" / "brand" / "rafiq-identity.json"
SKILL_REF = ROOT / ".agents" / "skills" / "financial-advisor" / "references" / "identity-kit.md"
SITE_TS = ROOT / "examples" / "rafiq-finance-journey" / "app" / "identity.ts"

GENERATED_NOTE = "Generated from docs/brand/rafiq-identity.json by scripts/build_rafiq_identity.py."


def load() -> dict:
    return json.loads(CANONICAL.read_text(encoding="utf-8"))


def header(identity: dict, product_key: str, lang: str = "ar") -> str:
    product = identity["products"][product_key][lang]
    return identity["header_template"][lang].format(product=product)


def signature(identity: dict, product_key: str, lang: str = "ar") -> str:
    product = identity["products"][product_key][lang]
    return identity["signature_template"][lang].format(product=product)


def skill_reference(identity: dict) -> str:
    v = identity["identity_version"]
    contract = "\n".join(f"{i}. {item}" for i, item in enumerate(identity["response_contract"], 1))
    rules = "\n".join(f"- {rule}" for rule in identity["rules"])
    fallback = identity["platform_url"]["fallbacks"]["finance"]
    canonical = identity["platform_url"]["canonical"] or fallback
    return f"""<!-- {GENERATED_NOTE} -->
# Rafiq identity kit — Rafiq Finance (identity v{v})

This skill ({identity["products"]["finance"]["display_ar"]} | {identity["products"]["finance"]["display_en"]}) is part of the Rafiq family ({identity["family"]["ar"]} | {identity["family"]["en"]}).
Brand promise: **{identity["promise"]["ar"]}** — {identity["promise"]["en"]}

## Header and signature

- Arabic header: `{header(identity, "finance", "ar")}`
- English header: `{header(identity, "finance", "en")}`
- Arabic signature: `{signature(identity, "finance", "ar")}`
- English signature: `{signature(identity, "finance", "en")}`
- Link for the signature in hosts that allow links: [{identity["family"]["ar"]}]({canonical})
  (temporary verified destination until the founder confirms a canonical platform URL).

## New conversation

When Rafiq Finance is loaded in a new conversation, the first reply starts with the Arabic header
(or the English header if the user writes in English), then one short welcome line with the
promise, then the first onboarding question. Example (wording may vary, no figures):

> {header(identity, "finance", "ar")}
> أهلاً بيك في رفيق المال — {identity["promise"]["ar"]}
> تحب نبدأ بتخطيط شخصي ولا تمويل وتخطيط لشركة؟

## Response contract for substantial answers

{contract}

## Rules

{rules}
"""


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


def targets(identity: dict) -> dict[Path, str]:
    return {SKILL_REF: skill_reference(identity), SITE_TS: site_ts(identity)}


def main(argv: list[str]) -> int:
    identity = load()
    stale = []
    for path, content in targets(identity).items():
        if "--check" in argv:
            if not path.exists() or path.read_text(encoding="utf-8") != content:
                stale.append(path.relative_to(ROOT))
        else:
            path.write_text(content, encoding="utf-8")
    if stale:
        print("Stale Rafiq identity files (run scripts/build_rafiq_identity.py):")
        for path in stale:
            print(f"  {path}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
