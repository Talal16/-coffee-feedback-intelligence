"""E2E helper: create an admin identity and a live Google-sign-in session for the E2E tenant.

Prints JSON {"cookie": ..., "csrf": ...}. Used only by apps/dashboard/e2e. Not for production:
it writes directly to the database the E2E API is using, with a throwaway secret from run_e2e.py.
"""
import json
import sys
from uuid import uuid4

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from cfi.db.models import GoogleIdentity
from cfi.db.session import engine
from cfi.services import google_auth
from cfi.services.collection import ensure_tenant

TENANT = "e2e"


def main() -> int:
    # Optional args: email (default e2e-staff@example.com) and role (default admin).
    email = sys.argv[1] if len(sys.argv) > 1 else "e2e-staff@example.com"
    role = sys.argv[2] if len(sys.argv) > 2 else "admin"
    db = sessionmaker(bind=engine)()
    try:
        ensure_tenant(db, TENANT)
        identity = db.query(GoogleIdentity).filter_by(tenant_id=TENANT, email=email).one_or_none()
        if identity is None:
            # Parallel E2E specs seed the same identity; a losing insert reads the winner's row.
            try:
                with db.begin_nested():
                    identity = GoogleIdentity(
                        id=str(uuid4()), tenant_id=TENANT, email=email, role=role, created_by="e2e-seed",
                    )
                    db.add(identity)
                    db.flush()
            except IntegrityError:
                identity = db.query(GoogleIdentity).filter_by(tenant_id=TENANT, email=email).one()
        token, csrf, _ = google_auth.create_session(db, identity)
        db.commit()
        print(json.dumps({"cookie": token, "csrf": csrf}))
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
