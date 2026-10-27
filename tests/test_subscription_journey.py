"""Exercise the actual MCP guard with a changing authoritative provider.

Provider responses are simulated: this test does not charge a card or create a
production entitlement. PostgreSQL schema/RLS is checked separately in deployment.
"""
import asyncio
import json
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import patch

import psycopg
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.services.whop_premium_gate import PremiumGateConfig, PremiumRequired, require_premium
from app.services.whop_identity_link_dev import (
    AuthenticatedVidaUser, VerifiedWhopUser, initialize, link_verified_accounts,
)
from app.services.subscription_response import subscription_tool_result
from app.whop_oauth_api import router
from test_whop_runtime_integration import _mcp_request


def test_free_paid_restart_revoked_journey(tmp_path, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    path = tmp_path / "links.sqlite3"
    initialize(path)
    cfg = PremiumGateConfig(path, "https://issuer.example", "owner", "", True,
                            "prod_main", "test-key")
    principal = SimpleNamespace(issuer="https://issuer.example", subject="buyer", auth_type="oidc")
    def guard(_principal):
        require_premium(_principal.issuer, _principal.subject, True, cfg)
    async def run():
        with patch("app.services.whop_access_policy.enforce_premium_for_principal", guard):
            return await _mcp_request(None)
    with patch("app.services.whop_live_access.check_product_access", return_value=False):
        assert asyncio.run(run()) == (200, [])
    guidance = subscription_tool_result(principal)
    assert guidance["isError"] is True
    assert guidance["structuredContent"]["purchase_url"] == "https://vida-pvsolar.onrender.com/pricing"
    assert "اشتراک" in guidance["content"][0]["text"]
    link_verified_accounts(path, AuthenticatedVidaUser(principal.issuer, "buyer", True),
                           VerifiedWhopUser("user_buyer", True))
    # A purchase alone is insufficient until the provider grants access.
    with patch("app.services.whop_live_access.check_product_access", return_value=False):
        assert asyncio.run(run()) == (200, [])
    with patch("app.services.whop_live_access.check_product_access", return_value=True):
        assert asyncio.run(run()) == (200, ["executed"])
        # Reconstructing configuration/process state retains the identity link.
        cfg = replace(cfg)
        assert asyncio.run(run()) == (200, ["executed"])
    with patch("app.services.whop_live_access.check_product_access", return_value=False):
        assert asyncio.run(run()) == (200, [])


def test_database_failure_never_falls_back_to_sqlite(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://invalid/db")
    cfg = PremiumGateConfig(tmp_path / "unused.db", "iss", "owner", "", True, "prod_main", "key")
    with patch("app.services.whop_postgres.linked_user", side_effect=psycopg.OperationalError):
        with pytest.raises(PremiumRequired, match="SUBSCRIPTION_CHECK_UNAVAILABLE"):
            require_premium("iss", "buyer", True, cfg)
    assert not cfg.db_path.exists()
    result = subscription_tool_result(reason="SUBSCRIPTION_CHECK_UNAVAILABLE")
    assert "purchase_url" not in result["structuredContent"]
    assert "پرداخت مجدد" in result["content"][0]["text"]


def test_durable_link_is_used_for_authorization(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_URL", "postgresql://invalid/db")
    cfg = PremiumGateConfig(tmp_path / "unused.db", "iss", "owner", "", True, "prod_main", "key")
    with patch("app.services.whop_postgres.linked_user", return_value="user_paid") as lookup:
        with patch("app.services.whop_live_access.check_product_access", return_value=True) as check:
            require_premium("iss", "buyer", True, cfg)
    lookup.assert_called_once_with("iss", "buyer")
    check.assert_called_once_with("user_paid", "prod_main", "key")
    assert not cfg.db_path.exists()


def test_handoff_consent_cookie_and_replay(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://invalid/db")
    monkeypatch.setenv("VIDA_WHOP_OAUTH_CLIENT_ID", "app_test")
    monkeypatch.setenv("VIDA_WHOP_OAUTH_REDIRECT_URI",
                        "https://vida-pvsolar.onrender.com/v1/auth/whop/callback")
    app = FastAPI(); app.include_router(router)
    client = TestClient(app, base_url="https://vida-pvsolar.onrender.com")
    ticket = "a" * 43
    page = client.get("/v1/auth/whop/open", params={"ticket": ticket})
    assert page.status_code == 200 and "<form" in page.text
    assert "no-referrer" == page.headers["referrer-policy"]
    assert "set-cookie" not in page.headers
    assert client.post("/v1/auth/whop/open", data={"ticket": ticket}).status_code == 403
    from app.services.whop_oauth_flow import PendingOAuthFlow, OAuthFlowRejected
    with patch("app.services.whop_postgres.consume_handoff", return_value=("iss", "buyer")):
        with patch("app.whop_oauth_api.issue_flow", return_value=PendingOAuthFlow("state", "bind", "v"*64, "nonce")):
            response = client.post("/v1/auth/whop/open", data={"ticket": ticket},
                headers={"origin": "https://vida-pvsolar.onrender.com"}, follow_redirects=False)
    assert response.status_code == 303 and "code_challenge_method=S256" in response.headers["location"]
    assert all(flag in response.headers["set-cookie"] for flag in ("Secure", "HttpOnly", "SameSite=lax"))
    with patch("app.services.whop_postgres.consume_handoff", side_effect=OAuthFlowRejected):
        assert client.post("/v1/auth/whop/open", data={"ticket": ticket},
            headers={"origin": "https://vida-pvsolar.onrender.com"}).status_code == 400


def test_mcp_denial_is_actionable_jsonrpc(monkeypatch):
    from app.auth import MCPHTTPAuthorizationMiddleware
    from test_whop_runtime_integration import _Verifier
    monkeypatch.delenv("DATABASE_URL", raising=False)
    messages = []
    async def downstream(*args):
        raise AssertionError("Paid handler must not execute")
    wrapper = MCPHTTPAuthorizationMiddleware(downstream,
        settings=SimpleNamespace(auth_mode="oidc", environment="production"), verifier=_Verifier())
    async def run():
        async def receive():
            return {"type":"http.request", "body":json.dumps({"jsonrpc":"2.0", "id":7,
                "method":"tools/call", "params":{"name":"design_pv_system"}}).encode()}
        async def send(message): messages.append(message)
        with patch("app.services.whop_access_policy.enforce_premium_for_principal", side_effect=PremiumRequired("NO")):
            await wrapper({"type":"http", "method":"POST", "headers":[(b"authorization",b"Bearer valid")]}, receive, send)
    asyncio.run(run())
    assert messages[0]["status"] == 200
    assert not any(k == b"www-authenticate" for k, _ in messages[0]["headers"])
    result = json.loads(messages[1]["body"])
    assert result["id"] == 7 and result["result"]["isError"]
    assert result["result"]["structuredContent"]["code"] == "SUBSCRIPTION_REQUIRED"


def test_real_signed_webhook_reaches_durable_pipeline(monkeypatch):
    from datetime import datetime, timezone
    import base64
    from standardwebhooks.webhooks import Webhook
    from app.billing_api import router as billing_router
    monkeypatch.setenv("DATABASE_URL", "postgresql://invalid/db")
    secret = "ws_local_journey_signing_key"
    monkeypatch.setenv("VIDA_WHOP_WEBHOOK_SECRET", secret)
    monkeypatch.setenv("VIDA_WHOP_RECONCILE_ENABLED", "true")
    monkeypatch.setenv("VIDA_WHOP_COMPANY_ID", "biz_test")
    app = FastAPI(); app.include_router(billing_router)
    body = json.dumps({"api_version":"v1", "type":"membership.activated",
                       "data":{"id":"mem_test"}}, separators=(",", ":")).encode()
    now = datetime.now(timezone.utc)
    signature = Webhook(base64.b64encode(secret.encode()).decode()).sign("evt_test", now, body.decode())
    headers = {"webhook-id":"evt_test", "webhook-timestamp":str(int(now.timestamp())),
               "webhook-signature":signature, "content-type":"application/json"}
    with patch("app.services.whop_postgres.process_postgres_delivery", return_value="eligible_snapshot") as persist:
        response = TestClient(app).post("/v1/billing/whop/webhook", content=body, headers=headers)
        assert response.status_code == 200
        assert response.json()["reconciliation"] == "eligible_snapshot"
        assert persist.call_args.kwargs["raw_body"] == body
        assert persist.call_args.kwargs["reconcile"] is True
        # Changing a single byte must be rejected before persistence.
        bad = TestClient(app).post("/v1/billing/whop/webhook",
            content=body.replace(b"mem_test", b"mem_fake"), headers=headers)
        assert bad.status_code == 400
        persist.assert_called_once()

