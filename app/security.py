from __future__ import annotations

import asyncio

import re

from fastapi import Request
from fastapi.responses import JSONResponse

from .auth import (
    OIDCTokenVerifier,
    allowed_roles_for_scope,
    audit_security_event,
    authenticate_rest_request,
    authorize_principal,
    required_rest_scope,
    rest_resource,
)
from .config import settings


_SIGNED_WEBHOOK_POST_PATHS = {
    "/v1/integrations/solarsanj/requests",
    "/v1/integrations/pars-energy/requests",
    "/v1/billing/webhook",
    "/v1/billing/whop/webhook",
}

_rest_verifier_key: tuple[str, ...] | None = None
_rest_verifier: OIDCTokenVerifier | None = None

_PUBLIC_ERROR_CODE_RE = re.compile(r"^[A-Z][A-Z0-9_]*(?::[A-Za-z0-9_.-]+)?$")
_PUBLIC_ERROR_CODES = frozenset({
    "INVALID_GEOMETRY",
    "INVALID_GEOMETRY_TYPE",
    "INVALID_COORDINATE",
    "UNSUPPORTED_CRS",
    "CRS_TRANSFORM_FAILED",
    "SITE_AREA_TOO_SMALL",
    "SITE_GEOMETRY_EMPTY",
    "GEOMETRY_VERTEX_LIMIT_EXCEEDED",
    "UNSAFE_GEOMETRY_METADATA",
    "GEOCODE_PROVIDER_UNCONFIGURED",
    "EARTH_ENGINE_SOLAR_RESOURCE_NOT_IMPLEMENTED",
    "UNKNOWN_SOLAR_RESOURCE_PROVIDER",
})


def safe_public_error_detail(exc: Exception, fallback: str) -> str:
    """Return only explicitly approved machine-safe codes; never raw internal details."""
    value = str(exc).strip()
    if not value or len(value) > 160 or not _PUBLIC_ERROR_CODE_RE.fullmatch(value):
        return fallback
    code = value.split(":", 1)[0]
    return value if code in _PUBLIC_ERROR_CODES else fallback


class _RequestBodyTooLarge(Exception):
    pass


class RequestSizeLimitMiddleware:
    """Bound HTTP/MCP request bodies even when Content-Length is absent or false."""

    def __init__(self, app, max_body_bytes: int):
        if max_body_bytes < 1024:
            raise ValueError("max_body_bytes must be at least 1024")
        self.app = app
        self.max_body_bytes = int(max_body_bytes)

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http":
            return await self.app(scope, receive, send)
        if str(scope.get("method", "")).upper() in {"GET", "HEAD", "OPTIONS"}:
            return await self.app(scope, receive, send)

        headers = {key.lower(): value for key, value in scope.get("headers", [])}
        raw_length = headers.get(b"content-length")
        if raw_length:
            try:
                declared = int(raw_length.decode("ascii"))
            except (ValueError, UnicodeDecodeError):
                response = JSONResponse(status_code=400, content={"detail": "Invalid Content-Length"})
                return await response(scope, receive, send)
            if declared < 0:
                response = JSONResponse(status_code=400, content={"detail": "Invalid Content-Length"})
                return await response(scope, receive, send)
            if declared > self.max_body_bytes:
                response = JSONResponse(status_code=413, content={"detail": "Request body exceeds configured limit"})
                return await response(scope, receive, send)

        received = 0
        response_started = False

        async def limited_receive():
            nonlocal received
            message = await receive()
            if message.get("type") == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_body_bytes:
                    raise _RequestBodyTooLarge
            return message

        async def tracked_send(message):
            nonlocal response_started
            if message.get("type") == "http.response.start":
                response_started = True
            await send(message)

        try:
            return await self.app(scope, limited_receive, tracked_send)
        except _RequestBodyTooLarge:
            if response_started:
                raise
            response = JSONResponse(status_code=413, content={"detail": "Request body exceeds configured limit"})
            return await response(scope, receive, send)


def _oidc_rest_verifier() -> OIDCTokenVerifier | None:
    global _rest_verifier_key, _rest_verifier
    if settings.auth_mode != "oidc":
        return None
    key = (
        settings.oidc_issuer,
        settings.oidc_jwks_url,
        settings.oidc_audience,
        ",".join(settings.oidc_algorithms),
        settings.oidc_roles_claim,
        settings.oidc_resources_claim,
        str(settings.oidc_leeway_seconds),
    )
    if _rest_verifier is None or _rest_verifier_key != key:
        _rest_verifier = OIDCTokenVerifier(
            settings,
            audience=settings.oidc_audience,
            resource=settings.oidc_audience,
        )
        _rest_verifier_key = key
    return _rest_verifier


def security_status() -> dict[str, object]:
    oidc_configured = bool(
        settings.oidc_issuer
        and settings.oidc_jwks_url
        and settings.oidc_audience
        and settings.mcp_resource_url
    )
    runtime_ready = (
        settings.environment != "production"
        or (settings.auth_mode == "oidc" and oidc_configured)
    )
    return {
        "environment": settings.environment,
        "auth_mode": settings.auth_mode,
        "runtime_ready": runtime_ready,
        "rest_oidc_configured": oidc_configured,
        "mcp_resource_configured": bool(settings.mcp_resource_url),
        "legacy_development_token_configured": bool(settings.api_token),
        "production_fail_closed": (
            settings.environment != "production" or settings.auth_mode == "oidc"
        ),
        "input_limits": {
            "request_max_body_bytes": settings.request_max_body_bytes,
            "gis_max_coordinates": settings.gis_max_coordinates,
            "document_max_file_bytes": settings.document_max_file_bytes,
            "document_max_pages": settings.document_max_pages,
        },
    }


def _auth_error(status_code: int, error: str, description: str, scope: str | None = None):
    parts = [f'error="{error}"', f'error_description="{description}"']
    if scope:
        parts.append(f'scope="{scope}"')
    return JSONResponse(
        status_code=status_code,
        content={"detail": description},
        headers={"WWW-Authenticate": f"Bearer {', '.join(parts)}"},
    )


async def bearer_guard(request: Request, call_next):
    """Authenticate/authorize REST routes while preserving exact signed POST webhooks."""
    signed_webhook = (
        request.method == "POST"
        and request.url.path in _SIGNED_WEBHOOK_POST_PATHS
    )
    if signed_webhook or (request.method == "GET" and request.url.path == "/v1/auth/whop/callback") or (request.method in {"GET", "POST"} and request.url.path == "/v1/auth/whop/open") or not request.url.path.startswith("/v1/"):
        return await call_next(request)

    # CORS preflight is policy metadata, not an authenticated application call.
    if request.method == "OPTIONS":
        return await call_next(request)

    principal = await authenticate_rest_request(
        request,
        settings,
        _oidc_rest_verifier(),
    )

    auth_required = settings.auth_mode == "oidc" or bool(settings.api_token)
    if auth_required and principal is None:
        audit_security_event(
            event="rest_authorization",
            path=request.url.path,
            method=request.method,
            principal=None,
            outcome="deny_unauthenticated",
        )
        return _auth_error(
            401,
            "invalid_token",
            "Authentication required",
        )

    from .services.whop_access_policy import (
        premium_enforced, is_premium_rest, enforce_premium_for_principal,
    )
    from .services.whop_premium_gate import PremiumRequired
    if premium_enforced(settings.environment) and is_premium_rest(request.method, request.url.path):
        try:
            await asyncio.to_thread(enforce_premium_for_principal, principal)
        except PremiumRequired as exc:
            from .services.subscription_response import subscription_tool_result
            return JSONResponse(status_code=403, content=(await asyncio.to_thread(subscription_tool_result, principal, str(exc)))["structuredContent"],
                                headers={"Cache-Control": "no-store"})

    # Development mode with no configured token deliberately preserves local tests.
    if principal is None:
        return await call_next(request)

    required = required_rest_scope(request.method, request.url.path)
    resource = rest_resource(request.url.path)
    allowed, reason = authorize_principal(
        principal,
        required_scope=required,
        allowed_roles=allowed_roles_for_scope(required),
        resource=resource,
    )
    if not allowed:
        audit_security_event(
            event="rest_authorization",
            path=request.url.path,
            method=request.method,
            principal=principal,
            outcome=f"deny_{reason}",
            required_scope=required,
            resource=resource,
        )
        return _auth_error(
            403,
            "insufficient_scope" if reason == "scope" else "insufficient_authorization",
            f"Insufficient authorization: {reason}",
            scope=required,
        )

    request.state.principal = principal
    audit_security_event(
        event="rest_authorization",
        path=request.url.path,
        method=request.method,
        principal=principal,
        outcome="allow",
        required_scope=required,
        resource=resource,
    )
    return await call_next(request)


