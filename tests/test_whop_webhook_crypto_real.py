"""Real HMAC signature tests against standardwebhooks, without mocks.

Uses the same signing/verifying library as the Whop boundary. No real Whop
secret, live payments or network requests are involved.
"""
from __future__ import annotations

import base64
import json
from datetime import datetime, timezone

import pytest
from standardwebhooks.webhooks import Webhook

from app.services.whop_webhook_verify import WhopWebhookRejected, verify_whop_webhook


SECRET = "whsec_" + base64.b64encode(b"vida-local-test-secret-32-bytes!!").decode("ascii")


def _signed(body: bytes, *, message_id: str = "msg_vida_crypto_001"):
    webhook = Webhook(SECRET)
    timestamp = datetime.now(timezone.utc)
    signature = webhook.sign(message_id, timestamp, body.decode('utf-8'))
    return {
        "webhook-id": message_id,
        "webhook-timestamp": str(int(timestamp.timestamp())),
        "webhook-signature": signature,
    }


def _payload():
    return json.dumps(
        {"type": "membership.went_valid", "data": {"id": "mem_test", "plan_id": "plan_test"}},
        separators=(",", ":"),
    ).encode("utf-8")


def test_genuine_hmac_signature_accepted():
    body = _payload()
    assert verify_whop_webhook(body, _signed(body), SECRET)["type"] == "membership.went_valid"


def test_single_byte_tampering_rejected():
    body = _payload()
    headers = _signed(body)
    tampered = body.replace(b"mem_test", b"mem_tast")
    assert tampered != body
    with pytest.raises(WhopWebhookRejected):
        verify_whop_webhook(tampered, headers, SECRET)


def test_different_signing_secret_rejected():
    body = _payload()
    with pytest.raises(WhopWebhookRejected):
        verify_whop_webhook(body, _signed(body), "whsec_" + base64.b64encode(b"another-32-byte-secret-for-tests").decode())


def test_changed_message_id_rejected():
    body = _payload()
    headers = _signed(body)
    headers["webhook-id"] = "msg_modified"
    with pytest.raises(WhopWebhookRejected):
        verify_whop_webhook(body, headers, SECRET)


def test_changed_timestamp_rejected():
    body = _payload()
    headers = _signed(body)
    headers["webhook-timestamp"] = str(int(headers["webhook-timestamp"]) + 1)
    with pytest.raises(WhopWebhookRejected):
        verify_whop_webhook(body, headers, SECRET)


def test_missing_signature_rejected():
    body = _payload()
    headers = _signed(body)
    del headers["webhook-signature"]
    with pytest.raises(WhopWebhookRejected):
        verify_whop_webhook(body, headers, SECRET)
