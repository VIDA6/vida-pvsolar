"""Fail-closed coverage audit for all registered MCP tools and FastAPI routes.

Discovers actual runtime registrations, not a hand-maintained endpoint list.
"""
from __future__ import annotations

import inspect
import pytest
from fastapi.routing import APIRoute
from starlette.routing import Mount

from app.auth import MCP_TOOL_POLICIES, MCPHTTPAuthorizationMiddleware, MCPToolScopeMiddleware
from app.main import app
from app.mcp_server import mcp, mcp_http_app
from app.services.whop_access_policy import (
    FREE_MCP_TOOLS, FREE_REST_GET_PATHS, FREE_REST_GET_PREFIXES,
    is_premium_mcp, is_premium_rest, premium_enforced, COMMERCE_OPERATIONS,
)


def _mcp_names():
    # MCPServer has a tool manager; list_tools is async on some SDK versions.
    import asyncio
    async def collect():
        result = await mcp.list_tools()
        return {tool.name for tool in result}
    return asyncio.run(collect())


def _rest_routes():
    return [
        (method, route.path)
        for route in app.routes if isinstance(route, APIRoute)
        for method in (route.methods or ())
        if method not in {"HEAD", "OPTIONS"}
    ]


def test_production_enforcement_cannot_be_disabled(monkeypatch):
    monkeypatch.setenv("VIDA_PREMIUM_ENFORCE_DEV", "false")
    assert premium_enforced("production")


def test_all_registered_mcp_tools_have_authorization_policy():
    names = _mcp_names()
    assert names, "No registered MCP tools discovered"
    missing = names - set(MCP_TOOL_POLICIES)
    assert not missing, f"MCP tools without authorization policy: {sorted(missing)}"


def test_free_mcp_tools_are_registered_and_read_only():
    names = _mcp_names()
    assert FREE_MCP_TOOLS <= names, f"Unknown free tools: {sorted(FREE_MCP_TOOLS - names)}"
    wrong = {name: MCP_TOOL_POLICIES[name].access for name in FREE_MCP_TOOLS
             if name in MCP_TOOL_POLICIES and MCP_TOOL_POLICIES[name].access != "READ"}
    assert not wrong, f"Free tools with non-READ authorization: {wrong}"


def test_every_nonfree_mcp_tool_requires_premium():
    names = _mcp_names()
    assert all(is_premium_mcp(name) for name in names - FREE_MCP_TOOLS)


OAUTH_LINK_OPERATIONS = frozenset({
    ("POST", "/v1/auth/whop/start"),
    ("GET", "/v1/auth/whop/callback"),
})


def test_all_rest_operations_classified():
    routes = _rest_routes()
    assert routes, "No FastAPI routes discovered"
    uncovered = [(method, path) for method, path in routes
                 if path.startswith("/v1/")
                 and not is_premium_rest(method, path)
                 and (method, path) not in OAUTH_LINK_OPERATIONS
                 and (method, path) not in COMMERCE_OPERATIONS
                 and not (method == "GET" and
                          (path in FREE_REST_GET_PATHS or path in FREE_REST_GET_PREFIXES))
                 and not (method == "POST" and path in {
                     "/v1/billing/webhook", "/v1/billing/whop/webhook",
                     "/v1/integrations/solarsanj/requests",
                     "/v1/integrations/pars-energy/requests",
                 })]
    assert not uncovered, f"Unexpected unmetered REST routes: {uncovered}"


def test_free_rest_paths_exist():
    routes = set(_rest_routes())
    missing = {( "GET", path) for path in FREE_REST_GET_PATHS if ("GET", path) not in routes}
    assert not missing, f"Free REST exceptions are stale: {sorted(missing)}"


def test_all_rest_mutations_are_premium_or_explicit_signed_webhooks():
    routes = _rest_routes()
    signed = {
        "/v1/billing/webhook", "/v1/billing/whop/webhook",
        "/v1/integrations/solarsanj/requests",
        "/v1/integrations/pars-energy/requests",
    }
    unguarded = [(method, path) for method, path in routes
                 if path.startswith("/v1/") and method in {"POST", "PUT", "PATCH", "DELETE"}
                 and path not in signed and not is_premium_rest(method, path)
                 and (method, path) not in OAUTH_LINK_OPERATIONS
                 and (method, path) not in COMMERCE_OPERATIONS]
    assert not unguarded, f"Unmetered mutation routes: {unguarded}"


def test_mcp_http_wrapper_installed():
    assert isinstance(mcp_http_app, MCPHTTPAuthorizationMiddleware)
    assert isinstance(mcp_http_app.app, object)


def test_mcp_inner_scope_middleware_installed():
    middleware = getattr(mcp, "_middleware", None)
    if middleware is None:
        middleware = getattr(mcp, "middleware", None)
    assert middleware is not None, "Cannot introspect MCP middleware registration"
    assert any(isinstance(item, MCPToolScopeMiddleware) for item in middleware), (
        "MCP tool-dispatch authorization middleware not registered"
    )


def test_all_rest_v1_routes_have_global_guard():
    user_middleware = getattr(app, "user_middleware", ())
    # FastAPI @app.middleware('http') installs BaseHTTPMiddleware with dispatch.
    assert any(
        getattr(getattr(item, "kwargs", {}), "get", lambda _: None)("dispatch") is not None
        and getattr(item.kwargs.get("dispatch"), "__name__", "") == "bearer_guard"
        for item in user_middleware
    ), "REST bearer_guard not installed"



def test_commerce_exceptions_are_explicit_and_registered():
    assert COMMERCE_OPERATIONS <= set(_rest_routes())
    assert is_premium_rest("POST", "/v1/commerce/unknown")
    assert is_premium_rest("DELETE", "/v1/commerce/status")
    assert is_premium_rest("POST", "/v1/commerce/reports/arbitrary")
