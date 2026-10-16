from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.auth import Principal
from app.platform.asset_registry import AssetRegistrySnapshot
from app.platform.digital_twin import DigitalProjectTwin
from app.platform.lifecycle_records import ConstructionChangeRecord
from app.platform.requirement_traceability import RequirementTraceabilitySnapshot
from app.services import enterprise_security, project_delivery_storage


NOW = datetime(2026, 10, 5, 22, 0, tzinfo=timezone.utc)


def _principal(*resources: str, admin: bool = False) -> Principal:
    return Principal(
        subject="user.1",
        client_id="client.1",
        issuer="test",
        scopes=frozenset({"vida:read", "vida:engineering", "vida:write"}),
        roles=frozenset({"admin"} if admin else {"engineer"}),
        resources=frozenset(resources),
        auth_type="test",
    )


def _twin() -> DigitalProjectTwin:
    return DigitalProjectTwin(
        twin_id="digital-twin.1",
        tenant_id="tenant.a",
        project_id="project.1",
        site_id="site.1",
        activation_id="activation.1",
        revision=1,
        lifecycle_state="DESIGN",
        created_at=NOW,
        updated_at=NOW,
    )


def _registry() -> AssetRegistrySnapshot:
    return AssetRegistrySnapshot(
        registry_id="asset-registry.1",
        tenant_id="tenant.a",
        project_id="project.1",
        site_id="site.1",
        twin_id="digital-twin.1",
        revision=1,
        assets=[],
        created_at=NOW,
        updated_at=NOW,
    )


def _trace() -> RequirementTraceabilitySnapshot:
    return RequirementTraceabilitySnapshot(
        traceability_id="requirement-traceability.1",
        tenant_id="tenant.a",
        project_id="project.1",
        site_id="site.1",
        twin_id="digital-twin.1",
        revision=1,
        requirements=[],
        created_at=NOW,
        updated_at=NOW,
    )


def _change() -> ConstructionChangeRecord:
    return ConstructionChangeRecord(
        change_id="change.1",
        tenant_id="tenant.a",
        project_id="project.1",
        site_id="site.1",
        description="Controlled engineering change",
        from_revision_ids=["r1"],
        proposed_revision_ids=["r2"],
        reason="design update",
        affected_systems=["PV"],
        changed_artifact_ids=["module.model"],
        status="PROPOSED",
    )


@pytest.mark.parametrize("record", [_twin(), _registry(), _trace(), _change()])
def test_enterprise_record_requires_both_tenant_and_project_grants(record):
    allowed = _principal("tenant:tenant.a", "project:project.1")
    enterprise_security.authorize_enterprise_record(allowed, record=record)

    no_tenant = _principal("tenant:tenant.other", "project:project.1")
    with pytest.raises(PermissionError, match="TENANT_ACCESS_DENIED"):
        enterprise_security.authorize_enterprise_record(no_tenant, record=record)

    no_project = _principal("tenant:tenant.a", "project:project.other")
    with pytest.raises(PermissionError, match="PROJECT_ACCESS_DENIED"):
        enterprise_security.authorize_enterprise_record(no_project, record=record)


def test_enterprise_admin_resource_grant_uses_existing_principal_semantics():
    admin = _principal(admin=True)
    for record in (_twin(), _registry(), _trace(), _change()):
        enterprise_security.authorize_enterprise_record(admin, record=record)


def test_explicit_context_mismatch_helpers_fail_closed():
    enterprise_security.assert_same_tenant("tenant.a", "tenant.a")
    enterprise_security.assert_same_project("project.1", "project.1")

    with pytest.raises(PermissionError, match="TENANT_RESOURCE_MISMATCH"):
        enterprise_security.assert_same_tenant("tenant.a", "tenant.b")

    with pytest.raises(PermissionError, match="PROJECT_RESOURCE_MISMATCH"):
        enterprise_security.assert_same_project("project.1", "project.2")


def test_enterprise_persistence_reads_are_tenant_scoped_below_api(tmp_path):
    db = tmp_path / "delivery.sqlite3"

    twin = _twin()
    project_delivery_storage.save_twin_revision(
        db,
        twin,
        actor_id="engineer.1",
    )

    registry = _registry()
    project_delivery_storage.save_asset_registry_revision(
        db,
        registry,
        actor_id="engineer.1",
    )

    trace = _trace()
    project_delivery_storage.save_requirement_trace_revision(
        db,
        trace,
        actor_id="engineer.1",
    )

    change = _change()
    project_delivery_storage.save_construction_change_revision(
        db,
        change,
        revision=1,
        actor_id="engineer.1",
        occurred_at=NOW,
    )

    assert project_delivery_storage.get_twin_revision(
        db,
        tenant_id="tenant.b",
        project_id="project.1",
        twin_id=twin.twin_id,
        revision=1,
    ) is None

    assert project_delivery_storage.get_asset_registry_revision(
        db,
        tenant_id="tenant.b",
        project_id="project.1",
        registry_id=registry.registry_id,
        revision=1,
    ) is None

    assert project_delivery_storage.get_requirement_trace_revision(
        db,
        tenant_id="tenant.b",
        project_id="project.1",
        traceability_id=trace.traceability_id,
        revision=1,
    ) is None

    assert project_delivery_storage.get_construction_change_revision(
        db,
        tenant_id="tenant.b",
        project_id="project.1",
        change_id=change.change_id,
        revision=1,
    ) is None


def test_enterprise_record_without_context_is_denied():
    class MissingContext:
        tenant_id = None
        project_id = None

    with pytest.raises(PermissionError, match="TENANT_CONTEXT_REQUIRED"):
        enterprise_security.authorize_enterprise_record(
            _principal("tenant:*", "project:*"),
            record=MissingContext(),
        )
