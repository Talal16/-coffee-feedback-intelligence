"""WhatsApp Cloud API inbound message adapter.

Verifies Meta's X-Hub-Signature-256 header (HMAC-SHA256 of the raw body, keyed by the
app secret) and extracts text messages as feedback records. Phone numbers are not
stored: the sender is not kept as customer_ref. Only type "text" messages are read.
Status callbacks and other message types are ignored.
"""
import hashlib
import hmac
from datetime import datetime, timezone

MAX_BODY_BYTES = 1024 * 1024


def verify_signature(app_secret: str, raw_body: bytes, header_value: str | None) -> bool:
    if not app_secret or not header_value or not header_value.startswith("sha256="):
        return False
    if len(raw_body) > MAX_BODY_BYTES:
        return False
    expected = hmac.new(app_secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header_value.removeprefix("sha256="))


def extract_text_messages(payload: dict) -> list[dict]:
    records = []
    for entry in payload.get("entry", []) or []:
        for change in entry.get("changes", []) or []:
            value = change.get("value", {}) or {}
            for message in value.get("messages", []) or []:
                if message.get("type") != "text":
                    continue
                message_id = message.get("id")
                body = (message.get("text") or {}).get("body")
                if not isinstance(message_id, str) or not isinstance(body, str):
                    continue
                record = {"external_id": message_id, "text": body}
                stamp = message.get("timestamp")
                if isinstance(stamp, str) and stamp.isdigit():
                    record["occurred_at"] = datetime.fromtimestamp(
                        int(stamp), tz=timezone.utc
                    ).isoformat()
                records.append(record)
    return records
