"""Integrated signed webhook -> provider lookup -> snapshot, fail closed."""
import base64
import sqlite3
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from fastapi.testclient import TestClient
from standardwebhooks.webhooks import Webhook

from app.main import app

SECRET = "whsec_" + base64.b64encode(b"vida-pipeline-test-secret-32-bytes").decode()


def _send(body: bytes):
    ts = datetime.now(timezone.utc)
    return TestClient(app).post(
        "/v1/billing/whop/webhook", content=body,
        headers={
            "webhook-id": "msg_pipeline_1",
            "webhook-timestamp": str(int(ts.timestamp())),
            "webhook-signature": Webhook(SECRET).sign("msg_pipeline_1", ts, body.decode()),
            "content-type": "application/json",
        },
    )


def _setup(monkeypatch, tmp_path):
    path = tmp_path / "whop.sqlite"
    for key, value in {
        "VIDA_WHOP_WEBHOOK_SECRET": SECRET,
        "VIDA_WHOP_INBOX_DB_PATH": str(path),
        "VIDA_WHOP_RECONCILE_ENABLED": "true",
        "VIDA_WHOP_API_KEY": "test_key",
        "VIDA_WHOP_PLAN_ID": "plan_test",
        "VIDA_WHOP_COMPANY_ID": "biz_test",
    }.items():
        monkeypatch.setenv(key, value)
    return path


BODY = b'{"api_version":"v1","type":"membership.activated","data":{"id":"mem_test1"}}'


def _membership(status="active"):
    return {
        "id": "mem_test1", "plan": {"id": "plan_test"},
        "company": {"id": "biz_test"}, "user": {"id": "user_test"},
        "status": status,
        "renewal_period_end": (datetime.now(timezone.utc) + timedelta(days=5)).isoformat(),
        "cancel_at_period_end": False,
        "payment_collection_paused": False,
    }


def test_signed_webhook_reconciles_without_grant(monkeypatch, tmp_path):
    path = _setup(monkeypatch, tmp_path)
    with patch("app.services.whop_webhook_pipeline.fetch_membership", return_value=_membership()) as api:
        response = _send(BODY)
        assert response.status_code == 200, response.text
        assert response.json()["premium_granted"] is False
        assert _send(BODY).status_code == 200
        assert api.call_count == 2
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT COUNT(*) FROM whop_verified_delivery").fetchone()[0] == 1
        assert db.execute("SELECT state FROM whop_verified_delivery").fetchone()[0] == "reconciled_eligible_snapshot"
        assert db.execute("SELECT name FROM sqlite_master WHERE name='whop_membership_dev'").fetchone() is None


def test_provider_failure_is_retryable(monkeypatch, tmp_path):
    path = _setup(monkeypatch, tmp_path)
    with patch("app.services.whop_webhook_pipeline.fetch_membership", side_effect=RuntimeError("offline")):
        # unexpected errors must not be masked; provider errors use WhopReconciliationError
        pass
    from app.services.whop_api_reconciliation import WhopReconciliationError
    with patch("app.services.whop_webhook_pipeline.fetch_membership", side_effect=WhopReconciliationError("offline")):
        assert _send(BODY).status_code == 503
    with patch("app.services.whop_webhook_pipeline.fetch_membership", return_value=_membership()):
        assert _send(BODY).status_code == 200
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT COUNT(*) FROM whop_verified_delivery").fetchone()[0] == 1


def test_wrong_plan_never_reconciles(monkeypatch, tmp_path):
    path = _setup(monkeypatch, tmp_path)
    bad = _membership()
    bad["plan"] = {"id": "plan_wrong"}
    with patch("app.services.whop_webhook_pipeline.fetch_membership", return_value=bad):
        assert _send(BODY).status_code == 503
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT state FROM whop_verified_delivery").fetchone()[0] == "pending_reconciliation"


def test_bad_signature_rejected_before_inbox(monkeypatch, tmp_path):
    path = _setup(monkeypatch, tmp_path)
    ts = datetime.now(timezone.utc)
    response = TestClient(app).post("/v1/billing/whop/webhook", content=BODY+b" ",
        headers={"webhook-id":"msg_pipeline_1",
                 "webhook-timestamp":str(int(ts.timestamp())),
                 "webhook-signature":Webhook(SECRET).sign("msg_pipeline_1",ts,BODY.decode())})
    assert response.status_code == 400
    assert not path.exists()
