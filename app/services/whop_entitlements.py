"""VIDA Whop entitlement policy. No checkout secrets or self-declared roles.

Provider verification must happen in an authenticated server adapter before
creating VerifiedMembership. This module is fail-closed and side-effect free.
"""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime, timezone
import hmac


class PremiumAccessDenied(PermissionError):
    pass


@dataclass(frozen=True)
class VerifiedIdentity:
    issuer: str
    subject: str
    authenticated: bool = False


@dataclass(frozen=True)
class VerifiedMembership:
    issuer: str
    subject: str
    provider: str
    product_id: str
    status: str
    expires_at: datetime
    server_verified: bool = False


def _valid_identity(identity: VerifiedIdentity) -> bool:
    return bool(identity.authenticated and identity.issuer and identity.subject)


def is_owner_exempt(
    identity: VerifiedIdentity,
    *,
    configured_owner_issuer: str,
    configured_owner_subject: str,
) -> bool:
    """Only a trusted, authenticated OIDC issuer/subject pair may be exempt."""
    if not _valid_identity(identity) or not configured_owner_issuer or not configured_owner_subject:
        return False
    return hmac.compare_digest(identity.issuer, configured_owner_issuer) and hmac.compare_digest(
        identity.subject, configured_owner_subject
    )


def has_premium_access(
    identity: VerifiedIdentity,
    *,
    configured_owner_issuer: str,
    configured_owner_subject: str,
    membership: VerifiedMembership | None,
    expected_whop_product_id: str,
    now: datetime | None = None,
) -> bool:
    if not _valid_identity(identity):
        return False
    if is_owner_exempt(
        identity,
        configured_owner_issuer=configured_owner_issuer,
        configured_owner_subject=configured_owner_subject,
    ):
        return True
    if membership is None or not membership.server_verified or not expected_whop_product_id:
        return False
    if membership.provider != "whop" or membership.status != "active":
        return False
    if not (hmac.compare_digest(identity.issuer, membership.issuer) and
            hmac.compare_digest(identity.subject, membership.subject) and
            hmac.compare_digest(membership.product_id, expected_whop_product_id)):
        return False
    at = now or datetime.now(timezone.utc)
    if at.tzinfo is None or membership.expires_at.tzinfo is None:
        return False
    return membership.expires_at > at


def require_premium_access(identity: VerifiedIdentity, **kwargs: object) -> None:
    if not has_premium_access(identity, **kwargs):
        raise PremiumAccessDenied("PREMIUM_ACCESS_REQUIRED")
