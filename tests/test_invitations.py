# ruff: noqa: F811  (pytest fixtures are imported from test_google_oidc and reused by name)
"""Invitations: create (owner/admin rules), accept via verified Google email, single use, expiry,
revocation, identical failure responses, tenant scope, token storage and audit."""
import hashlib
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

from test_google_oidc import (  # reuse the OIDC fixtures and helpers
    _callback,  # noqa: F401
    _signed_in_client,
    _sign_in,
    _token,
    client,  # noqa: F401  (pytest fixture)
    env,  # noqa: F401  (pytest fixture)
    signing,  # noqa: F401  (pytest fixture)
)

from cfi.db.models import AuditEvent, GoogleIdentity, Invitation
from cfi.services import google_auth

FAILED = "/?auth=failed"


def _create(client, email="new@example.com", role="analyst", headers=None):
    body = {"email": email, "role": role}
    if headers is None:
        headers = {"X-CSRF-Token": client.csrf}
    return client.post("/api/v1/auth/invitations", json=body, headers=headers)


def _token_from(response):
    return response.json()["invite_url"].split("?invite=", 1)[1]


def _accept(client, signing, token, email):
    """Run /google/start with the invite, then the callback with a verified claim for `email`."""
    private, kid = signing
    start = client.get(f"/api/v1/auth/google/start?invite={token}", follow_redirects=False)
    tx = start.cookies.get("cfi_oidc_tx")
    state, nonce, verifier = tx.split(".")[:3]
    claims_token = _token(private, kid, nonce, email=email)
    original = google_auth.exchange_code
    google_auth.exchange_code = lambda code, v: claims_token
    client.cookies.clear()
    client.cookies.set("cfi_oidc_tx", tx)
    try:
        return client.get(f"/api/v1/auth/google/callback?code=c&state={state}", follow_redirects=False)
    finally:
        google_auth.exchange_code = original


def _location(response):
    parsed = urlparse(response.headers["location"])
    return parsed.path + ("?" + parsed.query if parsed.query else "")


# --- creation, storage, listing ------------------------------------------------------

def test_admin_creates_invite_with_link_and_only_a_hash_is_stored(client, signing):
    _signed_in_client(client, signing)
    response = _create(client, role="analyst")
    assert response.status_code == 201
    token = _token_from(response)
    row = client.db.query(Invitation).one()
    assert row.token_hash == hashlib.sha256(token.encode()).hexdigest()
    assert token not in str(vars(row))
    assert row.email == "new@example.com" and row.role == "analyst" and row.tenant_id == "acme"


def test_admin_cannot_invite_admin_but_owner_can(client, signing):
    _signed_in_client(client, signing)  # admin session
    assert _create(client, email="a@example.com", role="admin").status_code == 403
    owner = client
    owner.cookies.clear()
    ok = _create(owner, email="b@example.com", role="admin", headers={"Authorization": "Bearer static-api-key"})
    assert ok.status_code == 201


def test_list_shows_status_and_never_the_token(client, signing):
    _signed_in_client(client, signing)
    token = _token_from(_create(client))
    body = client.get("/api/v1/auth/invitations").json()
    assert body["items"][0]["status"] == "pending"
    assert token not in str(body)


def test_invite_for_existing_member_is_refused(client, signing):
    _signed_in_client(client, signing)
    response = _create(client, email="viewer@example.com", role="analyst")
    assert response.status_code == 409


def test_cross_site_invite_create_without_csrf_is_refused(client, signing):
    _signed_in_client(client, signing)
    assert _create(client, headers={}).status_code == 403


def test_invite_ttl_is_capped(client, signing):
    _signed_in_client(client, signing)
    response = client.post("/api/v1/auth/invitations", json={"email": "x@example.com", "role": "viewer", "expires_in_hours": 999},
                           headers={"X-CSRF-Token": client.csrf})
    assert response.status_code == 422


# --- acceptance -----------------------------------------------------------------------

def test_accepting_with_the_invited_verified_email_creates_identity_and_session(client, signing):
    _signed_in_client(client, signing)
    token = _token_from(_create(client, email="new@example.com", role="analyst"))
    client.cookies.clear()
    response = _accept(client, signing, token, "new@example.com")
    assert response.status_code == 302
    assert response.headers["location"] == "http://localhost:5173/"
    assert response.cookies.get("cfi_session")
    identity = client.db.query(GoogleIdentity).filter_by(email="new@example.com").one()
    assert identity.role == "analyst" and identity.tenant_id == "acme"
    row = client.db.query(Invitation).filter_by(email="new@example.com").one()
    assert row.used_at is not None and row.identity_id == identity.id


def test_invite_is_single_use(client, signing):
    _signed_in_client(client, signing)
    token = _token_from(_create(client, email="once@example.com"))
    client.cookies.clear()
    assert _accept(client, signing, token, "once@example.com").status_code == 302
    second = _accept(client, signing, token, "once@example.com")
    assert _location(second) == FAILED


def test_wrong_verified_email_fails_and_does_not_consume_the_invite(client, signing):
    _signed_in_client(client, signing)
    token = _token_from(_create(client, email="target@example.com"))
    client.cookies.clear()
    response = _accept(client, signing, token, "someone-else@example.com")
    assert _location(response) == FAILED and "cfi_session" not in response.cookies
    assert client.db.query(Invitation).one().used_at is None


def test_expired_revoked_and_invalid_tokens_all_get_the_same_response(client, signing):
    _signed_in_client(client, signing)
    expired_token = _token_from(_create(client, email="late@example.com"))
    row = client.db.query(Invitation).filter_by(email="late@example.com").one()
    row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    client.db.commit()

    revoked_token = _token_from(_create(client, email="gone@example.com"))
    revoked_row = client.db.query(Invitation).filter_by(email="gone@example.com").one()
    client.delete(f"/api/v1/auth/invitations/{revoked_row.id}", headers={"X-CSRF-Token": client.csrf})

    client.cookies.clear()
    responses = [
        _accept(client, signing, expired_token, "late@example.com"),
        _accept(client, signing, revoked_token, "gone@example.com"),
        _accept(client, signing, "x" * 30, "nobody@example.com"),
        _accept(client, signing, "not a token!", "nobody@example.com"),
    ]
    assert {_location(r) for r in responses} == {FAILED}
    assert all("cfi_session" not in r.cookies for r in responses)


def test_invite_email_must_match_even_when_the_google_account_is_otherwise_allowed(client, signing):
    _signed_in_client(client, signing)
    token = _token_from(_create(client, email="new2@example.com"))
    client.cookies.clear()
    # viewer@example.com is an existing allow-listed identity, but the invite is for new2@.
    assert _location(_accept(client, signing, token, "viewer@example.com")) == FAILED


def test_accepting_an_invite_for_someone_already_a_member_fails_without_changing_the_role(client, signing):
    _signed_in_client(client, signing)
    # The API refuses to invite an existing member, so the invite is created directly in the service.
    from cfi.services import invitations
    _row, raw = invitations.create_invitation(client.db, "acme", "viewer@example.com", "admin", 24, "test")
    client.db.commit()
    client.cookies.clear()
    assert _location(_accept(client, signing, raw, "viewer@example.com")) == FAILED
    assert client.db.query(GoogleIdentity).filter_by(email="viewer@example.com").one().role == "viewer"


# --- revocation, scope, audit ----------------------------------------------------------

def test_revoking_a_pending_invite_blocks_acceptance_and_is_listed(client, signing):
    _signed_in_client(client, signing)
    token = _token_from(_create(client, email="r@example.com"))
    row = client.db.query(Invitation).filter_by(email="r@example.com").one()
    assert client.delete(f"/api/v1/auth/invitations/{row.id}", headers={"X-CSRF-Token": client.csrf}).status_code == 200
    assert client.delete(f"/api/v1/auth/invitations/{row.id}", headers={"X-CSRF-Token": client.csrf}).status_code == 409
    statuses = {i["email"]: i["status"] for i in _list(client)}
    assert statuses["r@example.com"] == "revoked"
    client.cookies.clear()
    assert _location(_accept(client, signing, token, "r@example.com")) == FAILED


def _list(client):
    return client.get("/api/v1/auth/invitations").json()["items"]


def test_other_tenants_cannot_see_or_revoke_an_invite(client, signing):
    _signed_in_client(client, signing)  # acme admin
    _create(client, email="acme-only@example.com")
    row = client.db.query(Invitation).filter_by(email="acme-only@example.com").one()
    # A globex admin signs in and tries to revoke acme's invite.
    client.db.add(GoogleIdentity(id="id-globex-admin", tenant_id="globex", email="gadmin@example.com", role="admin", created_by="test"))
    client.db.commit()
    other = _sign_in(client, signing, email="gadmin@example.com")
    client.cookies.clear()
    client.cookies.set("cfi_session", other.cookies.get("cfi_session"))
    client.csrf = client.get("/api/v1/auth/session").json()["csrf_token"]
    assert client.delete(f"/api/v1/auth/invitations/{row.id}", headers={"X-CSRF-Token": client.csrf}).status_code == 404
    assert "acme-only@example.com" not in {i["email"] for i in _list(client)}


def test_invitation_events_are_audited_without_tokens(client, signing):
    _signed_in_client(client, signing)
    token = _token_from(_create(client, email="audit@example.com"))
    client.cookies.clear()
    _accept(client, signing, token, "audit@example.com")
    actions = {e.action for e in client.db.query(AuditEvent).all()}
    assert {"auth.invitation_created", "auth.invitation_accepted"} <= actions
    assert all(token not in str(e.event_metadata) for e in client.db.query(AuditEvent).all())
