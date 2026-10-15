from __future__ import annotations

import time
from dataclasses import replace
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from jwt import PyJWKClient
from mcp.server import MCPServer
from mcp.server.auth.settings import AuthSettings
from mcp.server.transport_security import TransportSecuritySettings

from app.auth import (
    MCPHTTPAuthorizationMiddleware,
    MCP_TOOL_POLICIES,
    MCPToolScopeMiddleware,
    OIDCTokenVerifier,
    Principal,
    ROLE_ADMIN,
    ROLE_ENGINEER,
    ROLE_MANAGER,
    ROLE_VIEWER,
    SCOPE_ENGINEERING,
    SCOPE_MCP_READ,
    SCOPE_READ,
    SCOPE_WRITE,
    authorize_principal,
    rest_resource,
    scopes_from_claims,
)
from app.config import Settings
from app.platform.capabilities import ADDED_TOOLS, ORIGINAL_TOOLS


ISSUER = "https://issuer.example.com"
MCP_RESOURCE = "https://mcp.vida.example/mcp"


def _settings() -> Settings:
    return replace(
        Settings(),
        environment="test",
        auth_mode="oidc",
        api_token="",
        oidc_issuer=ISSUER,
        oidc_jwks_url=f"{ISSUER}/jwks",
        oidc_audience="https://api.vida.example",
        oidc_algorithms=("RS256",),
        oidc_roles_claim="roles",
        oidc_resources_claim="vida_resources",
        oidc_leeway_seconds=10,
        mcp_resource_url=MCP_RESOURCE,
        mcp_allowed_hosts=("mcp.vida.example", "mcp.vida.example:*"),
        mcp_allowed_origins=("https://client.example.com",),
    )


def _token(private_key, *, role: str, resources=None):
    now = int(time.time())
    return jwt.encode(
        {
            "iss": ISSUER,
            "sub": "user-1",
            "aud": MCP_RESOURCE,
            "iat": now,
            "exp": now + 600,
            "roles": [role],
            "vida_resources": resources or [],
            "azp": "security-policy-test",
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "test-key"},
    )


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


def test_every_exposed_mcp_tool_has_exactly_one_explicit_policy():
    tools = set(ORIGINAL_TOOLS + ADDED_TOOLS)
    assert len(tools) == len(ORIGINAL_TOOLS + ADDED_TOOLS)
    assert set(MCP_TOOL_POLICIES) == tools
    assert all(
        policy.access in {"READ", "ENGINEERING", "WRITE", "ADMIN"}
        for policy in MCP_TOOL_POLICIES.values()
    )


def test_role_hierarchy_uses_manager_and_keeps_operator_as_legacy_alias():
    scopes, roles = scopes_from_claims({"roles": ["operator"]}, "roles")
    assert roles == frozenset({ROLE_MANAGER})
    assert {SCOPE_READ, SCOPE_MCP_READ, SCOPE_ENGINEERING, SCOPE_WRITE} <= scopes

    viewer_scopes, viewer_roles = scopes_from_claims(
        {"roles": [ROLE_VIEWER]}, "roles"
    )
    assert viewer_roles == frozenset({ROLE_VIEWER})
    assert SCOPE_ENGINEERING not in viewer_scopes
    assert SCOPE_WRITE not in viewer_scopes


def test_resource_authorization_is_fail_closed_except_admin_or_explicit_grant():
    viewer = Principal(
        subject="u1",
        client_id="c1",
        issuer=ISSUER,
        scopes=frozenset({SCOPE_READ, SCOPE_MCP_READ}),
        roles=frozenset({ROLE_VIEWER}),
        resources=frozenset({"bill:b1", "integration_request:*"}),
        auth_type="oidc",
    )
    allowed, reason = authorize_principal(
        viewer,
        required_scope=SCOPE_READ,
        allowed_roles=frozenset({ROLE_VIEWER, ROLE_ENGINEER, ROLE_MANAGER, ROLE_ADMIN}),
        resource=("bill", "b1"),
    )
    assert (allowed, reason) == (True, "allow")

    denied, reason = authorize_principal(
        viewer,
        required_scope=SCOPE_READ,
        allowed_roles=frozenset({ROLE_VIEWER, ROLE_ENGINEER, ROLE_MANAGER, ROLE_ADMIN}),
        resource=("bill", "b2"),
    )
    assert (denied, reason) == (False, "resource")

    admin = replace(
        viewer,
        roles=frozenset({ROLE_ADMIN}),
        scopes=frozenset({SCOPE_MCP_READ, "vida:admin"}),
        resources=frozenset(),
    )
    assert authorize_principal(
        admin,
        required_scope=SCOPE_READ,
        allowed_roles=frozenset({ROLE_VIEWER}),
        resource=("bill", "anything"),
    ) == (True, "allow")


def test_rest_resource_extraction_only_targets_object_scoped_routes():
    assert rest_resource("/v1/bills/b1") == ("bill", "b1")
    assert rest_resource("/v1/bills/b1/correct") == ("bill", "b1")
    assert rest_resource("/v1/bills/status") is None
    assert rest_resource("/v1/integrations/requests/r1") == (
        "integration_request",
        "r1",
    )
    assert rest_resource("/v1/integrations/requests/r1/convert") == (
        "integration_request",
        "r1",
    )
    assert rest_resource("/v1/integrations/requests") is None


def test_mcp_http_step_up_returns_403_for_valid_underprivileged_token(monkeypatch):
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key()

    def fake_signing_key(self, token):
        return SimpleNamespace(key=public_key)

    monkeypatch.setattr(
        PyJWKClient,
        "get_signing_key_from_jwt",
        fake_signing_key,
    )

    settings = _settings()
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
        "vida-security-policy-test",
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

    transport = TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=["mcp.vida.example", "mcp.vida.example:*"],
        allowed_origins=["https://client.example.com"],
    )
    raw = server.streamable_http_app(
        streamable_http_path="/mcp",
        stateless_http=True,
        transport_security=transport,
    )
    wrapped = MCPHTTPAuthorizationMiddleware(
        raw,
        settings=settings,
        verifier=verifier,
    )

    viewer = _token(private_key, role=ROLE_VIEWER)
    common = {
        "MCP-Protocol-Version": "2025-06-18",
        "Origin": "https://client.example.com",
        "Authorization": f"Bearer {viewer}",
    }

    with TestClient(wrapped, base_url="https://mcp.vida.example") as client:
        init = _rpc(
            client,
            "initialize",
            {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "viewer", "version": "1"},
            },
            headers=common,
        )
        assert init.status_code == 200

        denied = _rpc(
            client,
            "tools/call",
            {"name": "pv_system_sizing", "arguments": {}},
            request_id=2,
            headers=common,
        )
        assert denied.status_code == 403
        challenge = denied.headers["WWW-Authenticate"]
        assert 'error="insufficient_scope"' in challenge
        assert f'scope="{SCOPE_ENGINEERING}"' in challenge


def test_resource_scoped_mcp_tool_requires_matching_grant(monkeypatch):
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key()

    monkeypatch.setattr(
        PyJWKClient,
        "get_signing_key_from_jwt",
        lambda self, token: SimpleNamespace(key=public_key),
    )
    settings = _settings()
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
        "vida-resource-policy-test",
        token_verifier=verifier,
        auth=auth,
        middleware=[MCPToolScopeMiddleware()],
    )

    @server.tool(name="integration_request_detail")
    def detail(request_id: str):
        return {"request_id": request_id}

    raw = server.streamable_http_app(
        streamable_http_path="/mcp",
        stateless_http=True,
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=["mcp.vida.example", "mcp.vida.example:*"],
            allowed_origins=["https://client.example.com"],
        ),
    )
    wrapped = MCPHTTPAuthorizationMiddleware(
        raw,
        settings=settings,
        verifier=verifier,
    )

    common = {
        "MCP-Protocol-Version": "2025-06-18",
        "Origin": "https://client.example.com",
    }

    denied_token = _token(private_key, role=ROLE_VIEWER, resources=["integration_request:r2"])
    allowed_token = _token(private_key, role=ROLE_VIEWER, resources=["integration_request:r1"])

    with TestClient(wrapped, base_url="https://mcp.vida.example") as client:
        denied = _rpc(
            client,
            "tools/call",
            {"name": "integration_request_detail", "arguments": {"request_id": "r1"}},
            headers={**common, "Authorization": f"Bearer {denied_token}"},
        )
        assert denied.status_code == 403
        assert "resource" in denied.json()["detail"]

        allowed = _rpc(
            client,
            "tools/call",
            {"name": "integration_request_detail", "arguments": {"request_id": "r1"}},
            request_id=2,
            headers={**common, "Authorization": f"Bearer {allowed_token}"},
        )
        assert allowed.status_code == 200
