from __future__ import annotations

import asyncio
import importlib
import json
import time
from dataclasses import replace
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import FastAPI
from fastapi.testclient import TestClient
from jwt import PyJWKClient
from mcp.server import MCPServer
from mcp.server.auth.settings import AuthSettings
from mcp.server.transport_security import TransportSecuritySettings

from app.config import Settings
from app.auth import (
    MCPHTTPAuthorizationMiddleware,
    MCPToolScopeMiddleware,
    MCP_TOOL_POLICIES,
    OIDCTokenVerifier,
    ROLE_MANAGER,
    SCOPE_ADMIN,
    SCOPE_ENGINEERING,
    SCOPE_MCP_READ,
    SCOPE_READ,
    SCOPE_WRITE,
    authorize_principal,
    mcp_tool_policy,
    required_mcp_tool_scope,
    required_rest_scope,
    resources_from_claims,
    rest_resource,
    scopes_from_claims,
)
from app.platform.capabilities import ADDED_TOOLS, ORIGINAL_TOOLS


ISSUER = "https://issuer.example.com"
JWKS_URL = "https://issuer.example.com/.well-known/jwks.json"
REST_AUDIENCE = "https://api.vida.example"
MCP_RESOURCE = "https://mcp.vida.example/mcp"


@pytest.fixture
def rsa_keys(monkeypatch):
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key()

    def fake_signing_key(self, token):
        return SimpleNamespace(key=public_key)

    monkeypatch.setattr(
        PyJWKClient,
        "get_signing_key_from_jwt",
        fake_signing_key,
    )
    return private_key, public_key


def oidc_settings(**changes):
    base = Settings()
    values = dict(
        environment="test",
        auth_mode="oidc",
        api_token="",
        oidc_issuer=ISSUER,
        oidc_jwks_url=JWKS_URL,
        oidc_audience=REST_AUDIENCE,
        oidc_algorithms=("RS256",),
        oidc_roles_claim="roles",
        oidc_resources_claim="vida_resources",
        oidc_leeway_seconds=10,
        mcp_resource_url=MCP_RESOURCE,
        mcp_allowed_hosts=("mcp.vida.example", "mcp.vida.example:*"),
        mcp_allowed_origins=("https://client.example.com",),
        cors_origins=("https://client.example.com",),
    )
    values.update(changes)
    return replace(base, **values)


def signed_token(
    private_key,
    *,
    roles,
    audience=None,
    subject="user-1",
    scopes=None,
    resources=None,
    issuer=ISSUER,
):
    now = int(time.time())
    claims = {
        "iss": issuer,
        "sub": subject,
        "aud": audience or [REST_AUDIENCE, MCP_RESOURCE],
        "iat": now,
        "exp": now + 600,
        "roles": roles,
        "azp": "test-client",
    }
    if scopes is not None:
        claims["scope"] = scopes
    if resources is not None:
        claims["vida_resources"] = resources
    return jwt.encode(
        claims,
        private_key,
        algorithm="RS256",
        headers={"kid": "test-key"},
    )


def test_render_defaults_fail_closed_without_oidc_configuration(monkeypatch):
    for name in (
        "VIDA_ENVIRONMENT",
        "VIDA_AUTH_MODE",
        "VIDA_OIDC_ISSUER",
        "VIDA_OIDC_JWKS_URL",
        "VIDA_OIDC_AUDIENCE",
        "VIDA_MCP_RESOURCE_URL",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("RENDER", "true")
    with pytest.raises(ValueError, match="OIDC configuration missing"):
        Settings()


def test_production_explicitly_rejects_development_auth(monkeypatch):
    monkeypatch.setenv("VIDA_ENVIRONMENT", "production")
    monkeypatch.setenv("VIDA_AUTH_MODE", "development")
    monkeypatch.delenv("RENDER", raising=False)
    with pytest.raises(ValueError, match="Production requires"):
        Settings()


def test_oidc_rejects_symmetric_algorithm_and_insecure_remote_urls():
    base = Settings()
    with pytest.raises(ValueError, match="symmetric"):
        replace(
            base,
            environment="test",
            auth_mode="oidc",
            oidc_issuer=ISSUER,
            oidc_jwks_url=JWKS_URL,
            oidc_audience=REST_AUDIENCE,
            oidc_algorithms=("HS256",),
            mcp_resource_url=MCP_RESOURCE,
        )
    with pytest.raises(ValueError, match="HTTPS"):
        replace(
            base,
            environment="test",
            auth_mode="oidc",
            oidc_issuer="http://issuer.example.com",
            oidc_jwks_url=JWKS_URL,
            oidc_audience=REST_AUDIENCE,
            oidc_algorithms=("RS256",),
            mcp_resource_url=MCP_RESOURCE,
        )


def test_verified_roles_expand_to_scopes_only_after_claim_validation():
    scopes, roles = scopes_from_claims(
        {"scope": "custom:scope", "roles": ["engineer"]},
        "roles",
    )
    assert roles == frozenset({"engineer"})
    assert {"custom:scope", SCOPE_READ, SCOPE_MCP_READ, SCOPE_ENGINEERING} <= scopes
    assert SCOPE_WRITE not in scopes


def test_oidc_verifier_validates_signature_issuer_audience_and_expansion(rsa_keys):
    private_key, _ = rsa_keys
    settings = oidc_settings()
    verifier = OIDCTokenVerifier(
        settings,
        audience=REST_AUDIENCE,
        resource=REST_AUDIENCE,
    )
    token = signed_token(private_key, roles=["engineer"])
    access = asyncio.run(verifier.verify_token(token))
    assert access is not None
    assert access.subject == "user-1"
    assert access.client_id == "test-client"
    assert access.resource == REST_AUDIENCE
    assert SCOPE_ENGINEERING in access.scopes
    assert SCOPE_READ in access.scopes

    wrong = OIDCTokenVerifier(
        settings,
        audience="https://wrong.example",
        resource="https://wrong.example",
    )
    assert asyncio.run(wrong.verify_token(token)) is None


def test_scope_policy_classifies_read_engineering_write_and_mcp():
    assert required_rest_scope("GET", "/v1/catalog/health") == SCOPE_READ
    assert required_rest_scope("POST", "/v1/roof/fit-plane") == SCOPE_ENGINEERING
    assert required_rest_scope("POST", "/v1/bills/persist") == SCOPE_WRITE
    assert required_rest_scope("POST", "/v1/bills/b1/correct") == SCOPE_WRITE
    assert required_rest_scope("POST", "/v1/integrations/requests/r1/convert") == SCOPE_WRITE
    assert required_mcp_tool_scope("get_backend_status") == SCOPE_MCP_READ
    assert required_mcp_tool_scope("pv_system_sizing") == SCOPE_ENGINEERING


def test_rest_oidc_middleware_enforces_roles_scopes_and_hmac_boundary(monkeypatch, rsa_keys):
    private_key, _ = rsa_keys
    settings = oidc_settings()

    import app.security as security

    monkeypatch.setattr(security, "settings", settings)
    monkeypatch.setattr(security, "_rest_verifier", None)
    monkeypatch.setattr(security, "_rest_verifier_key", None)

    local = FastAPI()
    local.middleware("http")(security.bearer_guard)

    @local.get("/v1/read")
    def read_route():
        return {"ok": True}

    @local.post("/v1/compute")
    def compute_route():
        return {"ok": True}

    @local.post("/v1/bills/persist")
    def write_route():
        return {"ok": True}

    @local.post("/v1/integrations/solarsanj/requests")
    def hmac_route():
        return {"boundary": "hmac"}

    @local.get("/v1/bills/{bill_id}")
    def bill_route(bill_id: str):
        return {"bill_id": bill_id}

    viewer = signed_token(private_key, roles=["viewer"])
    viewer_b1 = signed_token(
        private_key,
        roles=["viewer"],
        resources=["bill:b1"],
    )
    engineer = signed_token(private_key, roles=["engineer"])
    operator = signed_token(private_key, roles=["operator"])

    with TestClient(local) as client:
        no_auth = client.get("/v1/read")
        assert no_auth.status_code == 401
        assert "WWW-Authenticate" in no_auth.headers

        ok_read = client.get(
            "/v1/read",
            headers={"Authorization": f"Bearer {viewer}"},
        )
        assert ok_read.status_code == 200

        denied_compute = client.post(
            "/v1/compute",
            headers={"Authorization": f"Bearer {viewer}"},
        )
        assert denied_compute.status_code == 403
        assert SCOPE_ENGINEERING in denied_compute.headers["WWW-Authenticate"]

        ok_compute = client.post(
            "/v1/compute",
            headers={"Authorization": f"Bearer {engineer}"},
        )
        assert ok_compute.status_code == 200

        denied_write = client.post(
            "/v1/bills/persist",
            headers={"Authorization": f"Bearer {engineer}"},
        )
        assert denied_write.status_code == 403
        assert SCOPE_WRITE in denied_write.headers["WWW-Authenticate"]

        ok_write = client.post(
            "/v1/bills/persist",
            headers={"Authorization": f"Bearer {operator}"},
        )
        assert ok_write.status_code == 200

        allowed_bill = client.get(
            "/v1/bills/b1",
            headers={"Authorization": f"Bearer {viewer_b1}"},
        )
        assert allowed_bill.status_code == 200

        denied_other_bill = client.get(
            "/v1/bills/b2",
            headers={"Authorization": f"Bearer {viewer_b1}"},
        )
        assert denied_other_bill.status_code == 403
        assert "insufficient_authorization" in denied_other_bill.headers["WWW-Authenticate"]

        denied_bill_without_resource_claim = client.get(
            "/v1/bills/b1",
            headers={"Authorization": f"Bearer {viewer}"},
        )
        assert denied_bill_without_resource_claim.status_code == 403

        hmac_boundary = client.post("/v1/integrations/solarsanj/requests")
        assert hmac_boundary.status_code == 200
        assert hmac_boundary.json()["boundary"] == "hmac"


def _rpc(client, method, params=None, request_id=1, headers=None):
    return client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": request_id,
            "method": method,
            "params": params or {},
        },
        headers={
            "Accept": "application/json, text/event-stream",
            **(headers or {}),
        },
    )


def test_mcp_native_oauth_resource_server_and_tool_scope_policy(monkeypatch, rsa_keys):
    private_key, _ = rsa_keys
    settings = oidc_settings()

    verifier = OIDCTokenVerifier(
        settings,
        audience=MCP_RESOURCE,
        resource=MCP_RESOURCE,
    )
    auth = AuthSettings(
        issuer_url=ISSUER,
        resource_server_url=MCP_RESOURCE,
        required_scopes=[SCOPE_MCP_READ],
        validate_token_resource=True,
    )
    server = MCPServer(
        "vida-security-test",
        token_verifier=verifier,
        auth=auth,
        middleware=[MCPToolScopeMiddleware()],
    )

    @server.tool(name="get_backend_status")
    def read_tool():
        return {"kind": "read"}

    @server.tool(name="pv_system_sizing")
    def engineering_tool():
        return {"kind": "engineering"}

    @server.tool(name="integration_request_detail")
    def resource_tool(request_id: str):
        return {"request_id": request_id}

    transport = TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=["mcp.vida.example", "mcp.vida.example:*"],
        allowed_origins=["https://client.example.com"],
    )
    raw_mcp_app = server.streamable_http_app(
        streamable_http_path="/mcp",
        stateless_http=True,
        transport_security=transport,
    )
    mcp_app = MCPHTTPAuthorizationMiddleware(
        raw_mcp_app,
        settings=settings,
        verifier=verifier,
    )

    viewer = signed_token(private_key, roles=["viewer"])
    viewer_r1 = signed_token(
        private_key,
        roles=["viewer"],
        resources=["integration_request:r1"],
    )
    engineer = signed_token(private_key, roles=["engineer"])
    common = {
        "MCP-Protocol-Version": "2025-06-18",
        "Origin": "https://client.example.com",
    }

    with TestClient(mcp_app, base_url="https://mcp.vida.example") as client:
        metadata = client.get("/.well-known/oauth-protected-resource/mcp")
        assert metadata.status_code == 200
        assert metadata.json()["resource"].rstrip("/") == MCP_RESOURCE.rstrip("/")
        assert metadata.json()["authorization_servers"] == [ISSUER]

        missing = _rpc(
            client,
            "initialize",
            {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "no-auth", "version": "1"},
            },
            headers=common,
        )
        assert missing.status_code == 401
        assert "resource_metadata=" in missing.headers["WWW-Authenticate"]

        viewer_headers = {
            **common,
            "Authorization": f"Bearer {viewer}",
        }
        init = _rpc(
            client,
            "initialize",
            {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "viewer", "version": "1"},
            },
            headers=viewer_headers,
        )
        assert init.status_code == 200, init.text

        read = _rpc(
            client,
            "tools/call",
            {"name": "get_backend_status", "arguments": {}},
            request_id=2,
            headers=viewer_headers,
        )
        assert read.status_code == 200
        assert "read" in read.text

        denied = _rpc(
            client,
            "tools/call",
            {"name": "pv_system_sizing", "arguments": {}},
            request_id=3,
            headers=viewer_headers,
        )
        assert denied.status_code == 403
        assert 'error="insufficient_scope"' in denied.headers["WWW-Authenticate"]
        assert SCOPE_ENGINEERING in denied.headers["WWW-Authenticate"]

        denied_resource = _rpc(
            client,
            "tools/call",
            {
                "name": "integration_request_detail",
                "arguments": {"request_id": "r1"},
            },
            request_id=31,
            headers=viewer_headers,
        )
        assert denied_resource.status_code == 403
        assert "Insufficient authorization: resource" in denied_resource.text

        viewer_r1_headers = {
            **common,
            "Authorization": f"Bearer {viewer_r1}",
        }
        allowed_resource = _rpc(
            client,
            "tools/call",
            {
                "name": "integration_request_detail",
                "arguments": {"request_id": "r1"},
            },
            request_id=32,
            headers=viewer_r1_headers,
        )
        assert allowed_resource.status_code == 200
        assert "r1" in allowed_resource.text

        engineer_headers = {
            **common,
            "Authorization": f"Bearer {engineer}",
        }
        init2 = _rpc(
            client,
            "initialize",
            {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "engineer", "version": "1"},
            },
            request_id=4,
            headers=engineer_headers,
        )
        assert init2.status_code == 200

        allowed = _rpc(
            client,
            "tools/call",
            {"name": "pv_system_sizing", "arguments": {}},
            request_id=5,
            headers=engineer_headers,
        )
        assert allowed.status_code == 200
        assert "engineering" in allowed.text


def test_every_declared_mcp_tool_has_exactly_one_explicit_policy():
    declared = set(ORIGINAL_TOOLS + ADDED_TOOLS)
    assert len(declared) == len(ORIGINAL_TOOLS + ADDED_TOOLS)
    assert set(MCP_TOOL_POLICIES) == declared
    for name in declared:
        policy = mcp_tool_policy(name)
        assert policy is not None
        assert policy.access in {"READ", "ENGINEERING", "WRITE", "ADMIN"}
        assert policy.required_scope in {
            SCOPE_MCP_READ,
            SCOPE_ENGINEERING,
            SCOPE_WRITE,
            SCOPE_ADMIN,
        }


def test_unknown_mcp_tool_is_deny_by_default():
    assert mcp_tool_policy("future_unclassified_tool") is None
    assert required_mcp_tool_scope("future_unclassified_tool") == SCOPE_ADMIN


def test_operator_claim_is_canonicalized_to_manager_role():
    scopes, roles = scopes_from_claims(
        {"roles": ["operator"]},
        "roles",
    )
    assert roles == frozenset({ROLE_MANAGER})
    assert SCOPE_WRITE in scopes


def test_resource_claims_and_rest_resource_classification():
    grants = resources_from_claims(
        {"vida_resources": ["bill:b1", "integration_request:*"]},
        "vida_resources",
    )
    assert grants == frozenset({"bill:b1", "integration_request:*"})
    assert rest_resource("/v1/bills/b1") == ("bill", "b1")
    assert rest_resource("/v1/bills/b1/fields") == ("bill", "b1")
    assert rest_resource("/v1/bills/status") is None
    assert rest_resource("/v1/integrations/requests/r1") == (
        "integration_request",
        "r1",
    )
