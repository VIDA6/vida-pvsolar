"""Integration checks for actual REST guard and MCP ASGI boundary.

No live payment credentials or network are required.
"""
import asyncio
import json
from types import SimpleNamespace
from unittest.mock import patch
import pytest
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from mcp.server.auth.provider import AccessToken

from app import security
from app.auth import MCPHTTPAuthorizationMiddleware, MCPToolScopeMiddleware
from app.services.whop_premium_gate import PremiumRequired


def _principal(subject="buyer", auth_type="oidc"):
    return SimpleNamespace(issuer="https://issuer.example", subject=subject,
                           auth_type=auth_type, client_id="client",
                           has_scope=lambda scope: True,
                           has_any_role=lambda roles: True,
                           has_resource=lambda kind, ident: True)


def _rest_client(monkeypatch, principal):
    app = FastAPI()
    app.middleware("http")(security.bearer_guard)
    @app.post("/v1/pvsyst/parse-text")
    def paid():
        return {"executed": True}
    @app.get("/v1/plugin/context")
    def context():
        return {"executed": True}
    @app.get("/v1/equipment/status")
    def free():
        return {"executed": True}
    monkeypatch.setattr(security, "settings", SimpleNamespace(auth_mode="oidc", environment="production"))
    async def fake_auth(*args):
        return principal
    monkeypatch.setattr(security, "authenticate_rest_request", fake_auth)
    monkeypatch.setattr(security, "_oidc_rest_verifier", lambda: None)
    return TestClient(app)


def test_rest_premium_denied_before_handler(monkeypatch):
    client = _rest_client(monkeypatch, _principal())
    with patch("app.services.whop_access_policy.enforce_premium_for_principal", side_effect=PremiumRequired("NO")):
        response = client.post("/v1/pvsyst/parse-text", json={})
    assert response.status_code == 403
    assert response.json().get("executed") is not True


def test_rest_premium_allowed_after_gate(monkeypatch):
    client = _rest_client(monkeypatch, _principal())
    with patch("app.services.whop_access_policy.enforce_premium_for_principal") as gate:
        response = client.post("/v1/pvsyst/parse-text", json={})
    assert response.status_code == 200 and response.json()["executed"]
    gate.assert_called_once()


def test_rest_free_path_no_premium_check(monkeypatch):
    client = _rest_client(monkeypatch, _principal())
    with patch("app.services.whop_access_policy.enforce_premium_for_principal", side_effect=AssertionError("must not call")):
        response = client.get("/v1/equipment/status")
    assert response.status_code == 200


def test_plugin_context_requires_expert(monkeypatch):
    client = _rest_client(monkeypatch, _principal())
    with patch("app.services.whop_access_policy.enforce_premium_for_principal", side_effect=PremiumRequired("NO")):
        response = client.get("/v1/plugin/context")
    assert response.status_code == 403
    assert response.json().get("executed") is not True


def test_rest_unauthenticated_is_401(monkeypatch):
    client = _rest_client(monkeypatch, None)
    response = client.post("/v1/pvsyst/parse-text", json={})
    assert response.status_code == 401


class _Verifier:
    async def verify_token(self, token):
        if token != "valid":
            return None
        return AccessToken(token=token, client_id="client", scopes=["vida:engineering", "vida:mcp:read"],
                           subject="buyer", expires_at=4102444800,
                           claims={"iss": "https://issuer.example", "roles": ["engineer"]})


async def _mcp_request(app, tool="design_pv_system"):
    calls = []
    async def downstream(scope, receive, send):
        calls.append("executed")
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})
    wrapper = MCPHTTPAuthorizationMiddleware(downstream, settings=SimpleNamespace(
        auth_mode="oidc", environment="production"), verifier=_Verifier())
    payload = json.dumps({"jsonrpc":"2.0", "id":1, "method":"tools/call",
                          "params":{"name":tool, "arguments":{}}}).encode()
    messages = []
    consumed = False
    async def receive():
        nonlocal consumed
        if consumed:
            raise AssertionError("request read twice")
        consumed = True
        return {"type":"http.request", "body":payload, "more_body":False}
    async def send(message):
        messages.append(message)
    await wrapper({"type":"http", "method":"POST", "headers":[(b"authorization",b"Bearer valid")]}, receive, send)
    return next(m["status"] for m in messages if m["type"]=="http.response.start"), calls


def test_mcp_http_premium_denied_before_dispatch():
    with patch("app.services.whop_access_policy.enforce_premium_for_principal", side_effect=PremiumRequired("NO")):
        status, calls = asyncio.run(_mcp_request(None))
    assert status == 200 and calls == []


def test_mcp_http_premium_allowed_after_gate():
    with patch("app.services.whop_access_policy.enforce_premium_for_principal") as gate:
        status, calls = asyncio.run(_mcp_request(None))
    assert status == 200 and calls == ["executed"]
    gate.assert_called_once()


def test_mcp_http_free_tool():
    with patch("app.services.whop_access_policy.enforce_premium_for_principal", side_effect=AssertionError("must not call")):
        status, calls = asyncio.run(_mcp_request(None, tool="get_capabilities"))
    assert status == 200 and calls == ["executed"]


