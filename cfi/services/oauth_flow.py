"""Provider-neutral OAuth 2.0 authorization-code flow with PKCE and tenant-bound state.

This module builds authorization URLs and validates callback state. It never sees the
owner's password: the owner signs in on the provider's own page. Token storage is not
implemented here; see docs/integrations/OAUTH_CONNECTORS.md for the open decision.
"""
import base64
import hashlib
import hmac
import json
import secrets
import time
from dataclasses import dataclass, field
from urllib.parse import urlencode

STATE_TTL_SECONDS = 600
MAX_SCOPE_COUNT = 20


@dataclass(frozen=True)
class ProviderConfig:
    name: str
    authorize_url: str
    client_id: str
    redirect_uri: str
    scopes: tuple[str, ...] = field(default_factory=tuple)
    extra_params: tuple[tuple[str, str], ...] = field(default_factory=tuple)

    def __post_init__(self):
        if not self.authorize_url.startswith("https://"):
            raise ValueError("Provider authorize URL must use HTTPS")
        if not self.redirect_uri.startswith("https://"):
            raise ValueError("Redirect URI must use HTTPS")
        if not self.scopes or len(self.scopes) > MAX_SCOPE_COUNT:
            raise ValueError("Scopes must be explicit and bounded")
        if any(not scope or " " in scope for scope in self.scopes):
            raise ValueError("Each scope must be a single non-empty token")


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def new_pkce_pair() -> tuple[str, str]:
    verifier = _b64(secrets.token_bytes(32))
    challenge = _b64(hashlib.sha256(verifier.encode("ascii")).digest())
    return verifier, challenge


def sign_state(secret: str, payload: dict) -> str:
    body = _b64(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode())
    signature = _b64(hmac.new(secret.encode(), body.encode(), hashlib.sha256).digest())
    return f"{body}.{signature}"


def verify_state(secret: str, state: str, tenant_id: str, provider: str, now: float | None = None) -> dict:
    try:
        body, signature = state.split(".", 1)
    except ValueError as exc:
        raise ValueError("Invalid OAuth state") from exc
    expected = _b64(hmac.new(secret.encode(), body.encode(), hashlib.sha256).digest())
    if not hmac.compare_digest(expected, signature):
        raise ValueError("Invalid OAuth state")
    padded = body + "=" * (-len(body) % 4)
    payload = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")))
    current = time.time() if now is None else now
    if payload.get("tenant_id") != tenant_id or payload.get("provider") != provider:
        raise ValueError("OAuth state does not belong to this tenant or provider")
    if current - payload.get("issued_at", 0) > STATE_TTL_SECONDS:
        raise ValueError("OAuth state has expired")
    return payload


def peek_state_tenant(state: str) -> str:
    """Read the tenant id from state WITHOUT verifying it. Use only to pick the tenant to verify
    against with verify_state, which still checks the signature, provider and expiry."""
    try:
        body = state.split(".", 1)[0]
        padded = body + "=" * (-len(body) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")))
        tenant_id = payload["tenant_id"]
    except (ValueError, KeyError, TypeError) as exc:
        raise ValueError("Invalid OAuth state") from exc
    if not isinstance(tenant_id, str) or not tenant_id:
        raise ValueError("Invalid OAuth state")
    return tenant_id


def build_authorization(config: ProviderConfig, tenant_id: str, state_secret: str,
                        now: float | None = None, nonce: str | None = None) -> tuple[str, str]:
    """Return (authorization_url, pkce_verifier). Store the verifier server-side only.

    Pass ``nonce`` to bind the state to a server-side transaction that checks it on callback."""
    verifier, challenge = new_pkce_pair()
    nonce = nonce or secrets.token_urlsafe(16)
    state = sign_state(state_secret, {
        "tenant_id": tenant_id,
        "provider": config.name,
        "nonce": nonce,
        "issued_at": int(time.time() if now is None else now),
    })
    params = {
        "response_type": "code",
        "client_id": config.client_id,
        "redirect_uri": config.redirect_uri,
        "scope": " ".join(config.scopes),
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    for key, value in config.extra_params:
        if key not in params:  # documented extras may never override the security parameters
            params[key] = value
    query = urlencode(params)
    return f"{config.authorize_url}?{query}", verifier
