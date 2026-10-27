"""Server-side premium authorization policy. Never infer premium from roles."""
from __future__ import annotations
import os
import re
from pathlib import Path
from .whop_premium_gate import PremiumRequired, _verified_allowlisted_principal

# Only public discovery/status endpoints are free. Everything else is premium.
FREE_MCP_TOOLS = frozenset({
    "get_backend_status", "get_capabilities", "earth_engine_status",
    "google_solar_status", "catalog_health", "catalog_search_modules",
    "catalog_search_inverters", "catalog_search_batteries",
    "catalog_search_loads", "catalog_load_taxonomy", "market_store_status",
})
FREE_REST_GET_PATHS = frozenset({
    "/v1/equipment/status", "/v1/loads/status",
    "/v1/earth-engine/status", "/v1/google-solar/status",
})
FREE_REST_GET_PREFIXES = ("/v1/equipment/search",)
COMMERCE_OPERATIONS = frozenset({
    ("POST", "/v1/commerce/session"), ("POST", "/v1/commerce/checkout"),
    ("GET", "/v1/commerce/status"),
    ("POST", "/v1/commerce/evaluations/{purchase}"),
    ("GET", "/v1/commerce/reports/{report_id}"),
})


def is_commerce_rest(method: str, path: str) -> bool:
    if (method.upper(), path) in COMMERCE_OPERATIONS:
        return True
    return bool((method.upper() == "POST" and re.fullmatch(r"/v1/commerce/evaluations/[A-Za-z0-9_-]{1,160}", path))
                or (method.upper() == "GET" and re.fullmatch(r"/v1/commerce/reports/[A-Za-z0-9_-]{1,160}", path)))


WEBHOOK_PATHS = frozenset({"/v1/billing/webhook", "/v1/billing/whop/webhook"})

def premium_enforced(environment: str) -> bool:
    return environment.strip().lower() == "production" or os.getenv("VIDA_PREMIUM_ENFORCE_DEV", "").lower() == "true"

def premium_config() -> PremiumGateConfig:
    return PremiumGateConfig(
        db_path=Path(os.getenv("VIDA_WHOP_DB_PATH", "") or "/nonexistent/vida-whop-membership.sqlite3"),
        owner_issuer=os.getenv("VIDA_OWNER_OIDC_ISSUER", ""),
        owner_subject=os.getenv("VIDA_OWNER_OIDC_SUBJECT", ""),
        plan_id=os.getenv("VIDA_WHOP_PLAN_ID", ""),
        enabled=True,
        company_id=os.getenv("VIDA_WHOP_COMPANY_ID", ""),
        product_id=os.getenv("VIDA_WHOP_PRODUCT_ID", ""),
        api_key=os.getenv("VIDA_WHOP_API_KEY", "") or os.getenv("WHOP_API_KEY", ""),
    )

def is_premium_mcp(tool_name: str) -> bool:
    return tool_name not in FREE_MCP_TOOLS

def is_premium_rest(method: str, path: str) -> bool:
    if is_commerce_rest(method, path):
        return False
    if path in WEBHOOK_PATHS or path in {"/v1/auth/whop/start", "/v1/auth/whop/callback"}:
        return False
    if method.upper() in {"OPTIONS", "HEAD"}:
        return False
    if method.upper() == "GET" and (path in FREE_REST_GET_PATHS or path in FREE_REST_GET_PREFIXES):
        return False
    return path.startswith("/v1/")

def enforce_premium_for_principal(principal) -> None:
    """Only verified Auth0 identities explicitly allowlisted may use premium tools."""
    if not principal or principal.auth_type != "oidc" or not principal.issuer or not principal.subject:
        raise PremiumRequired("OWNER_AUTHENTICATION_REQUIRED")
    owner = (os.getenv("VIDA_OWNER_OIDC_ISSUER", "").strip(), os.getenv("VIDA_OWNER_OIDC_SUBJECT", "").strip())
    if (owner[0] and owner[1] and (principal.issuer, principal.subject) == owner) or _verified_allowlisted_principal(principal.issuer, principal.subject):
        return
    from .vida_commerce import enabled, CommerceError
    if enabled():
        from .vida_commerce_store import has_subscription
        import psycopg
        try:
            if has_subscription(principal.issuer, principal.subject):
                return
        except (CommerceError, psycopg.Error, OSError):
            raise PremiumRequired("SUBSCRIPTION_CHECK_UNAVAILABLE") from None
        raise PremiumRequired("SUBSCRIPTION_REQUIRED")
    raise PremiumRequired("OWNER_ACCESS_REQUIRED")

