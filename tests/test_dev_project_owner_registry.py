import sqlite3
import uuid
import pytest
from app.services.dev_project_owner_registry import (
    Owner, RegistryDenied, initialize_dev_registry,
    register_dev_project, require_dev_owner,
)


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "isolated_owner_registry.sqlite3"
    initialize_dev_registry(path)
    initialize_dev_registry(path)
    return path


@pytest.mark.parametrize("kind", ["PERSON", "ORGANIZATION"])
def test_register_both_owner_types_and_read(db, kind):
    owner = Owner(kind, "owner-123", "https://issuer.example", "representative-1")
    uid = register_dev_project(
        db, tenant_uid="tenant-A", owner=owner,
        actor_issuer="https://issuer.example", actor_subject="trusted-writer",
        authorized_writer=True,
    )
    require_dev_owner(
        db, tenant_uid="tenant-A", project_uid=uid, owner_kind=kind,
        owner_id="owner-123", representative_issuer="https://issuer.example",
        representative_subject="representative-1",
    )
    with pytest.raises(RegistryDenied, match="OWNERSHIP_UNVERIFIED"):
        require_dev_owner(
            db, tenant_uid="tenant-B", project_uid=uid, owner_kind=kind,
            owner_id="owner-123", representative_issuer="https://issuer.example",
            representative_subject="representative-1",
        )


def test_unapproved_writer_cannot_register(db):
    with pytest.raises(RegistryDenied, match="REGISTRY_WRITER_NOT_VERIFIED"):
        register_dev_project(
            db, tenant_uid="t", owner=Owner("PERSON", "p", "issuer", "sub"),
            actor_issuer="issuer", actor_subject="writer",
        )


def test_duplicate_project_uid_rolls_back_without_audit(db):
    uid = str(uuid.uuid4())
    args = dict(tenant_uid="t", owner=Owner("PERSON", "p", "issuer", "sub"),
                actor_issuer="issuer", actor_subject="writer", authorized_writer=True,
                project_uid=uid)
    register_dev_project(db, **args)
    with pytest.raises(sqlite3.IntegrityError):
        register_dev_project(db, **{**args, "owner": Owner("PERSON", "other", "issuer", "sub")})
    with sqlite3.connect(db) as con:
        assert con.execute("SELECT count(*) FROM project_registry").fetchone()[0] == 1
        assert con.execute("SELECT count(*) FROM ownership_audit").fetchone()[0] == 1


@pytest.mark.parametrize("table", ["project_registry", "ownership_audit"])
@pytest.mark.parametrize("action", ["UPDATE", "DELETE"])
def test_immutable_sqlite_rows(db, table, action):
    register_dev_project(
        db, tenant_uid="t", owner=Owner("ORGANIZATION", "org", "issuer", "rep"),
        actor_issuer="issuer", actor_subject="writer", authorized_writer=True,
    )
    sql = f"DELETE FROM {table}" if action == "DELETE" else (
        f"UPDATE {table} SET " + ("tenant_uid='foreign'" if table == "project_registry" else "action='REGISTER'")
    )
    with sqlite3.connect(db) as con, pytest.raises(sqlite3.IntegrityError):
        con.execute(sql)


@pytest.mark.parametrize("owner", [
    Owner("UNKNOWN", "x", "issuer", "sub"),
    Owner("PERSON", " ", "issuer", "sub"),
    Owner("ORGANIZATION", "org", "", "sub"),
])
def test_invalid_owner_denied(db, owner):
    with pytest.raises(ValueError):
        register_dev_project(
            db, tenant_uid="t", owner=owner, actor_issuer="issuer",
            actor_subject="writer", authorized_writer=True,
        )
