"""Encrypted-at-rest storage for OAuth connector tokens (Fernet, AES-128-CBC + HMAC-SHA256).

The key comes from CFI_CONNECTOR_ENCRYPTION_KEY (a Fernet key, urlsafe base64, 32 bytes).
Tokens are never logged or returned by the API; this module only encrypts and decrypts.
"""
import json

from cryptography.fernet import Fernet, InvalidToken

from cfi.core.config import get_settings


class ConnectorKeyError(RuntimeError):
    pass


def _fernet() -> Fernet:
    key = get_settings().cfi_connector_encryption_key
    if not key:
        raise ConnectorKeyError("CFI_CONNECTOR_ENCRYPTION_KEY is required to store connector tokens")
    try:
        return Fernet(key.encode("ascii"))
    except (ValueError, TypeError) as exc:
        raise ConnectorKeyError("CFI_CONNECTOR_ENCRYPTION_KEY is not a valid Fernet key") from exc


def encrypt_tokens(tokens: dict) -> str:
    return _fernet().encrypt(json.dumps(tokens, sort_keys=True).encode("utf-8")).decode("ascii")


def decrypt_tokens(ciphertext: str) -> dict:
    try:
        return json.loads(_fernet().decrypt(ciphertext.encode("ascii")).decode("utf-8"))
    except InvalidToken as exc:
        raise ConnectorKeyError("Connector tokens could not be decrypted with the current key") from exc
