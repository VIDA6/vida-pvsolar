"""Development-only, standalone canonical ownership registry.

Never connect this module to production without issuer policy and DBA approval.
No legacy data is read or migrated.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


class RegistryDenied(PermissionError):
    pass


def _identity(value: str) -> str:
    if not isinstance(value, str) or not value or value != value.strip() or len(value) > 256:
        raise ValueError("INVALID_REGISTRY_IDENTITY")
    return value


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class Owner:
    kind: str
    owner_id: str
    representative_issuer: str
    representative_subject: str

    def validate(self) -> None:
        if self.kind not in ("PERSON", "ORGANIZATION"):
            raise ValueError("INVALID_OWNER_KIND")
        for value in (self.owner_id, self.representative_issuer, self.representative_subject):
            _identity(value)


def _connect(path: str | Path) -> sqlite3.Connection:
    con = sqlite3.connect(str(path), timeout=15, isolation_level=None)
    con.execute("PRAGMA foreign_keys=ON")
    con.execute("PRAGMA busy_timeout=15000")
    return con


def initialize_dev_registry(path: str | Path) -> None:
    """Create an isolated development database. Caller chooses the path."""
    con = _connect(path)
    try:
        con.executescript("""
        BEGIN IMMEDIATE;
        CREATE TABLE IF NOT EXISTS project_registry (
          project_uid TEXT PRIMARY KEY,
          tenant_uid TEXT NOT NULL,
          owner_kind TEXT NOT NULL CHECK(owner_kind IN ('PERSON','ORGANIZATION')),
          owner_id TEXT NOT NULL,
          representative_issuer TEXT NOT NULL,
          representative_subject TEXT NOT NULL,
          created_at TEXT NOT NULL,
          registration_event_id TEXT NOT NULL UNIQUE
        );
        CREATE TABLE IF NOT EXISTS ownership_audit (
          event_id TEXT PRIMARY KEY,
          project_uid TEXT NOT NULL REFERENCES project_registry(project_uid),
          action TEXT NOT NULL CHECK(action='REGISTER'),
          actor_issuer TEXT NOT NULL,
          actor_subject TEXT NOT NULL,
          recorded_at TEXT NOT NULL,
          event_digest TEXT NOT NULL
        );
        CREATE TRIGGER IF NOT EXISTS project_registry_no_update
        BEFORE UPDATE ON project_registry BEGIN SELECT RAISE(ABORT,'REGISTRY_IMMUTABLE'); END;
        CREATE TRIGGER IF NOT EXISTS project_registry_no_delete
        BEFORE DELETE ON project_registry BEGIN SELECT RAISE(ABORT,'REGISTRY_IMMUTABLE'); END;
        CREATE TRIGGER IF NOT EXISTS ownership_audit_no_update
        BEFORE UPDATE ON ownership_audit BEGIN SELECT RAISE(ABORT,'AUDIT_IMMUTABLE'); END;
        CREATE TRIGGER IF NOT EXISTS ownership_audit_no_delete
        BEFORE DELETE ON ownership_audit BEGIN SELECT RAISE(ABORT,'AUDIT_IMMUTABLE'); END;
        COMMIT;
        """)
    finally:
        con.close()


def register_dev_project(
    path: str | Path, *, tenant_uid: str, owner: Owner,
    actor_issuer: str, actor_subject: str, authorized_writer: bool = False,
    project_uid: str | None = None, registration_event_id: str | None = None,
) -> str:
    """Explicitly authorized test writer; boolean is NOT a production trust proof."""
    if not authorized_writer:
        raise RegistryDenied("REGISTRY_WRITER_NOT_VERIFIED")
    _identity(tenant_uid)
    _identity(actor_issuer)
    _identity(actor_subject)
    owner.validate()
    uid = project_uid or str(uuid.uuid4())
    event = registration_event_id or str(uuid.uuid4())
    # UUID syntax prevents untrusted identifiers from being used as a free-form alias.
    uid = str(uuid.UUID(uid))
    event = str(uuid.UUID(event))
    timestamp = _now()
    canonical = json.dumps(
        [uid, tenant_uid, owner.kind, owner.owner_id,
         owner.representative_issuer, owner.representative_subject,
         actor_issuer, actor_subject, event, timestamp],
        ensure_ascii=False, separators=(",", ":"),
    )
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    con = _connect(path)
    try:
        con.execute("BEGIN IMMEDIATE")
        try:
            con.execute(
                """INSERT INTO project_registry VALUES (?,?,?,?,?,?,?,?)""",
                (uid, tenant_uid, owner.kind, owner.owner_id,
                 owner.representative_issuer, owner.representative_subject,
                 timestamp, event),
            )
            con.execute(
                """INSERT INTO ownership_audit VALUES (?,?,?,?,?,?,?)""",
                (event, uid, "REGISTER", actor_issuer, actor_subject, timestamp, digest),
            )
            con.commit()
        except BaseException:
            con.rollback()
            raise
    finally:
        con.close()
    return uid


def require_dev_owner(
    path: str | Path, *, tenant_uid: str, project_uid: str,
    owner_kind: str, owner_id: str, representative_issuer: str,
    representative_subject: str,
) -> None:
    """Fail closed; intentionally does not replace real grant checks."""
    for item in (tenant_uid, project_uid, owner_kind, owner_id,
                 representative_issuer, representative_subject):
        _identity(item)
    con = _connect(path)
    try:
        row = con.execute(
            """SELECT 1 FROM project_registry WHERE project_uid=? AND tenant_uid=?
               AND owner_kind=? AND owner_id=? AND representative_issuer=?
               AND representative_subject=?""",
            (project_uid, tenant_uid, owner_kind, owner_id,
             representative_issuer, representative_subject),
        ).fetchone()
    finally:
        con.close()
    if row is None:
        raise RegistryDenied("OWNERSHIP_UNVERIFIED")
