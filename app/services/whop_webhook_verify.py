"""Verified Whop webhook boundary. Never process unverified request data."""
from __future__ import annotations

import base64
from standardwebhooks.webhooks import Webhook


class WhopWebhookRejected(ValueError):
    pass


def verify_whop_webhook(raw_body: bytes, headers: dict[str, str], secret: str) -> dict:
    if not secret or not raw_body or len(raw_body) > 1024 * 1024:
        raise WhopWebhookRejected("INVALID_WEBHOOK_INPUT")
    try:
        # Whop provides a plain-text signing secret. Standard Webhooks expects
        # its secret argument to be base64-encoded key material.
        signing_key = (secret if secret.startswith("whsec_") else
                       base64.b64encode(secret.encode("utf-8")).decode("ascii"))
        event = Webhook(signing_key).verify(raw_body, dict(headers), json_parse=True)
    except Exception as exc:
        raise WhopWebhookRejected("INVALID_WEBHOOK_SIGNATURE") from exc
    if not isinstance(event, dict) or not isinstance(event.get("type"), str):
        raise WhopWebhookRejected("INVALID_WEBHOOK_EVENT")
    return event

