from __future__ import annotations

import asyncio
import hmac
import json
import logging
import re
from dataclasses import dataclass
from typing import Any

import jwt
from fastapi import Request
from jwt import InvalidTokenError, PyJWKClient, PyJWKClientError
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken
from mcp.server.context import CallNext, HandlerResult, ServerRequestContext
from mcp.shared.exceptions import MCPError

from .config import Settings


logger = logging.getLogger("vida.security")

SCOPE_READ = "vida:read"
SCOPE_ENGINEERING = "vida:engineering"
SCOPE_WRITE = "vida:write"
SCOPE_MCP_READ = "vida:mcp:read"
SCOPE_ADMIN = "vida:admin"

ALL_SCOPES = frozenset(
    {
        SCOPE_READ,
        SCOPE_ENGINEERING,
        SCOPE_WRITE,
        SCOPE_MCP_READ,
        SCOPE_ADMIN,
    }
)

ROLE_VIEWER = "viewer"
ROLE_ENGINEER = "engineer"
ROLE_MANAGER = "manager"
ROLE_ADMIN = "admin"

ROLE_ALIASES = {
    "operator": ROLE_MANAGER,  # backward-compatible claim alias
}
ROLE_SCOPES: dict[str, frozenset[str]] = {
    ROLE_VIEWER: frozenset({SCOPE_READ, SCOPE_MCP_READ}),
    ROLE_ENGINEER: frozenset({SCOPE_READ, SCOPE_MCP_READ, SCOPE_ENGINEERING}),
    ROLE_MANAGER: frozenset(
        {SCOPE_READ, SCOPE_MCP_READ, SCOPE_ENGINEERING, SCOPE_WRITE}
    ),
    ROLE_ADMIN: ALL_SCOPES,
}
ROLE_ORDER = {
    ROLE_VIEWER: 10,
    ROLE_ENGINEER: 20,
    ROLE_MANAGER: 30,
    ROLE_ADMIN: 40,
}


@dataclass(frozen=True)
class Principal:
    subject: str
    client_id: str
    issuer: str
    scopes: frozenset[str]
    roles: frozenset[str]
    resources: frozenset[str]
    auth_type: str

    def has_scope(self, scope: str) -> bool:
        return scope in self.scopes or SCOPE_ADMIN in self.scopes

    def has_any_role(self, allowed_roles: frozenset[str]) -> bool:
        return bool(self.roles & allowed_roles) or ROLE_ADMIN in self.roles

    def has_resource(self, kind: str, identifier: str) -> bool:
        if ROLE_ADMIN in self.roles:
            return True
        grants = self.resources
        return (
            "*" in grants
            or f"{kind}:*" in grants
            or f"{kind}:{identifier}" in grants
        )


@dataclass(frozen=True)
class ToolPolicy:
    access: str
    required_scope: str
    allowed_roles: frozenset[str]
    resource_kind: str | None = None
    resource_argument: str | None = None


READ_ROLES = frozenset(
    {ROLE_VIEWER, ROLE_ENGINEER, ROLE_MANAGER, ROLE_ADMIN}
)
ENGINEERING_ROLES = frozenset(
    {ROLE_ENGINEER, ROLE_MANAGER, ROLE_ADMIN}
)
WRITE_ROLES = frozenset({ROLE_MANAGER, ROLE_ADMIN})
ADMIN_ROLES = frozenset({ROLE_ADMIN})


def _policy(
    access: str,
    required_scope: str,
    roles: frozenset[str],
    *,
    resource_kind: str | None = None,
    resource_argument: str | None = None,
) -> ToolPolicy:
    return ToolPolicy(
        access=access,
        required_scope=required_scope,
        allowed_roles=roles,
        resource_kind=resource_kind,
        resource_argument=resource_argument,
    )


# Explicit deny-by-default policy for every currently exposed MCP tool.
MCP_TOOL_POLICIES: dict[str, ToolPolicy] = {
    "get_backend_status": _policy("READ", SCOPE_MCP_READ, READ_ROLES),
    "get_capabilities": _policy("READ", SCOPE_MCP_READ, READ_ROLES),
    "parse_pvsyst": _policy("ENGINEERING", SCOPE_ENGINEERING, ENGINEERING_ROLES),
    "fit_roof_plane": _policy("ENGINEERING", SCOPE_ENGINEERING, ENGINEERING_ROLES),
    "pack_pv_modules": _policy("ENGINEERING", SCOPE_ENGINEERING, ENGINEERING_ROLES),
    "export_kml": _policy("ENGINEERING", SCOPE_ENGINEERING, ENGINEERING_ROLES),
    "forecast_pv_ridge": _policy("ENGINEERING", SCOPE_ENGINEERING, ENGINEERING_ROLES),
    "normalize_telemetry": _policy("ENGINEERING", SCOPE_ENGINEERING, ENGINEERING_ROLES),
    "earth_engine_status": _policy("READ", SCOPE_MCP_READ, READ_ROLES),
    "earth_engine_initialize": _policy("WRITE", SCOPE_WRITE, WRITE_ROLES),
    "satellite_imagery_providers": _policy("READ", SCOPE_MCP_READ, READ_ROLES),
    "satellite_imagery_search": _policy("ENGINEERING", SCOPE_ENGINEERING, ENGINEERING_ROLES),
    "google_solar_status": _policy("READ", SCOPE_MCP_READ, READ_ROLES),
    "google_solar_building_insights": _policy("ENGINEERING", SCOPE_ENGINEERING, ENGINEERING_ROLES),
    "google_solar_data_layers": _policy("ENGINEERING", SCOPE_ENGINEERING, ENGINEERING_ROLES),
    "pv_system_sizing": _policy("ENGINEERING", SCOPE_ENGINEERING, ENGINEERING_ROLES),
    "pv_string_sizing": _policy("ENGINEERING", SCOPE_ENGINEERING, ENGINEERING_ROLES),
    "inverter_compatibility": _policy("ENGINEERING", SCOPE_ENGINEERING, ENGINEERING_ROLES),
    "bess_sizing": _policy("ENGINEERING", SCOPE_ENGINEERING, ENGINEERING_ROLES),
    "pvgis_solar_resource": _policy("ENGINEERING", SCOPE_ENGINEERING, ENGINEERING_ROLES),
    "pv_yield_estimate": _policy("ENGINEERING", SCOPE_ENGINEERING, ENGINEERING_ROLES),
    "pv_financial_model": _policy("ENGINEERING", SCOPE_ENGINEERING, ENGINEERING_ROLES),
    "validate_pv_design": _policy("ENGINEERING", SCOPE_ENGINEERING, ENGINEERING_ROLES),
    "design_pv_system": _policy("ENGINEERING", SCOPE_ENGINEERING, ENGINEERING_ROLES),
    "simulate_pv_bess_8760": _policy("ENGINEERING", SCOPE_ENGINEERING, ENGINEERING_ROLES),
    "optimize_pv_system": _policy("ENGINEERING", SCOPE_ENGINEERING, ENGINEERING_ROLES),
    "analyze_design_change": _policy("ENGINEERING", SCOPE_ENGINEERING, ENGINEERING_ROLES),
    "generate_engineering_report": _policy("ENGINEERING", SCOPE_ENGINEERING, ENGINEERING_ROLES),
    "review_pv_performance": _policy("ENGINEERING", SCOPE_ENGINEERING, ENGINEERING_ROLES),
    "explain_design_decision": _policy("ENGINEERING", SCOPE_ENGINEERING, ENGINEERING_ROLES),
    "catalog_health": _policy("READ", SCOPE_MCP_READ, READ_ROLES),
    "catalog_search_modules": _policy("READ", SCOPE_MCP_READ, READ_ROLES),
    "catalog_search_inverters": _policy("READ", SCOPE_MCP_READ, READ_ROLES),
    "catalog_search_batteries": _policy("READ", SCOPE_MCP_READ, READ_ROLES),
    "catalog_search_loads": _policy("READ", SCOPE_MCP_READ, READ_ROLES),
    "catalog_load_taxonomy": _policy("READ", SCOPE_MCP_READ, READ_ROLES),
    "catalog_pin_selection": _policy("ENGINEERING", SCOPE_ENGINEERING, ENGINEERING_ROLES),
    "gis_validate_geometry": _policy("ENGINEERING", SCOPE_ENGINEERING, ENGINEERING_ROLES),
    "gis_geometry_metrics": _policy("ENGINEERING", SCOPE_ENGINEERING, ENGINEERING_ROLES),
    "gis_usable_area": _policy("ENGINEERING", SCOPE_ENGINEERING, ENGINEERING_ROLES),
    "site_intelligence_build": _policy("ENGINEERING", SCOPE_ENGINEERING, ENGINEERING_ROLES),
    "site_suitability_evaluate": _policy("ENGINEERING", SCOPE_ENGINEERING, ENGINEERING_ROLES),
    "integration_inbox": _policy("READ", SCOPE_MCP_READ, READ_ROLES),
    "integration_request_detail": _policy(
        "READ",
        SCOPE_MCP_READ,
        READ_ROLES,
        resource_kind="integration_request",
        resource_argument="request_id",
    ),
    "integration_project_draft": _policy(
        "READ",
        SCOPE_MCP_READ,
        READ_ROLES,
        resource_kind="integration_request",
        resource_argument="request_id",
    ),
    "market_store_status": _policy("READ", SCOPE_MCP_READ, READ_ROLES),
    "market_latest": _policy("READ", SCOPE_MCP_READ, READ_ROLES),
    "market_history": _policy("READ", SCOPE_MCP_READ, READ_ROLES),
    "market_report_latest": _policy("READ", SCOPE_MCP_READ, READ_ROLES),
    "tsetmc_fetch_daily_snapshots": _policy("ENGINEERING", SCOPE_ENGINEERING, ENGINEERING_ROLES),
    "pvsyst_prepare_catalog_record": _policy("ENGINEERING", SCOPE_ENGINEERING, ENGINEERING_ROLES),
    "layout_project_3d": _policy("ENGINEERING", SCOPE_ENGINEERING, ENGINEERING_ROLES),
    "export_layout_obj": _policy("ENGINEERING", SCOPE_ENGINEERING, ENGINEERING_ROLES),
    "run_cloud_3d_pipeline": _policy("ENGINEERING", SCOPE_ENGINEERING, ENGINEERING_ROLES),
    "shading_obstacle_scene_3d": _policy("ENGINEERING", SCOPE_ENGINEERING, ENGINEERING_ROLES),
    "tracker_singleaxis": _policy("ENGINEERING", SCOPE_ENGINEERING, ENGINEERING_ROLES),
    "bifacial_infinite_sheds": _policy("ENGINEERING", SCOPE_ENGINEERING, ENGINEERING_ROLES),
    "get_map_bbox": _policy("ENGINEERING", SCOPE_ENGINEERING, ENGINEERING_ROLES),
    "roof_polygon_from_points": _policy("ENGINEERING", SCOPE_ENGINEERING, ENGINEERING_ROLES),
    "measure_polygon": _policy("ENGINEERING", SCOPE_ENGINEERING, ENGINEERING_ROLES),
    "measure_distance": _policy("ENGINEERING", SCOPE_ENGINEERING, ENGINEERING_ROLES),
    "coordinate_to_local_xy": _policy("ENGINEERING", SCOPE_ENGINEERING, ENGINEERING_ROLES),
    "true_scale_layout": _policy("ENGINEERING", SCOPE_ENGINEERING, ENGINEERING_ROLES),
    "analyze_rooftop": _policy("ENGINEERING", SCOPE_ENGINEERING, ENGINEERING_ROLES),
    "document_analyze": _policy("ENGINEERING", SCOPE_ENGINEERING, ENGINEERING_ROLES),
    "datasheet_extract": _policy("ENGINEERING", SCOPE_ENGINEERING, ENGINEERING_ROLES),
    "diagram_generate": _policy("ENGINEERING", SCOPE_ENGINEERING, ENGINEERING_ROLES),
    "engineering_pipeline_run": _policy("ENGINEERING", SCOPE_ENGINEERING, ENGINEERING_ROLES),
}


WRITE_REST_PATH_PATTERNS = frozenset(
    {
        "/v1/bills/persist",
        "/v1/market/refresh",
        "/v1/market/tsetmc/update",
    }
)
WRITE_REST_PREFIXES = (
    "/v1/bills/",
    "/v1/integrations/requests/",
)

_BILL_RESOURCE_RE = re.compile(
    r"^/v1/bills/([^/]+)(?:/(?:fields|tariff|correct))?$"
)
_INTEGRATION_RESOURCE_RE = re.compile(
    r"^/v1/integrations/requests/([^/]+)(?:/(?:convert|project-draft))?$"
)
_NON_RESOURCE_BILL_SEGMENTS = frozenset(
    {"status", "ocr", "persist", "parse", "analyze", "validate"}
)


def _as_strings(value: object) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [item for item in value.replace(",", " ").split() if item]
    if isinstance(value, (list, tuple, set, frozenset)):
        return [str(item).strip() for item in value if str(item).strip()]
    return []


def _canonical_role(value: str) -> str:
    role = value.strip().lower()
    return ROLE_ALIASES.get(role, role)


def scopes_from_claims(
    claims: dict,
    roles_claim: str,
) -> tuple[frozenset[str], frozenset[str]]:
    direct = set(_as_strings(claims.get("scope")))
    direct.update(_as_strings(claims.get("scp")))
    roles = frozenset(
        _canonical_role(role)
        for role in _as_strings(claims.get(roles_claim))
        if _canonical_role(role) in ROLE_SCOPES
    )
    expanded = set(direct)
    for role in roles:
        expanded.update(ROLE_SCOPES.get(role, ()))
    return frozenset(expanded), roles


def resources_from_claims(claims: dict, resources_claim: str) -> frozenset[str]:
    return frozenset(_as_strings(claims.get(resources_claim)))


def required_rest_scope(method: str, path: str) -> str:
    method = method.upper()
    if method == "POST" and path in {"/v1/commerce/session", "/v1/commerce/checkout"}:
        return SCOPE_READ
    if method == "POST" and path == "/v1/auth/whop/start":
        return SCOPE_READ
    if method in {"GET", "HEAD", "OPTIONS"}:
        return SCOPE_READ
    if method == "DELETE":
        return SCOPE_ADMIN
    if path in WRITE_REST_PATH_PATTERNS:
        return SCOPE_WRITE
    if path.startswith(WRITE_REST_PREFIXES) and (
        path.endswith("/correct") or path.endswith("/convert")
    ):
        return SCOPE_WRITE
    return SCOPE_ENGINEERING


def allowed_roles_for_scope(scope: str) -> frozenset[str]:
    if scope in {SCOPE_READ, SCOPE_MCP_READ}:
        return READ_ROLES
    if scope == SCOPE_ENGINEERING:
        return ENGINEERING_ROLES
    if scope == SCOPE_WRITE:
        return WRITE_ROLES
    return ADMIN_ROLES


def rest_resource(path: str) -> tuple[str, str] | None:
    match = _BILL_RESOURCE_RE.fullmatch(path)
    if match and match.group(1) not in _NON_RESOURCE_BILL_SEGMENTS:
        return "bill", match.group(1)
    match = _INTEGRATION_RESOURCE_RE.fullmatch(path)
    if match:
        return "integration_request", match.group(1)
    return None


def mcp_tool_policy(tool_name: str) -> ToolPolicy | None:
    return MCP_TOOL_POLICIES.get(tool_name)


def required_mcp_tool_scope(tool_name: str) -> str:
    policy = mcp_tool_policy(tool_name)
    return policy.required_scope if policy is not None else SCOPE_ADMIN


def _nested_argument(arguments: dict[str, Any], path: str) -> object | None:
    current: object = arguments
    for part in path.split("."):
        if not isinstance(current, dict):
            return None
        current = current.get(part)
    return current


def authorize_principal(
    principal: Principal,
    *,
    required_scope: str,
    allowed_roles: frozenset[str],
    resource: tuple[str, str] | None = None,
) -> tuple[bool, str]:
    if not principal.has_scope(required_scope):
        return False, "scope"
    if not principal.has_any_role(allowed_roles):
        return False, "role"
    if resource is not None and not principal.has_resource(*resource):
        return False, "resource"
    return True, "allow"


def development_principal(settings: Settings, authorization: str) -> Principal | None:
    if not settings.api_token:
        return None
    expected = f"Bearer {settings.api_token}"
    if not hmac.compare_digest(authorization, expected):
        return None
    return Principal(
        subject="legacy-development-token",
        client_id="vida-development",
        issuer="local-development",
        scopes=ALL_SCOPES,
        roles=frozenset({ROLE_ADMIN}),
        resources=frozenset({"*"}),
        auth_type="development-static",
    )


class OIDCTokenVerifier:
    """Validate signed OIDC JWTs and adapt them to MCP AccessToken objects."""

    def __init__(
        self,
        settings: Settings,
        *,
        audience: str,
        resource: str,
    ):
        if settings.auth_mode != "oidc":
            raise ValueError("OIDCTokenVerifier requires VIDA_AUTH_MODE=oidc")
        self.issuer = settings.oidc_issuer
        self.audience = audience
        self.resource = resource
        self.algorithms = tuple(settings.oidc_algorithms)
        self.roles_claim = settings.oidc_roles_claim
        self.resources_claim = settings.oidc_resources_claim
        self.leeway = settings.oidc_leeway_seconds
        self._jwks = PyJWKClient(
            settings.oidc_jwks_url,
            cache_keys=True,
            max_cached_keys=16,
            cache_jwk_set=True,
            lifespan=300,
            timeout=min(settings.http_timeout_seconds, 10.0),
            cooldown_duration=30,
        )

    def _decode_with_key(self, token: str, key: object) -> dict:
        return jwt.decode(
            token,
            key=key,
            algorithms=list(self.algorithms),
            audience=self.audience,
            issuer=self.issuer,
            leeway=self.leeway,
            options={"require": ["exp", "iss", "sub", "aud"]},
        )

    async def decode_claims(self, token: str) -> dict | None:
        try:
            signing_key = await asyncio.to_thread(
                self._jwks.get_signing_key_from_jwt, token
            )
            return self._decode_with_key(token, signing_key.key)
        except (InvalidTokenError, PyJWKClientError, OSError, ValueError, TypeError) as exc:
            # Record only the failure type; tokens and claims must stay private.
            logger.warning("oidc_token_rejected reason=%s", type(exc).__name__)
            return None

    async def verify_token(self, token: str) -> AccessToken | None:
        claims = await self.decode_claims(token)
        if claims is None:
            return None
        scopes, roles = scopes_from_claims(claims, self.roles_claim)
        resources = resources_from_claims(claims, self.resources_claim)
        subject = str(claims["sub"])
        client_id = str(
            claims.get("azp")
            or claims.get("client_id")
            or claims.get("sub")
        )
        expires_at = int(claims["exp"])
        safe_claims = {
            "iss": str(claims["iss"]),
            "roles": sorted(roles),
            "resources": sorted(resources),
        }
        return AccessToken(
            token=token,
            client_id=client_id,
            scopes=sorted(scopes),
            expires_at=expires_at,
            resource=self.resource,
            subject=subject,
            claims=safe_claims,
        )


def principal_from_access_token(token: AccessToken) -> Principal:
    claims = token.claims or {}
    roles = frozenset(_as_strings(claims.get("roles")))
    resources = frozenset(_as_strings(claims.get("resources")))
    return Principal(
        subject=token.subject or token.client_id,
        client_id=token.client_id,
        issuer=str(claims.get("iss") or ""),
        scopes=frozenset(token.scopes),
        roles=roles,
        resources=resources,
        auth_type="oidc",
    )


def bearer_token(authorization: str) -> str | None:
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        return None
    return token.strip()


async def authenticate_rest_request(
    request: Request,
    settings: Settings,
    verifier: OIDCTokenVerifier | None,
) -> Principal | None:
    authorization = request.headers.get("authorization", "")
    if settings.auth_mode == "development":
        principal = development_principal(settings, authorization)
        if settings.api_token and principal is None:
            return None
        return principal

    token = bearer_token(authorization)
    if token is None or verifier is None:
        return None
    access = await verifier.verify_token(token)
    if access is None:
        return None
    return principal_from_access_token(access)


def audit_security_event(
    *,
    event: str,
    path: str,
    method: str,
    principal: Principal | None,
    outcome: str,
    required_scope: str | None = None,
    resource: tuple[str, str] | None = None,
) -> None:
    logger.info(
        "security_event event=%s outcome=%s method=%s path=%s subject=%s "
        "client_id=%s auth_type=%s required_scope=%s resource=%s",
        event,
        outcome,
        method,
        path,
        principal.subject if principal else "anonymous",
        principal.client_id if principal else "anonymous",
        principal.auth_type if principal else "none",
        required_scope or "",
        f"{resource[0]}:{resource[1]}" if resource else "",
    )


class MCPToolScopeMiddleware:
    """Defense-in-depth authorization after MCP authentication."""

    async def __call__(
        self,
        ctx: ServerRequestContext,
        call_next: CallNext,
    ) -> HandlerResult:
        if ctx.method != "tools/call":
            return await call_next(ctx)

        params = dict(ctx.params or {})
        tool_name = str(params.get("name") or "")
        policy = mcp_tool_policy(tool_name)
        token = get_access_token()

        from .services.whop_access_policy import (
            premium_enforced, is_premium_mcp, enforce_premium_for_principal,
        )
        from .services.whop_premium_gate import PremiumRequired
        from .config import settings
        if premium_enforced(settings.environment) and is_premium_mcp(tool_name):
            if token is None:
                raise MCPError(code=-32003, message="Premium authentication required")
            try:
                await asyncio.to_thread(enforce_premium_for_principal, principal_from_access_token(token))
            except PremiumRequired as exc:
                from mcp.types import CallToolResult
                from .services.subscription_response import subscription_tool_result
                if str(exc) == "SUBSCRIPTION_REQUIRED":
                    from .services.vida_commerce_mcp import single_project_result
                    single = await asyncio.to_thread(single_project_result,
                        principal_from_access_token(token), tool_name, params.get("arguments") or {})
                    if single is not None:
                        return CallToolResult(**single)
                return CallToolResult(**(await asyncio.to_thread(subscription_tool_result, principal_from_access_token(token), str(exc))))
        if token is None:
            return await call_next(ctx)

        if policy is None:
            raise MCPError(code=-32003, message="Tool authorization policy missing")

        principal = principal_from_access_token(token)
        arguments = params.get("arguments")
        if not isinstance(arguments, dict):
            arguments = {}

        resource = None
        if policy.resource_kind and policy.resource_argument:
            resource_id = _nested_argument(arguments, policy.resource_argument)
            if resource_id is None:
                raise MCPError(code=-32003, message="Resource identifier required")
            resource = (policy.resource_kind, str(resource_id))

        allowed, reason = authorize_principal(
            principal,
            required_scope=policy.required_scope,
            allowed_roles=policy.allowed_roles,
            resource=resource,
        )
        if not allowed:
            logger.warning(
                "security_event event=mcp_tool_authorization outcome=deny_%s "
                "tool=%s subject=%s required_scope=%s resource=%s",
                reason,
                tool_name,
                principal.subject,
                policy.required_scope,
                f"{resource[0]}:{resource[1]}" if resource else "",
            )
            message = (
                "Insufficient scope"
                if reason == "scope"
                else f"Insufficient authorization: {reason}"
            )
            raise MCPError(code=-32003, message=message)

        return await call_next(ctx)


class MCPHTTPAuthorizationMiddleware:
    """Return RFC 6750-style 403 step-up challenges before JSON-RPC execution.

    The MCP SDK handles token authentication, 401 challenges and protected
    resource metadata. This wrapper adds per-tool scope/role/resource checks at
    the HTTP boundary so a valid-but-underprivileged token receives HTTP 403
    instead of only a JSON-RPC tool error.
    """

    def __init__(
        self,
        app,
        *,
        settings: Settings,
        verifier: OIDCTokenVerifier | None,
        max_body_bytes: int = 2 * 1024 * 1024,
    ):
        self.app = app
        self.settings = settings
        self.verifier = verifier
        self.max_body_bytes = max_body_bytes

    async def __call__(self, scope, receive, send):
        if (
            scope.get("type") != "http"
            or scope.get("method") != "POST"
            or self.settings.auth_mode != "oidc"
            or self.verifier is None
        ):
            await self.app(scope, receive, send)
            return

        body = bytearray()
        more_body = True
        while more_body:
            message = await receive()
            if message.get("type") != "http.request":
                continue
            body.extend(message.get("body", b""))
            if len(body) > self.max_body_bytes:
                await self._response(
                    send,
                    413,
                    {"detail": "MCP request body too large"},
                    [],
                )
                return
            more_body = bool(message.get("more_body", False))

        delivered = False

        replay_waiter = asyncio.Event()

        async def replay_receive():
            nonlocal delivered
            if not delivered:
                delivered = True
                return {
                    "type": "http.request",
                    "body": bytes(body),
                    "more_body": False,
                }
            # Do not synthesize an early disconnect. Streamable HTTP may still
            # be producing the response after consuming the request body.
            await replay_waiter.wait()
            return {"type": "http.disconnect"}  # pragma: no cover

        try:
            payload = json.loads(bytes(body) or b"{}")
        except (json.JSONDecodeError, UnicodeDecodeError):
            await self.app(scope, replay_receive, send)
            return

        if not isinstance(payload, dict) or payload.get("method") != "tools/call":
            await self.app(scope, replay_receive, send)
            return

        headers = {
            key.decode("latin-1").lower(): value.decode("latin-1")
            for key, value in scope.get("headers", [])
        }
        raw_token = bearer_token(headers.get("authorization", ""))
        if raw_token is None:
            await self.app(scope, replay_receive, send)
            return

        access = await self.verifier.verify_token(raw_token)
        if access is None:
            await self.app(scope, replay_receive, send)
            return

        params = payload.get("params")
        if not isinstance(params, dict):
            params = {}
        tool_name = str(params.get("name") or "")
        policy = mcp_tool_policy(tool_name)
        if policy is None:
            await self._forbidden(
                send,
                required_scope=SCOPE_ADMIN,
                description="Tool authorization policy missing",
            )
            return

        principal = principal_from_access_token(access)
        arguments = params.get("arguments")
        if not isinstance(arguments, dict):
            arguments = {}
        resource = None
        if policy.resource_kind and policy.resource_argument:
            resource_id = _nested_argument(arguments, policy.resource_argument)
            if resource_id is None:
                await self._forbidden(
                    send,
                    required_scope=policy.required_scope,
                    description="Resource identifier required",
                )
                return
            resource = (policy.resource_kind, str(resource_id))

        allowed, reason = authorize_principal(
            principal,
            required_scope=policy.required_scope,
            allowed_roles=policy.allowed_roles,
            resource=resource,
        )
        if not allowed:
            audit_security_event(
                event="mcp_tool_authorization",
                path=tool_name,
                method="tools/call",
                principal=principal,
                outcome=f"deny_{reason}",
                required_scope=policy.required_scope,
                resource=resource,
            )
            await self._forbidden(
                send,
                required_scope=policy.required_scope,
                description=f"Insufficient authorization: {reason}",
            )
            return

        from .services.whop_access_policy import (
            premium_enforced, is_premium_mcp, enforce_premium_for_principal,
        )
        from .services.whop_premium_gate import PremiumRequired
        if premium_enforced(self.settings.environment) and is_premium_mcp(tool_name):
            try:
                await asyncio.to_thread(enforce_premium_for_principal, principal)
            except PremiumRequired as exc:
                from .services.subscription_response import subscription_tool_result
                if str(exc) == "SUBSCRIPTION_REQUIRED":
                    from .services.vida_commerce_mcp import single_project_result
                    single = await asyncio.to_thread(single_project_result, principal, tool_name, arguments)
                    if single is not None:
                        await self._response(send, 200, {
                            "jsonrpc": "2.0", "id": payload.get("id"), "result": single,
                        }, [(b"cache-control", b"no-store")])
                        return
                # A billing denial is a tool result, never an OAuth scope challenge.
                await self._response(send, 200, {
                    "jsonrpc": "2.0", "id": payload.get("id"),
                    "result": await asyncio.to_thread(subscription_tool_result, principal, str(exc)),
                }, [(b"cache-control", b"no-store")])
                return

        await self.app(scope, replay_receive, send)

    async def _forbidden(
        self,
        send,
        *,
        required_scope: str,
        description: str,
    ) -> None:
        challenge = (
            'Bearer error="insufficient_scope", '
            f'error_description="{description}", '
            f'scope="{required_scope}"'
        )
        await self._response(
            send,
            403,
            {"detail": description},
            [(b"www-authenticate", challenge.encode("latin-1"))],
        )

    async def _response(self, send, status: int, payload: dict, headers: list) -> None:
        body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        base_headers = [
            (b"content-type", b"application/json"),
            (b"content-length", str(len(body)).encode("ascii")),
        ]
        await send(
            {
                "type": "http.response.start",
                "status": status,
                "headers": base_headers + headers,
            }
        )
        await send({"type": "http.response.body", "body": body})


