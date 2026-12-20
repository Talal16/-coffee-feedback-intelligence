"""Initialize the private, synthetic pilot before authenticated rate limiting starts."""

from cfi.core.config import get_settings
from cfi.db.session import SessionLocal
from cfi.services.collection import ensure_tenant


def main():
    entries = get_settings().cfi_tenant_api_keys.split(",")
    if len(entries) != 1 or not entries[0].startswith("pilot=") or len(entries[0]) < 38:
        raise SystemExit("Private staging requires one pilot credential")
    with SessionLocal.begin() as db:
        ensure_tenant(db, "pilot")


if __name__ == "__main__":
    main()
