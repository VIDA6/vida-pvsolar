"""HTTP boundary regression tests; avoid rerunning singleton MCP lifespan."""
from unittest.mock import patch
from fastapi.testclient import TestClient
from app.main import app


def test_whop_missing_secret_is_unavailable(monkeypatch):
    monkeypatch.delenv("VIDA_WHOP_WEBHOOK_SECRET", raising=False)
    client = TestClient(app)
    response = client.post("/v1/billing/whop/webhook", content=b'{"type":"membership.went_valid"}')
    assert response.status_code == 503


def test_whop_unsigned_payload_rejected(monkeypatch):
    monkeypatch.setenv("VIDA_WHOP_WEBHOOK_SECRET", "whsec_fake")
    client = TestClient(app)
    response = client.post("/v1/billing/whop/webhook", content=b'{"type":"membership.went_valid"}')
    assert response.status_code == 400


def test_verified_but_unmapped_event_cannot_grant_access(monkeypatch):
    monkeypatch.setenv("VIDA_WHOP_WEBHOOK_SECRET", "whsec_fake")
    with patch("app.services.whop_webhook_verify.verify_whop_webhook",
               return_value={"type":"membership.went_valid","data":{"id":"mem_test"}}):
        client = TestClient(app)
        response = client.post("/v1/billing/whop/webhook", content=b'{"type":"membership.went_valid"}')
    assert response.status_code == 503
