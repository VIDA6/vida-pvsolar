import pytest

from app.auth import Principal
from app.services.vida_project_governance import (
    PLATFORM_STEWARD, ProjectGovernance, require_project_grant,
)


def actor(resources, roles=("manager",)):
    return Principal(
        subject="user", issuer="https://issuer.example", client_id="client",
        scopes=frozenset({"vida:read"}), roles=frozenset(roles),
        resources=frozenset(resources), auth_type="oidc",
    )


def test_vida_is_platform_steward():
    assert ProjectGovernance(project_id="p1", tenant_id="t1").platform_steward == PLATFORM_STEWARD


@pytest.mark.parametrize("value", ["", "OTHER", "vida"])
def test_unapproved_platform_steward_denied(value):
    with pytest.raises(ValueError, match="INVALID_PLATFORM_STEWARD"):
        ProjectGovernance(project_id="p1", tenant_id="t1", platform_steward=value)


def test_explicit_tenant_and_project_grants_required():
    require_project_grant(
        actor({"tenant:t1", "project:p1"}),
        ProjectGovernance(project_id="p1", tenant_id="t1"),
        tenant_id="t1", project_id="p1",
    )


@pytest.mark.parametrize("grants", [
    set(), {"tenant:t1"}, {"project:p1"},
    {"tenant:t2", "project:p1"}, {"tenant:t1", "project:p2"},
])
def test_missing_or_foreign_grants_denied(grants):
    with pytest.raises(PermissionError, match="PROJECT_SCOPE_UNVERIFIED"):
        require_project_grant(
            actor(grants), ProjectGovernance(project_id="p1", tenant_id="t1"),
            tenant_id="t1", project_id="p1",
        )


def test_wrong_tenant_or_project_denied_even_with_grants():
    with pytest.raises(PermissionError, match="PROJECT_SCOPE_UNVERIFIED"):
        require_project_grant(
            actor({"tenant:*", "project:*"}),
            ProjectGovernance(project_id="p1", tenant_id="t1"),
            tenant_id="t2", project_id="p1",
        )


def test_admin_requires_separate_audited_policy():
    with pytest.raises(PermissionError, match="ADMIN_ACCESS_REQUIRES_AUDITED_POLICY"):
        require_project_grant(
            actor({"*"}, roles=("admin",)),
            ProjectGovernance(project_id="p1", tenant_id="t1"),
            tenant_id="t1", project_id="p1",
        )

def test_wildcard_grants_do_not_prove_project_access():
    with pytest.raises(PermissionError, match="PROJECT_SCOPE_UNVERIFIED"):
        require_project_grant(
            actor({"*"}), ProjectGovernance(project_id="p1", tenant_id="t1"),
            tenant_id="t1", project_id="p1",
        )


@pytest.mark.parametrize("project_id,tenant_id", [
    (" p1", "t1"), ("p1 ", "t1"), ("p1", " t1"),
    ("p1", "t1 "), ("", "t1"), ("p1", ""),
])
def test_noncanonical_project_identity_denied(project_id, tenant_id):
    with pytest.raises(ValueError):
        ProjectGovernance(project_id=project_id, tenant_id=tenant_id)
