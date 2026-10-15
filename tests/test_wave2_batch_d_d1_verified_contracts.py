"""D1 independent contract probes grounded in the 2026-10-10 source review.

Approval: VIDA-W2-BD-ADR-APPROVAL-2026-10-09 (user asserted).
Test-only, synthetic SQLite databases under pytest tmp_path; NO production writes.

This file is an ADDITIONAL D1 verification suite, NOT a claim that the original
51-case acceptance suite has been fully hardened. It intentionally fails RED
on absent approved storage/schema features. It does not invent an A01 owner
authority or a Project Memory discovery API: both remain unbound contracts.
"""
from __future__ import annotations

import hashlib
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pytest

APPROVAL = "VIDA-W2-BD-ADR-APPROVAL-2026-10-09"


def _principal(*, tenant: str = "tenant-A", project: str = "project-1",
               tenant_grant: bool = True, project_grant: bool = True):
    """Use the ACTUAL seven-field app.auth.Principal contract."""
    from app.auth import Principal

    resources = set()
    if tenant_grant:
        resources.add(f"tenant:{tenant}")
    if project_grant:
        resources.add(f"project:{project}")
    return Principal(
        subject="d1-synthetic-user",
        client_id="d1-synthetic-client",
        issuer="d1-local-fixture",
        scopes=frozenset(),
        roles=frozenset(),
        resources=frozenset(resources),
        auth_type="d1-test",
    )


def _manifest(*, project_id="project-1", study_id="study-1", revision=1,
              assumptions=None):
    """Build a real ISSUED manifest, not a production-owned test factory."""
    from app.platform.reproducibility import StudyManifest

    now = datetime(2026, 10, 9, 12, 0, tzinfo=timezone.utc)
    return StudyManifest(
        study_id=study_id,
        project_id=project_id,
        revision=revision,
        lifecycle_state="ISSUED",
        study_type="d1-synthetic-pv",
        study_fidelity="contract-test",
        created_at=now,
        executed_at=now,
        validation_status="PASS",
        assumptions=list(assumptions or []),
    )


def _snapshot(*, project_id="project-1", study_id="study-1", revision=1,
              assumptions=None):
    from app.platform.reproducibility import freeze_study_manifest

    return freeze_study_manifest(
        _manifest(project_id=project_id, study_id=study_id,
                  revision=revision, assumptions=assumptions),
        snapshot_at=datetime(2026, 10, 9, 12, 1, tzinfo=timezone.utc),
    )


def _db(tmp_path: Path, kind: str) -> Path:
    return tmp_path / f"d1_{kind}_synthetic.sqlite3"


def _table_exists(db: Path, name: str) -> bool:
    with sqlite3.connect(db) as con:
        return con.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone() is not None


def _require_snapshot_table(db: Path) -> None:
    assert _table_exists(db, "study_manifest_snapshot"), (
        "EXPECTED_RED_A05: existing Study Orchestrator store does not yet "
        "contain approved additive study_manifest_snapshot table"
    )


def _insert_snapshot_row(db: Path, *, project_id="project-1", revision=1,
                         assumptions=None) -> None:
    """Seed test-owned SQLite directly ONLY for DB constraint/trigger tests.

    This is not a replacement for testing the authorized repository save path.
    """
    snapshot = _snapshot(project_id=project_id, revision=revision,
                         assumptions=assumptions)
    # Independent SHA-256 over the canonical serialized manifest.
    expected = hashlib.sha256(snapshot.payload_json.encode("utf-8")).hexdigest()
    assert expected == snapshot.payload_hash
    with sqlite3.connect(db) as con:
        con.execute(
            """INSERT INTO study_manifest_snapshot
               (tenant_id,project_id,study_id,revision,payload_json,
                payload_hash,snapshot_at,schema_version)
               VALUES (?,?,?,?,?,?,?,?)""",
            ("tenant-A", project_id, snapshot.study_id, snapshot.revision,
             snapshot.payload_json, expected, snapshot.snapshot_at.isoformat(),
             snapshot.schema_version),
        )


# A01/A03: permission checks are concrete and testable now. Owner attestation
# requires a separately selected canonical authority; grants are NOT proof.
@pytest.mark.parametrize("tenant_grant,project_grant,allowed", [
    (True, True, True),
    (False, True, False),
    (True, False, False),
    (False, False, False),
])
def test_existing_tenant_and_project_permission_gates(
    tenant_grant, project_grant, allowed
):
    from app.services.enterprise_security import authorize_enterprise_resource

    principal = _principal(tenant_grant=tenant_grant,
                           project_grant=project_grant)
    if allowed:
        assert authorize_enterprise_resource(
            principal, tenant_id="tenant-A", project_id="project-1"
        ) is None
    else:
        with pytest.raises(PermissionError):
            authorize_enterprise_resource(
                principal, tenant_id="tenant-A", project_id="project-1"
            )


def test_grants_do_not_supply_owner_attestation():
    """The Principal model carries grants, not canonical owner proof."""
    principal = _principal()
    assert principal.has_resource("tenant", "tenant-A")
    assert principal.has_resource("project", "project-1")
    assert not hasattr(principal, "proof_id")
    assert not hasattr(principal, "proof_revision")


# A06/A07: independent model-level checks; not evidence of persistence.
def test_issued_manifest_freeze_has_independently_verifiable_sha256():
    snapshot = _snapshot()
    assert snapshot.study_id == "study-1"
    assert snapshot.revision == 1
    assert hashlib.sha256(snapshot.payload_json.encode("utf-8")).hexdigest() == snapshot.payload_hash


def test_snapshot_model_is_frozen():
    snapshot = _snapshot()
    with pytest.raises(Exception):
        snapshot.study_id = "forged-study"


@pytest.mark.parametrize("corruption", ["invalid_json", "wrong_sha256", "wrong_study_id"])
def test_snapshot_model_rejects_corruption(corruption):
    from app.platform.reproducibility import StudyManifestSnapshot

    snapshot = _snapshot()
    data = snapshot.model_dump(mode="python")
    if corruption == "invalid_json":
        data["payload_json"] = "{invalid-json"
    elif corruption == "wrong_sha256":
        data["payload_hash"] = "0" * 64
    else:
        data["study_id"] = "forged-study"
    with pytest.raises(ValueError):
        StudyManifestSnapshot.model_validate(data)


def test_projectless_manifest_can_exist_but_requires_storage_level_rejection():
    """Model allows None; A06's rejection MUST be enforced on scoped save."""
    snapshot = _snapshot(project_id=None)
    from app.platform.reproducibility import StudyManifest

    assert StudyManifest.from_json(snapshot.payload_json).project_id is None


# A05/A07: storage-specific RED gates against the approved existing store.
def test_study_store_has_additive_snapshot_table(tmp_path):
    from app.services import study_orchestrator_storage as store

    db = _db(tmp_path, "study")
    store.initialize_store(db)
    _require_snapshot_table(db)
    with sqlite3.connect(db) as con:
        columns = {row[1] for row in con.execute(
            "PRAGMA table_info(study_manifest_snapshot)"
        )}
    assert {
        "tenant_id", "project_id", "study_id", "revision", "payload_json",
        "payload_hash", "snapshot_at", "schema_version"
    } <= columns


def test_snapshot_sql_primary_key_is_project_study_revision(tmp_path):
    """A06: project identity participates in the actual SQLite primary key."""
    from app.services import study_orchestrator_storage as store

    db = _db(tmp_path, "study")
    store.initialize_store(db)
    _require_snapshot_table(db)
    with sqlite3.connect(db) as con:
        columns = con.execute("PRAGMA table_info(study_manifest_snapshot)").fetchall()
    pk = [r[1] for r in sorted(columns, key=lambda r: r[5]) if r[5] > 0]
    assert pk == ["project_id", "study_id", "revision"]


def test_snapshot_sql_rejects_projectless_rows(tmp_path):
    """A06: a projectless snapshot cannot be persisted even by direct SQLite."""
    from app.services import study_orchestrator_storage as store

    db = _db(tmp_path, "study")
    store.initialize_store(db)
    _require_snapshot_table(db)
    snap = _snapshot(project_id=None)
    with sqlite3.connect(db) as con:
        with pytest.raises(sqlite3.IntegrityError):
            con.execute(
                """INSERT INTO study_manifest_snapshot
                   (tenant_id,project_id,study_id,revision,payload_json,
                    payload_hash,snapshot_at,schema_version)
                   VALUES (?,?,?,?,?,?,?,?)""",
                ("tenant-A", None, snap.study_id, snap.revision, snap.payload_json,
                 snap.payload_hash, snap.snapshot_at.isoformat(), snap.schema_version),
            )


def test_snapshot_primary_key_rejects_changed_identity(tmp_path):
    from app.services import study_orchestrator_storage as store

    db = _db(tmp_path, "study")
    store.initialize_store(db)
    _require_snapshot_table(db)
    _insert_snapshot_row(db)
    with pytest.raises(sqlite3.IntegrityError):
        _insert_snapshot_row(db, assumptions=["changed payload with same identity"])
    with sqlite3.connect(db) as con:
        count = con.execute(
            "SELECT COUNT(*) FROM study_manifest_snapshot WHERE project_id=? "
            "AND study_id=? AND revision=?", ("project-1", "study-1", 1)
        ).fetchone()[0]
    assert count == 1


@pytest.mark.parametrize("operation", ["UPDATE", "DELETE"])
def test_snapshot_direct_mutation_rejected_by_sqlite(tmp_path, operation):
    """A07/SEC17: requires direct-writer triggers under the approved trust boundary."""
    from app.services import study_orchestrator_storage as store

    db = _db(tmp_path, "study")
    store.initialize_store(db)
    _require_snapshot_table(db)
    _insert_snapshot_row(db)
    with sqlite3.connect(db) as con:
        if operation == "UPDATE":
            statement = ("UPDATE study_manifest_snapshot SET payload_hash=? "
                         "WHERE project_id=? AND study_id=? AND revision=?")
            args = ("0" * 64, "project-1", "study-1", 1)
        else:
            statement = ("DELETE FROM study_manifest_snapshot "
                         "WHERE project_id=? AND study_id=? AND revision=?")
            args = ("project-1", "study-1", 1)
        with pytest.raises(sqlite3.DatabaseError):
            con.execute(statement, args)
    with sqlite3.connect(db) as con:
        row = con.execute(
            "SELECT payload_hash FROM study_manifest_snapshot "
            "WHERE project_id=? AND study_id=? AND revision=?",
            ("project-1", "study-1", 1),
        ).fetchone()
    assert row is not None
    assert row[0] == _snapshot().payload_hash


# A10: real SQLite migration checks, no production-owned `.passed` helpers.
@pytest.mark.parametrize("kind", ["study", "project"])
def test_store_initialization_idempotent_and_preserves_version(kind, tmp_path):
    if kind == "study":
        from app.services import study_orchestrator_storage as store
        table = "study_orchestrator_schema_version"
    else:
        from app.services import project_delivery_storage as store
        table = "project_delivery_schema_version"
    db = _db(tmp_path, kind)
    store.initialize_store(db)
    with sqlite3.connect(db) as con:
        before = con.execute(
            f"SELECT schema_version,migration_version FROM {table} WHERE singleton=1"
        ).fetchone()
    store.initialize_store(db)
    with sqlite3.connect(db) as con:
        after = con.execute(
            f"SELECT schema_version,migration_version FROM {table} WHERE singleton=1"
        ).fetchone()
        n = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    assert before == after
    assert n == 1


def test_study_migration_preserves_existing_revision_rows(tmp_path):
    from app.services import study_orchestrator_storage as store

    db = _db(tmp_path, "study")
    store.initialize_store(db)
    with sqlite3.connect(db) as con:
        con.execute(
            """INSERT INTO study_orchestration_revision
               (orchestration_id,revision,project_id,intake_id,assessment_id,
                state,payload_hash,payload_json,created_at,updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?)""",
            ("d1-orchestration", 1, "project-1", "intake-1", "assessment-1",
             "ISSUED", "a" * 64, '{"d1":"synthetic"}',
             "2026-10-09T12:00:00+00:00", "2026-10-09T12:00:00+00:00"),
        )
        before = con.execute(
            "SELECT * FROM study_orchestration_revision WHERE orchestration_id=?",
            ("d1-orchestration",),
        ).fetchone()
    store.initialize_store(db)
    with sqlite3.connect(db) as con:
        after = con.execute(
            "SELECT * FROM study_orchestration_revision WHERE orchestration_id=?",
            ("d1-orchestration",),
        ).fetchone()
    assert before == after


def test_existing_study_store_must_not_downgrade_newer_schema(tmp_path):
    """Preserved original independent D1 RED regression, on temporary SQLite."""
    from app.services import study_orchestrator_storage

    db = _db(tmp_path, "study")
    study_orchestrator_storage.initialize_store(db)
    with sqlite3.connect(db) as con:
        con.execute(
            "UPDATE study_orchestrator_schema_version SET "
            "migration_version=999, schema_version='future' WHERE singleton=1"
        )
    try:
        study_orchestrator_storage.initialize_store(db)
    except (RuntimeError, ValueError):
        return
    with sqlite3.connect(db) as con:
        row = con.execute(
            "SELECT migration_version FROM study_orchestrator_schema_version "
            "WHERE singleton=1"
        ).fetchone()
    assert row[0] == 999, "RED: initialize_store silently downgraded future schema version"


def test_existing_project_store_must_not_downgrade_newer_schema(tmp_path):
    """Preserved original independent D1 RED regression, on temporary SQLite."""
    from app.services import project_delivery_storage

    db = _db(tmp_path, "project")
    project_delivery_storage.initialize_store(db)
    with sqlite3.connect(db) as con:
        con.execute(
            "UPDATE project_delivery_schema_version SET "
            "migration_version=999, schema_version='future' WHERE singleton=1"
        )
    try:
        project_delivery_storage.initialize_store(db)
    except (RuntimeError, ValueError):
        return
    with sqlite3.connect(db) as con:
        row = con.execute(
            "SELECT migration_version FROM project_delivery_schema_version "
            "WHERE singleton=1"
        ).fetchone()
    assert row[0] == 999, "RED: initialize_store silently downgraded future schema version"


# D1 LIVE SOURCE AUDIT EXTENSION 2026-10-10
# Independent assertions against existing application interfaces only.
# These tests cannot certify absent ownership or Project Memory APIs.
from types import SimpleNamespace

@pytest.mark.parametrize("tenant,project,tenant_grant,project_grant", [
    ("foreign-tenant-B","foreign-project-B",False,False),
    ("foreign-tenant-B","foreign-project-B",False,True),
    ("foreign-tenant-B","foreign-project-B",True,False),
])
def test_d1_denial_does_not_disclose_requested_ids(tenant,project,tenant_grant,project_grant):
    from app.services.enterprise_security import authorize_enterprise_resource
    principal = _principal(tenant=tenant,project=project,
                           tenant_grant=tenant_grant,project_grant=project_grant)
    with pytest.raises(PermissionError) as error:
        authorize_enterprise_resource(principal,tenant_id=tenant,project_id=project)
    msg=str(error.value)
    assert msg in {"TENANT_ACCESS_DENIED","PROJECT_ACCESS_DENIED"}
    assert tenant not in msg and project not in msg

@pytest.mark.parametrize("tenant_id,project_id,expected", [
    (None,"project-1","TENANT_CONTEXT_REQUIRED"),
    ("tenant-A",None,"PROJECT_CONTEXT_REQUIRED"),
    ("tenant-A","project-2","PROJECT_ACCESS_DENIED"),
    ("tenant-B","project-1","TENANT_ACCESS_DENIED"),
])
def test_d1_record_authorization_denies_missing_or_foreign_scope(tenant_id,project_id,expected):
    from app.services.enterprise_security import authorize_enterprise_record
    record=SimpleNamespace(tenant_id=tenant_id,project_id=project_id)
    with pytest.raises(PermissionError) as error:
        authorize_enterprise_record(_principal(),record=record)
    assert str(error.value)==expected
    assert "tenant-B" not in str(error.value)
    assert "project-2" not in str(error.value)

@pytest.mark.parametrize("kind",["tenant","project"])
def test_d1_mismatching_explicit_scope_is_denied(kind):
    from app.services.enterprise_security import assert_same_tenant, assert_same_project
    fn=assert_same_tenant if kind=="tenant" else assert_same_project
    with pytest.raises(PermissionError) as error:
        fn("expected-synthetic","foreign-synthetic")
    assert "foreign-synthetic" not in str(error.value)

def test_d1_admin_grants_are_not_owner_proof():
    from app.auth import Principal,ROLE_ADMIN
    principal=Principal(subject="d1-admin",client_id="d1-client",issuer="d1-fixture",
                        scopes=frozenset(),roles=frozenset({ROLE_ADMIN}),
                        resources=frozenset(),auth_type="synthetic")
    assert principal.has_resource("tenant","tenant-A")
    assert principal.has_resource("project","project-1")
    assert not hasattr(principal,"proof_id")
    assert not hasattr(principal,"proof_revision")

def test_d1_snapshot_model_roundtrip_and_sha_tamper_detection():
    from app.platform.reproducibility import StudyManifestSnapshot
    snap=_snapshot(assumptions=["D1 synthetic assertion"])
    loaded=StudyManifestSnapshot.model_validate(snap.model_dump(mode="json"))
    assert loaded==snap
    assert hashlib.sha256(loaded.payload_json.encode("utf-8")).hexdigest()==loaded.payload_hash
    corrupted=loaded.model_dump(mode="python")
    corrupted["payload_hash"]="0"*64
    with pytest.raises(ValueError):
        StudyManifestSnapshot.model_validate(corrupted)

@pytest.mark.parametrize("kind",["study","project"])
def test_d1_reinitialize_does_not_delete_unrelated_table(tmp_path,kind):
    if kind=="study":
        from app.services import study_orchestrator_storage as storage
    else:
        from app.services import project_delivery_storage as storage
    db=_db(tmp_path,kind)
    storage.initialize_store(db)
    with sqlite3.connect(db) as con:
        con.execute("CREATE TABLE d1_sentinel (id TEXT PRIMARY KEY, note TEXT)")
        con.execute("INSERT INTO d1_sentinel VALUES (?,?)",("only-row","synthetic"))
    storage.initialize_store(db)
    with sqlite3.connect(db) as con:
        rows=con.execute("SELECT id,note FROM d1_sentinel").fetchall()
    assert rows==[("only-row","synthetic")]

def test_d1_manifest_distinct_payloads_produce_distinct_hashes():
    a=_snapshot(assumptions=["assumption-A"])
    b=_snapshot(assumptions=["assumption-B"])
    assert a.payload_json!=b.payload_json
    assert a.payload_hash!=b.payload_hash
    for snap in (a,b):
        assert snap.payload_hash==hashlib.sha256(snap.payload_json.encode("utf-8")).hexdigest()
