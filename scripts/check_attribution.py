"""Check that CFI attribution files and visible footer text are present.

Plain, readable checks only. No encoded or hidden rules.
Exit code 0 = all checks pass. Exit code 1 = at least one check failed.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FOOTER_TEXT = "Powered by Coffee Feedback Intelligence"

# (file, required substring, reason)
REQUIRED = [
    ("LICENSE", "docs/CREATOR.md must not be removed", "license clause 3 present"),
    ("LICENSE", '"Powered by Coffee Feedback', "license clause 2 present"),
    ("LICENSE", "NOTICE", "license names NOTICE for forks"),
    ("NOTICE", "Talal Ibrahim", "NOTICE credits the creator"),
    ("NOTICE", "docs/CREATOR.md", "NOTICE points to creator page"),
    ("docs/CREATOR.md", "https://www.linkedin.com/in/talal-eljazwy", "creator LinkedIn link"),
    ("docs/CREATOR.md", "https://www.instagram.com/talal_elgzwy", "creator Instagram link"),
    ("docs/BRANDING.md", FOOTER_TEXT, "branding states footer text"),
    ("docs/CONTACT.md", "https://www.linkedin.com/in/talal-eljazwy", "contact LinkedIn link"),
    ("docs/CONTACT.md", "https://www.instagram.com/talal_elgzwy", "contact Instagram link"),
    ("START_HERE.md", "docs/CONTACT.md", "owner onboarding links contact"),
    ("START_HERE.md", "docs/CREATOR.md", "owner onboarding links creator"),
    ("apps/customer-portal/src/Portal.tsx", FOOTER_TEXT, "customer portal footer"),
    ("apps/dashboard/src/App.tsx", "Powered by Coffee Feedback Intelligence", "dashboard footer key"),
    ("apps/dashboard/src/i18n.ts", "مدعوم من Coffee Feedback Intelligence", "Arabic dashboard footer"),
]


def main() -> int:
    failures: list[str] = []
    for rel, needle, reason in REQUIRED:
        path = ROOT / rel
        if not path.is_file():
            failures.append(f"missing file: {rel} ({reason})")
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        if needle not in text:
            failures.append(f"{rel}: missing '{needle}' ({reason})")

    if failures:
        print("Attribution check FAILED:")
        for line in failures:
            print(f"  - {line}")
        return 1
    print(f"Attribution check passed: {len(REQUIRED)} checks.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
