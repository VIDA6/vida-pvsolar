"""Real signed HTTP webhook boundary tests, no signature-verifier mocks.

The endpoint deliberately returns 503 after valid verification until official
event reconciliation is implemented. A 503 is NOT a payment acknowledgement.
"""
from __future__ import annotations

import base64
import json
from datetime import datetime, timezone

from fastapi.testclient import TestClient
from standardwebhooks.webhooks import Webhook

from app.main import app

SECRET = "whsec_" + base64.b64encode(b"vida-http-webhook-test-secret-32!").decode("ascii")
PATH = "/v1/billing/whop/webhook"


def _signed_request():
    body = json.dumps(
        {"type": "membership.went_valid", "data": {"id": "mem_http_test"}},
        separators=(",", ":"),
    ).encode("utf-8")
    timestamp = datetime.now(timezone.utc)
    message_id = "msg_vida_http_crypto_001"
    signature = Webhook(SECRET).sign(message_id, timestamp, body.decode("utf-8"))
    headers = {
        "webhook-id": message_id,
        "webhook-timestamp": str(int(timestamp.timestamp())),
        "webhook-signature": signature,
        "content-type": "application/json",
    }
    return body, headers


def test_valid_cryptographic_signature_reaches_unimplemented_reconciliation(monkeypatch):
    monkeypatch.setenv("VIDA_WHOP_WEBHOOK_SECRET", SECRET)
    body, headers = _signed_request()
    # No context manager: the singleton MCP lifespan must not be started repeatedly.
    response = TestClient(app).post(PATH, content=body, headers=headers)
    assert response.status_code == 503
    assert response.json()["detail"] == "Whop event reconciliation is not yet enabled"


def test_tampered_http_body_rejected_before_reconciliation(monkeypatch):
    monkeypatch.setenv("VIDA_WHOP_WEBHOOK_SECRET", SECRET)
    body, headers = _signed_request()
    modified = body.replace(b"mem_http_test", b"mem_http_tast")
    assert modified != body
    response = TestClient(app).post(PATH, content=modified, headers=headers)
    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid Whop webhook"


def test_http_wrong_secret_rejected(monkeypatch):
    monkeypatch.setenv("VIDA_WHOP_WEBHOOK_SECRET", "whsec_" + base64.b64encode(b"entirely-different-http-test-key").decode("ascii"))
    body, headers = _signed_request()
    response = TestClient(app).post(PATH, content=body, headers=headers)
    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid Whop webhook"


def test_http_missing_signature_rejected(monkeypatch):
    monkeypatch.setenv("VIDA_WHOP_WEBHOOK_SECRET", SECRET)
    body, headers = _signed_request()
    del headers["webhook-signature"]
    response = TestClient(app).post(PATH, content=body, headers=headers)
    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid Whop webhook"
