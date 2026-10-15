"""Verified Whop webhook boundary. Never process unverified request data."""
from __future__ import annotations
import json
from standardwebhooks.webhooks import Webhook

class WhopWebhookRejected(ValueError):
    pass

def verify_whop_webhook(raw_body: bytes, headers: dict[str, str], secret: str) -> dict:
    if not secret or not raw_body or len(raw_body) > 1024 * 1024:
        raise WhopWebhookRejected("INVALID_WEBHOOK_INPUT")
    try:
        event = Webhook(secret).verify(raw_body, dict(headers), json_parse=True)
    except Exception as exc:
        raise WhopWebhookRejected("INVALID_WEBHOOK_SIGNATURE") from exc
    if not isinstance(event, dict) or not isinstance(event.get("type"), str):
        raise WhopWebhookRejected("INVALID_WEBHOOK_EVENT")
    return event
