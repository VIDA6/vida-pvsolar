"""VIDA W2 Original Batch D: source-grounded D1 acceptance checks.

This replaces a MISSING working-tree path with a compact independently assertive
subset. The historically reported 51-case scaffold is NOT claimed to be fully
covered here. Unbound canonical owner, historical attestation and Project Memory
interfaces are recorded as UNRESOLVED_CONTRACT in D1 reports, not faked in pytest.
All data and SQLite paths (where used) are synthetic; no production mutation.
Approval: VIDA-W2-BD-ADR-APPROVAL-2026-10-09 (user asserted).
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest


def _principal(*, tenant_grant=True, project_grant=True, tenant="tenant-A", project="project-1"):
    from app.auth import Principal
    grants = set()
    if tenant_grant:
        grants.add(f"tenant:{tenant}")
    if project_grant:
        grants.add(f"project:{project}")
    return Principal(
        subject="d1-synthetic",client_id="d1-synthetic",
        issuer="d1-synthetic",scopes=frozenset(),roles=frozenset(),
        resources=frozenset(grants),auth_type="d1-fixture",
    )


@pytest.mark.parametrize("tenant_grant,project_grant,allowed",[
    (False,False,False),(True,False,False),
    (False,True,False),(True,True,True),
])
def test_d1_existing_two_grant_boundary(tenant_grant,project_grant,allowed):
    from app.services.enterprise_security import authorize_enterprise_resource
    principal=_principal(tenant_grant=tenant_grant,project_grant=project_grant)
    if allowed:
        assert authorize_enterprise_resource(
            principal,tenant_id="tenant-A",project_id="project-1") is None
    else:
        with pytest.raises(PermissionError):
            authorize_enterprise_resource(
                principal,tenant_id="tenant-A",project_id="project-1")


@pytest.mark.parametrize("tenant_id,project_id,code",[
    (None,"project-1","TENANT_CONTEXT_REQUIRED"),
    ("tenant-A",None,"PROJECT_CONTEXT_REQUIRED"),
    ("tenant-B","project-1","TENANT_ACCESS_DENIED"),
    ("tenant-A","project-B","PROJECT_ACCESS_DENIED"),
])
def test_d1_record_scope_rejects_missing_or_forged_context(tenant_id,project_id,code):
    from app.services.enterprise_security import authorize_enterprise_record
    with pytest.raises(PermissionError) as error:
        authorize_enterprise_record(
            _principal(),
            record=SimpleNamespace(tenant_id=tenant_id,project_id=project_id),
        )
    assert str(error.value)==code
    assert "tenant-B" not in str(error.value)
    assert "project-B" not in str(error.value)


@pytest.mark.parametrize("scope",["tenant","project"])
def test_d1_forged_scope_rejected_before_disclosure(scope):
    from app.services.enterprise_security import assert_same_tenant, assert_same_project
    check=assert_same_tenant if scope=="tenant" else assert_same_project
    with pytest.raises(PermissionError) as error:
        check("allowed-id","private-foreign-id")
    assert "private-foreign-id" not in str(error.value)


def test_d1_grants_are_not_attested_project_ownership():
    principal=_principal()
    assert principal.has_resource("tenant","tenant-A")
    assert principal.has_resource("project","project-1")
    assert not hasattr(principal,"proof_id")
    assert not hasattr(principal,"proof_revision")
    # Deliberately NOT an acceptance claim for the unbound owner resolver.


def test_d1_actual_snapshot_model_rejects_forged_sha256():
    from app.platform.reproducibility import (
        StudyManifest, StudyManifestSnapshot, freeze_study_manifest,
    )
    now=datetime(2026,10,9,tzinfo=timezone.utc)
    manifest=StudyManifest(
        study_id="study-1",project_id="project-1",revision=1,
        lifecycle_state="ISSUED",study_type="d1-synthetic-pv",
        study_fidelity="contract-test",created_at=now,executed_at=now,
        validation_status="PASS",assumptions=["D1 synthetic"],
    )
    snapshot=freeze_study_manifest(manifest,snapshot_at=now)
    assert hashlib.sha256(snapshot.payload_json.encode("utf-8")).hexdigest()==snapshot.payload_hash
    corrupted=snapshot.model_dump(mode="python")
    corrupted["payload_hash"]="0"*64
    with pytest.raises(ValueError):
        StudyManifestSnapshot.model_validate(corrupted)


def test_d1_approved_snapshot_repository_surface_missing_is_single_red_root():
    """D0.4 §4 names intended save/get/list operations in existing Study store.

    Their absence is ONE unmet A05 implementation boundary, NOT separate proof
    that save, read, pagination, or tenant isolation behavior is defective.
    """
    from app.services import study_orchestrator_storage as store
    required=("save_manifest_snapshot","get_manifest_snapshot","list_manifest_snapshot_refs")
    missing=[name for name in required if not callable(getattr(store,name,None))]
    assert not missing, (
        "VALID_RED_A05: approved Study Orchestrator snapshot repository "
        f"surface absent: {missing}"
    )


def test_d1_no_legacy_study_history_is_fabricated(tmp_path):
    """This only verifies an existing empty-store read; NOT Project Memory coverage."""
    from app.services import study_orchestrator_storage as store
    db=tmp_path/"d1_existing_study_synthetic.sqlite3"
    store.initialize_store(db)
    assert store.list_revisions(db,"nonexistent-orchestration")==[]
    assert store.get_latest(db,"nonexistent-orchestration") is None
