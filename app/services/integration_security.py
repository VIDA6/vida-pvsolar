"""HMAC verification for external integration webhooks."""
from __future__ import annotations

import hashlib
import hmac
import time


class WebhookSecurityError(ValueError):
    """Raised when an integration webhook fails authentication or replay checks."""


def sign_payload(secret: str, timestamp: str, body: bytes) -> str:
    message = timestamp.encode("utf-8") + b"." + body
    return hmac.new(
        secret.encode("utf-8"), message, hashlib.sha256
    ).hexdigest()


def verify_hmac(
    *,
    secret: str,
    timestamp: str | None,
    signature: str | None,
    body: bytes,
    max_skew_seconds: int,
    now_epoch: int | None = None,
) -> None:
    if not secret:
        raise RuntimeError("WEBHOOK_SECRET_NOT_CONFIGURED")
    if not timestamp or not signature:
        raise WebhookSecurityError("WEBHOOK_SIGNATURE_REQUIRED")
    try:
        timestamp_int = int(timestamp)
    except ValueError:
        raise WebhookSecurityError("WEBHOOK_TIMESTAMP_INVALID") from None
    now = int(time.time()) if now_epoch is None else int(now_epoch)
    if abs(now - timestamp_int) > max_skew_seconds:
        raise WebhookSecurityError("WEBHOOK_TIMESTAMP_STALE")
    provided = signature.removeprefix("sha256=").strip().lower()
    if len(provided) != 64:
        raise WebhookSecurityError("WEBHOOK_SIGNATURE_INVALID")
    expected = sign_payload(secret, timestamp, body)
    if not hmac.compare_digest(provided, expected):
        raise WebhookSecurityError("WEBHOOK_SIGNATURE_INVALID")
