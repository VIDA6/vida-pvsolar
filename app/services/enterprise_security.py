"""Shared enterprise tenant/project authorization boundary.

This module reuses the canonical app.auth.Principal resource-grant model.
It does not introduce a second RBAC system.
"""
from __future__ import annotations

from ..auth import Principal


def authorize_enterprise_resource(
    principal: Principal,
    *,
    tenant_id: str,
    project_id: str,
) -> None:
    if not principal.has_resource("tenant", tenant_id):
        raise PermissionError("TENANT_ACCESS_DENIED")
    if not principal.has_resource("project", project_id):
        raise PermissionError("PROJECT_ACCESS_DENIED")


def assert_same_tenant(
    expected_tenant_id: str,
    actual_tenant_id: str,
) -> None:
    if expected_tenant_id != actual_tenant_id:
        raise PermissionError("TENANT_RESOURCE_MISMATCH")


def assert_same_project(
    expected_project_id: str,
    actual_project_id: str,
) -> None:
    if expected_project_id != actual_project_id:
        raise PermissionError("PROJECT_RESOURCE_MISMATCH")


def authorize_enterprise_record(
    principal: Principal,
    *,
    record,
) -> None:
    tenant_id = getattr(record, "tenant_id", None)
    project_id = getattr(record, "project_id", None)
    if not tenant_id:
        raise PermissionError("TENANT_CONTEXT_REQUIRED")
    if not project_id:
        raise PermissionError("PROJECT_CONTEXT_REQUIRED")
    authorize_enterprise_resource(
        principal,
        tenant_id=str(tenant_id),
        project_id=str(project_id),
    )


def assert_same_revision(
    expected_revision: int,
    actual_revision: int,
) -> None:
    if expected_revision != actual_revision:
        raise PermissionError("REVISION_RESOURCE_MISMATCH")
