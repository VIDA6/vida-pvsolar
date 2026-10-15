"""D1 ownership evidence guard; deliberately not wired into production.

VIDA governs the platform and projects. This does not make customer data
cross-tenant accessible and does not establish the project creator/owner.
"""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime, timezone
from ..auth import Principal

@dataclass(frozen=True)
class OwnershipEvidence:
    project_id: str
    tenant_id: str
    owner_issuer: str
    owner_subject: str
    effective_from: datetime
    effective_until: datetime | None = None
    verified: bool = False
    revoked: bool = False
    conflicting: bool = False

def require_verified_owner(
    principal: Principal, *, tenant_id: str, project_id: str,
    evidence: OwnershipEvidence | None, at_time: datetime,
) -> None:
    """Require exact verified historical owner; grants are separate, not proof."""
    if principal.auth_type != "oidc" or not principal.issuer or not principal.subject:
        raise PermissionError("OWNERSHIP_UNVERIFIED")
    if evidence is None or not evidence.verified or evidence.revoked or evidence.conflicting:
        raise PermissionError("OWNERSHIP_UNVERIFIED")
    if not all((tenant_id, project_id, evidence.owner_issuer, evidence.owner_subject)):
        raise PermissionError("OWNERSHIP_UNVERIFIED")
    if (evidence.tenant_id, evidence.project_id) != (tenant_id, project_id):
        raise PermissionError("OWNERSHIP_UNVERIFIED")
    if (evidence.owner_issuer, evidence.owner_subject) != (principal.issuer, principal.subject):
        raise PermissionError("OWNERSHIP_UNVERIFIED")
    if at_time.tzinfo is None or evidence.effective_from.tzinfo is None:
        raise PermissionError("OWNERSHIP_UNVERIFIED")
    if evidence.effective_until is not None and evidence.effective_until.tzinfo is None:
        raise PermissionError("OWNERSHIP_UNVERIFIED")
    instant = at_time.astimezone(timezone.utc)
    if instant < evidence.effective_from.astimezone(timezone.utc):
        raise PermissionError("OWNERSHIP_UNVERIFIED")
    if evidence.effective_until is not None and instant >= evidence.effective_until.astimezone(timezone.utc):
        raise PermissionError("OWNERSHIP_UNVERIFIED")
