from __future__ import annotations

import hashlib
import hmac
import json
import time
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app import billing_api, security
from app.main import app


TEST_SECRET = "whsec_test_vida_signature_secret"


@pytest.fixture
def client(monkeypatch):
    secured = replace(
        security.settings,
        auth_mode="development",
        api_token="billing-auth-token",
    )
    billing_settings = replace(
        billing_api.settings,
        stripe_webhook_secret=TEST_SECRET,
    )
    monkeypatch.setattr(security, "settings", secured)
    monkeypatch.setattr(billing_api, "settings", billing_settings)
    return TestClient(app)


def _stripe_signature(payload: bytes, secret: str, timestamp: int | None = None) -> str:
    ts = int(time.time()) if timestamp is None else timestamp
    signed_payload = f"{ts}.".encode("utf-8") + payload
    signature = hmac.new(
        secret.encode("utf-8"),
        signed_payload,
        hashlib.sha256,
    ).hexdigest()
    return f"t={ts},v1={signature}"


def test_webhook_without_vida_jwt_reaches_stripe_verification_with_raw_body(
    client,
    monkeypatch,
):
    raw = b'{ "id" : "evt_raw", "object":"event", "type":"customer.updated" }'
    captured = {}

    def fake_construct_event(payload, signature, secret):
        captured["payload"] = payload
        captured["signature"] = signature
        captured["secret"] = secret
        return {
            "id": "evt_raw",
            "object": "event",
            "type": "customer.updated",
        }

    monkeypatch.setattr(
        billing_api.stripe.Webhook,
        "construct_event",
        fake_construct_event,
    )

    response = client.post(
        "/v1/billing/webhook",
        content=raw,
        headers={
            "Content-Type": "application/json",
            "Stripe-Signature": "t=1,v1=test",
        },
    )

    assert response.status_code == 200
    assert captured["payload"] == raw
    assert captured["signature"] == "t=1,v1=test"
    assert captured["secret"] == TEST_SECRET
    assert response.json()["received"] is True
    assert response.json()["processed"] is True


def test_missing_stripe_signature_is_rejected_without_processing(client, monkeypatch):
    called = False

    def should_not_run(_event):
        nonlocal called
        called = True
        return {"processed": True}

    monkeypatch.setattr(billing_api.billing, "process_stripe_event", should_not_run)

    response = client.post(
        "/v1/billing/webhook",
        content=b'{"id":"evt_missing","object":"event"}',
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Missing Stripe-Signature header"
    assert called is False


def test_invalid_stripe_signature_is_rejected_without_processing(client, monkeypatch):
    called = False

    def should_not_run(_event):
        nonlocal called
        called = True
        return {"processed": True}

    monkeypatch.setattr(billing_api.billing, "process_stripe_event", should_not_run)
    payload = b'{"id":"evt_invalid","object":"event","type":"customer.updated"}'

    response = client.post(
        "/v1/billing/webhook",
        content=payload,
        headers={
            "Content-Type": "application/json",
            "Stripe-Signature": f"t={int(time.time())},v1=deadbeef",
        },
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid Stripe webhook signature"
    assert called is False


def test_valid_stripe_webhook_succeeds_with_official_sdk_verification(client):
    payload = json.dumps(
        {
            "id": "evt_valid",
            "object": "event",
            "type": "customer.subscription.updated",
            "data": {"object": {"id": "sub_test"}},
        },
        separators=(",", ":"),
    ).encode("utf-8")

    response = client.post(
        "/v1/billing/webhook",
        content=payload,
        headers={
            "Content-Type": "application/json",
            "Stripe-Signature": _stripe_signature(payload, TEST_SECRET),
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["received"] is True
    assert body["processed"] is True
    assert body["event_id"] == "evt_valid"
    assert body["event_type"] == "customer.subscription.updated"


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("POST", "/v1/billing/checkout-session"),
        ("POST", "/v1/billing/portal-session"),
        ("GET", "/v1/account/subscription"),
        ("GET", "/v1/account/entitlements"),
        ("GET", "/v1/account/usage"),
    ],
)
def test_billing_and_account_routes_still_require_vida_auth(client, method, path):
    response = client.request(method, path)
    assert response.status_code == 401
    assert response.json()["detail"] == "Authentication required"


def test_get_webhook_is_not_auth_exempt(client):
    response = client.get("/v1/billing/webhook")
    assert response.status_code == 401
    assert response.json()["detail"] == "Authentication required"


def test_no_other_v1_route_became_public(client):
    response = client.get("/v1/plugin/context")
    assert response.status_code == 401
    assert response.json()["detail"] == "Authentication required"
