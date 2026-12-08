"""Google OpenID Connect sign-in for dashboard users.

Security notes (see the PR description for the full threat model):
- The id_token signature is verified against Google's published JWKS (RS256 only).
  Audience must equal our client ID, issuer must be a Google issuer, and exp/iat/sub
  are required. The nonce must match the one we sent, and email_verified must be true.
- The authorization request uses PKCE (S256) and a random state checked against a
  short-lived, httpOnly transaction cookie (login CSRF).
- Only emails pre-approved by an admin (google_identities, not revoked) can sign in.
  Authorization comes from that row, never from token claims beyond the verified email.
- Browser sessions are random 256-bit tokens. Only their SHA-256 hashes are stored.
  Sessions expire (cfi_session_ttl_hours) and can be revoked individually, or all at
  once when the identity is revoked.
"""
import base64
import hashlib
import hmac
import secrets
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode
from uuid import uuid4

import httpx
import jwt
from sqlalchemy.orm import Session

from cfi.core.config import get_settings
from cfi.db.models import AuthSession, GoogleIdentity

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
JWKS_URL = "https://www.googleapis.com/oauth2/v3/certs"
ISSUERS = frozenset({"https://accounts.google.com", "accounts.google.com"})
JWKS_TTL_SECONDS = 3600
ALLOWED_ALGORITHMS = ["RS256"]
ROLES = ("viewer", "analyst", "admin")
TX_COOKIE = "cfi_oidc_tx"
SESSION_COOKIE = "cfi_session"

_jwks_cache: dict = {"fetched_at": 0.0, "keys": None}


class GoogleAuthError(Exception):
    """Raised for any failed sign-in step. The message is safe to log, never shown raw to users."""


def is_configured() -> bool:
    s = get_settings()
    return bool(
        s.cfi_google_oidc_client_id and s.cfi_google_oidc_client_secret
        and s.cfi_google_oidc_redirect_uri and s.cfi_session_secret
    )


def _b64url_sha256(value: str) -> str:
    return base64.urlsafe_b64encode(hashlib.sha256(value.encode()).digest()).decode().rstrip("=")


def new_transaction() -> dict:
    """Fresh state, nonce and PKCE verifier for one sign-in attempt."""
    verifier = secrets.token_urlsafe(48)
    return {
        "state": secrets.token_urlsafe(32),
        "nonce": secrets.token_urlsafe(32),
        "verifier": verifier,
    }


def authorization_url(tx: dict) -> str:
    s = get_settings()
    params = {
        "client_id": s.cfi_google_oidc_client_id,
        "redirect_uri": s.cfi_google_oidc_redirect_uri,
        "response_type": "code",
        "scope": "openid email",
        "state": tx["state"],
        "nonce": tx["nonce"],
        "code_challenge": _b64url_sha256(tx["verifier"]),
        "code_challenge_method": "S256",
        "prompt": "select_account",
    }
    return f"{AUTH_URL}?{urlencode(params)}"


def _fetch_jwks() -> dict:
    response = httpx.get(JWKS_URL, timeout=5.0)
    response.raise_for_status()
    return response.json()


def _signing_key(kid: str, force_refresh: bool = False):
    now = time.time()
    stale = now - _jwks_cache["fetched_at"] > JWKS_TTL_SECONDS
    if _jwks_cache["keys"] is None or stale or force_refresh:
        _jwks_cache["keys"] = jwt.PyJWKSet.from_dict(_fetch_jwks())
        _jwks_cache["fetched_at"] = now
    for key in _jwks_cache["keys"].keys:
        if key.key_id == kid:
            return key
    return None


def verify_id_token(id_token: str, nonce: str) -> dict:
    """Return verified claims or raise GoogleAuthError. Never trusts unverified claims."""
    client_id = get_settings().cfi_google_oidc_client_id
    try:
        header = jwt.get_unverified_header(id_token)
    except jwt.PyJWTError as exc:
        raise GoogleAuthError("malformed_token") from exc
    if header.get("alg") not in ALLOWED_ALGORITHMS:
        raise GoogleAuthError("unsupported_alg")
    kid = header.get("kid")
    if not kid:
        raise GoogleAuthError("missing_kid")

    key = _signing_key(kid)
    if key is None:
        key = _signing_key(kid, force_refresh=True)  # key rotation: refresh once
    if key is None:
        raise GoogleAuthError("unknown_kid")

    try:
        claims = jwt.decode(
            id_token,
            key.key,
            algorithms=ALLOWED_ALGORITHMS,
            audience=client_id,
            options={"require": ["exp", "iat", "aud", "iss", "sub"], "verify_iss": False},
        )
    except jwt.PyJWTError as exc:
        raise GoogleAuthError("invalid_token") from exc

    if claims.get("iss") not in ISSUERS:
        raise GoogleAuthError("bad_issuer")
    if not secrets.compare_digest(str(claims.get("nonce", "")), nonce):
        raise GoogleAuthError("bad_nonce")
    if claims.get("email_verified") is not True:
        raise GoogleAuthError("email_not_verified")
    if not claims.get("email"):
        raise GoogleAuthError("missing_email")
    return claims


def exchange_code(code: str, verifier: str) -> str:
    s = get_settings()
    response = httpx.post(
        TOKEN_URL,
        data={
            "code": code,
            "client_id": s.cfi_google_oidc_client_id,
            "client_secret": s.cfi_google_oidc_client_secret,
            "redirect_uri": s.cfi_google_oidc_redirect_uri,
            "grant_type": "authorization_code",
            "code_verifier": verifier,
        },
        timeout=10.0,
    )
    if response.status_code != 200:
        raise GoogleAuthError("token_exchange_failed")
    id_token = response.json().get("id_token")
    if not id_token:
        raise GoogleAuthError("no_id_token")
    return id_token


def find_active_identities(db: Session, email: str) -> list[GoogleIdentity]:
    """All live allow-list rows for this email, across tenants. Sign-in requires exactly one."""
    return (
        db.query(GoogleIdentity)
        .filter_by(email=email.strip().lower(), revoked_at=None)
        .all()
    )


def find_active_identity_in_tenant(db: Session, tenant_id: str, email: str) -> GoogleIdentity | None:
    return (
        db.query(GoogleIdentity)
        .filter_by(tenant_id=tenant_id, email=email.strip().lower(), revoked_at=None)
        .one_or_none()
    )


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def csrf_for(token: str) -> str:
    """CSRF token bound to one session: HMAC of the session token under the server secret.

    Nothing extra is stored and the value is returned in the /auth/session JSON body, so the
    dashboard never needs to read a cookie. Cross-site pages cannot read the JSON (CORS) and
    cannot set custom headers without a preflight that only the configured origin passes.
    """
    key = get_settings().cfi_session_secret.encode()
    return hmac.new(key, token.encode(), hashlib.sha256).hexdigest()


def create_session(db: Session, identity: GoogleIdentity) -> tuple[str, str, datetime]:
    """Return (cookie_token, csrf_token, expires_at). Raw tokens leave the server only here."""
    ttl = get_settings().cfi_session_ttl_hours
    token = secrets.token_urlsafe(32)
    csrf = csrf_for(token)
    expires_at = datetime.now(timezone.utc) + timedelta(hours=ttl)
    db.add(AuthSession(
        id=str(uuid4()),
        token_hash=_hash(token),
        csrf_hash=_hash(csrf),
        identity_id=identity.id,
        tenant_id=identity.tenant_id,
        role=identity.role,
        email=identity.email,
        expires_at=expires_at,
    ))
    return token, csrf, expires_at


def load_session(db: Session, token: str) -> AuthSession | None:
    if not token:
        return None
    row = db.query(AuthSession).filter_by(token_hash=_hash(token)).one_or_none()
    if row is None or row.revoked_at is not None:
        return None
    expires_at = row.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= datetime.now(timezone.utc):
        return None
    # Revocation of the identity also ends its sessions, even if the session row is live.
    identity = db.get(GoogleIdentity, row.identity_id)
    if identity is None or identity.revoked_at is not None:
        return None
    return row


def csrf_matches(session_token: str, csrf_header: str | None) -> bool:
    return bool(csrf_header) and secrets.compare_digest(csrf_for(session_token), csrf_header)


def revoke_session(db: Session, row: AuthSession) -> None:
    row.revoked_at = datetime.now(timezone.utc)


def revoke_identity(db: Session, identity: GoogleIdentity) -> int:
    """Revoke the identity and every live session it opened. Returns sessions revoked."""
    now = datetime.now(timezone.utc)
    identity.revoked_at = now
    rows = db.query(AuthSession).filter_by(identity_id=identity.id, revoked_at=None).all()
    for row in rows:
        row.revoked_at = now
    return len(rows)
