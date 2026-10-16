"""VIDA project platform governance boundary.

VIDA is the platform steward. Stewardship does not establish a tenant's
ownership, does not bypass per-resource authorization, and does not grant
unrestricted access to customer project records.

This additive module is not yet wired into the operational API.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from ..auth import Principal, ROLE_ADMIN


PLATFORM_STEWARD = "VIDA"


class ProjectGovernanceRole(str, Enum):
    PLATFORM_STEWARD = "PLATFORM_STEWARD"
    TENANT_CUSTODIAN = "TENANT_CUSTODIAN"


@dataclass(frozen=True)
class ProjectGovernance:
    project_id: str
    tenant_id: str
    platform_steward: str = PLATFORM_STEWARD

    def __post_init__(self) -> None:
        if not isinstance(self.project_id, str) or not self.project_id or self.project_id != self.project_id.strip():
            raise ValueError("PROJECT_ID_REQUIRED")
        if not isinstance(self.tenant_id, str) or not self.tenant_id or self.tenant_id != self.tenant_id.strip():
            raise ValueError("TENANT_ID_REQUIRED")
        if self.platform_steward != PLATFORM_STEWARD:
            raise ValueError("INVALID_PLATFORM_STEWARD")


def require_project_grant(
    principal: Principal, governance: ProjectGovernance, *,
    tenant_id: str, project_id: str,
) -> None:
    """Fail closed unless caller's requested scope and grants both match.

    This guard is additional to existing role/scope and owner-evidence checks.
    Administrative access remains subject to a separate audited policy.
    """
    if (not isinstance(tenant_id, str) or not isinstance(project_id, str)
            or not tenant_id or not project_id
            or tenant_id != tenant_id.strip() or project_id != project_id.strip()):
        raise PermissionError("PROJECT_SCOPE_UNVERIFIED")
    if (governance.tenant_id, governance.project_id) != (tenant_id, project_id):
        raise PermissionError("PROJECT_SCOPE_UNVERIFIED")
    if ROLE_ADMIN in principal.roles:
        raise PermissionError("ADMIN_ACCESS_REQUIRES_AUDITED_POLICY")
    if f"tenant:{tenant_id}" not in principal.resources:
        raise PermissionError("PROJECT_SCOPE_UNVERIFIED")
    if f"project:{project_id}" not in principal.resources:
        raise PermissionError("PROJECT_SCOPE_UNVERIFIED")
