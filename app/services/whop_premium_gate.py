"""Central premium gate for verified VIDA principals and persisted Whop membership.

This module MUST be called at the MCP tool dispatch boundary and relevant HTTP
routes before any premium operation. Until wired, it does not protect routes.
"""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import os
import psycopg
from .whop_identity_link_dev import AuthenticatedVidaUser, get_linked_whop_user
from .whop_membership_dev import membership_access


class PremiumRequired(PermissionError):
    pass


@dataclass(frozen=True)
class PremiumGateConfig:
    db_path: Path
    owner_issuer: str
    owner_subject: str
    plan_id: str
    enabled: bool = False
    product_id: str = ""
    api_key: str = ""
    company_id: str = ""


def _verified_allowlisted_principal(issuer: str, subject: str) -> bool:
    """Exact issuer+subject pair from server-managed configuration only.

    Format: VIDA_PREMIUM_ALLOWLIST_SUBJECTS='issuer|subject,issuer|subject'
    Email addresses and Whop IDs are not accepted as authentication evidence.
    """
    raw = os.getenv("VIDA_PREMIUM_ALLOWLIST_SUBJECTS", "")
    for entry in raw.split(","):
        allowed_issuer, separator, allowed_subject = entry.strip().partition("|")
        if (separator and allowed_issuer and allowed_subject
                and issuer == allowed_issuer.strip()
                and subject == allowed_subject.strip()):
            return True
    return False


def require_premium(issuer: str, subject: str, authenticated: bool,
                    config: PremiumGateConfig, *, now: datetime | None = None) -> None:
    """Fail closed unless verified owner or verified linked active subscriber."""
    if not config.enabled or not authenticated or not issuer or not subject:
        raise PremiumRequired("PREMIUM_NOT_CONFIGURED_OR_UNAUTHENTICATED")
    if _verified_allowlisted_principal(issuer, subject):
        return
    if (config.owner_issuer and config.owner_subject and
        issuer == config.owner_issuer and subject == config.owner_subject):
        return
    if not config.plan_id and not config.product_id:
        raise PremiumRequired("WHOP_PLAN_NOT_CONFIGURED")
    if (config.product_id or os.getenv("DATABASE_URL", "").strip()) and not config.api_key:
        raise PremiumRequired("SUBSCRIPTION_CHECK_UNAVAILABLE")
    identity = AuthenticatedVidaUser(issuer, subject, verified=True)
    try:
        whop_user = get_linked_whop_user(config.db_path, identity)
        if config.product_id:
            if (whop_user and config.product_id == "prod_XmqLVW2UqjUuL"
                    and os.getenv("DATABASE_URL", "").strip()):
                from .whop_connect_events import expert_revoked
                if expert_revoked(whop_user):
                    raise PremiumRequired("ACTIVE_WHOP_SUBSCRIPTION_REQUIRED")
            from .whop_live_access import check_product_access
            if whop_user and check_product_access(whop_user, config.product_id, config.api_key):
                return
            raise PremiumRequired("ACTIVE_WHOP_SUBSCRIPTION_REQUIRED")
        if os.getenv("DATABASE_URL", "").strip():
            from .whop_postgres import membership_access as postgres_access
            if whop_user and postgres_access(user_id=whop_user, plan_id=config.plan_id,
                    company_id=config.company_id, at=now or datetime.now(timezone.utc),
                    api_key=config.api_key):
                return
            raise PremiumRequired("ACTIVE_WHOP_SUBSCRIPTION_REQUIRED")
        if whop_user and membership_access(config.db_path, whop_user_id=whop_user,
                                          expected_plan_id=config.plan_id,
                                          at=now or datetime.now(timezone.utc)):
            return
    except PremiumRequired:
        # PermissionError subclasses OSError. Preserve a normal inactive-access
        # denial instead of misclassifying it as a provider/storage outage.
        raise
    except (OSError, ValueError, RuntimeError, psycopg.Error, __import__("sqlite3").DatabaseError):
        raise PremiumRequired("SUBSCRIPTION_CHECK_UNAVAILABLE") from None
    raise PremiumRequired("ACTIVE_WHOP_SUBSCRIPTION_REQUIRED")


