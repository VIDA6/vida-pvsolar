"""Revisioned persistence for Study Orchestration snapshots."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from ..platform.study_orchestrator import StudyOrchestration
from ..platform.reproducibility import StudyManifest, StudyManifestSnapshot
from .sqlite_common import connect as _connect

_SCHEMA_VERSION = "1.0"
_MIGRATION_VERSION = 1


def initialize_store(db_path: str | Path) -> dict:
    """Initialize the store with an atomic, version-guarded migration."""
    sql_path = Path(__file__).resolve().parents[1] / "sql" / "study_orchestrator.sql"
    con = _connect(db_path)
    try:
        version_table_exists = con.execute(
            "SELECT 1 FROM sqlite_master "
            "WHERE type='table' AND name='study_orchestrator_schema_version'"
        ).fetchone() is not None

        existing = None
        if version_table_exists:
            existing = con.execute(
                "SELECT migration_version FROM study_orchestrator_schema_version "
                "WHERE singleton=1"
            ).fetchone()

        if existing is not None and existing["migration_version"] > _MIGRATION_VERSION:
            raise RuntimeError("SCHEMA_VERSION_NEWER_THAN_APPLICATION")

        script = (
            "BEGIN IMMEDIATE;\n"
            + sql_path.read_text(encoding="utf-8")
            + "\n"
        )
        try:
            con.executescript(script)
            if existing is None or existing["migration_version"] < _MIGRATION_VERSION:
                con.execute(
                    """INSERT INTO study_orchestrator_schema_version
                       (singleton,schema_version,migration_version,updated_at)
                       VALUES (1,?,?,?)
                       ON CONFLICT(singleton) DO UPDATE SET
                         schema_version=excluded.schema_version,
                         migration_version=excluded.migration_version,
                         updated_at=excluded.updated_at""",
                    (_SCHEMA_VERSION, _MIGRATION_VERSION, datetime.now(timezone.utc).isoformat()),
                )
            con.commit()
        except BaseException:
            con.rollback()
            raise
    finally:
        con.close()

    return {"state": "READY", "schema_version": _SCHEMA_VERSION, "migration_version": _MIGRATION_VERSION}


def _canonical(value: StudyOrchestration) -> tuple[str, str]:
    data = value.model_dump(mode="json")
    payload = json.dumps(
        data,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    semantic = dict(data)
    semantic.pop("created_at", None)
    semantic.pop("updated_at", None)
    semantic_json = json.dumps(
        semantic,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return payload, hashlib.sha256(semantic_json.encode("utf-8")).hexdigest()


def save_revision(
    db_path: str | Path,
    orchestration: StudyOrchestration,
) -> StudyOrchestration:
    initialize_store(db_path)
    payload, digest = _canonical(orchestration)
    with _connect(db_path) as con:
        row = con.execute(
            """SELECT payload_hash,payload_json FROM study_orchestration_revision
               WHERE orchestration_id=? AND revision=?""",
            (orchestration.orchestration_id, orchestration.revision),
        ).fetchone()
        if row:
            if row["payload_hash"] != digest:
                raise ValueError("STUDY_ORCHESTRATION_REVISION_CONFLICT")
            return StudyOrchestration.model_validate(json.loads(row["payload_json"]))
        con.execute(
            """INSERT INTO study_orchestration_revision (
                orchestration_id,revision,project_id,intake_id,assessment_id,
                state,payload_hash,payload_json,created_at,updated_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (
                orchestration.orchestration_id,
                orchestration.revision,
                orchestration.project_id,
                orchestration.intake_id,
                orchestration.assessment_id,
                orchestration.state,
                digest,
                payload,
                orchestration.created_at.isoformat(),
                orchestration.updated_at.isoformat(),
            ),
        )
    return orchestration


def get_latest(
    db_path: str | Path,
    orchestration_id: str,
) -> StudyOrchestration | None:
    path = Path(db_path)
    if not path.exists():
        return None
    with _connect(path) as con:
        row = con.execute(
            """SELECT payload_json FROM study_orchestration_revision
               WHERE orchestration_id=? ORDER BY revision DESC LIMIT 1""",
            (orchestration_id,),
        ).fetchone()
    return StudyOrchestration.model_validate(json.loads(row["payload_json"])) if row else None


def list_revisions(
    db_path: str | Path,
    orchestration_id: str,
) -> list[StudyOrchestration]:
    path = Path(db_path)
    if not path.exists():
        return []
    with _connect(path) as con:
        rows = con.execute(
            """SELECT payload_json FROM study_orchestration_revision
               WHERE orchestration_id=? ORDER BY revision ASC""",
            (orchestration_id,),
        ).fetchall()
    return [
        StudyOrchestration.model_validate(json.loads(row["payload_json"]))
        for row in rows
    ]


# Snapshot repository: callers must authorize tenant/project access before invoking.
def save_manifest_snapshot(db_path: str | Path, tenant_id: str,
                           project_id: str, snapshot: StudyManifestSnapshot) -> StudyManifestSnapshot:
    if not tenant_id or not tenant_id.strip() or not project_id or not project_id.strip():
        raise ValueError("SNAPSHOT_SCOPE_REQUIRED")

    manifest = StudyManifest.from_json(snapshot.payload_json)
    if manifest.project_id != project_id:
        raise ValueError("SNAPSHOT_PROJECT_MISMATCH")

    initialize_store(db_path)
    con = _connect(db_path)
    existing_snapshot = None

    try:
        row = con.execute(
            "SELECT * FROM study_manifest_snapshot "
            "WHERE project_id=? AND study_id=? AND revision=?",
            (project_id, snapshot.study_id, snapshot.revision),
        ).fetchone()

        if row is not None:
            if (
                row["tenant_id"] != tenant_id
                or row["payload_json"] != snapshot.payload_json
                or row["payload_hash"] != snapshot.payload_hash
            ):
                raise ValueError("MANIFEST_SNAPSHOT_REVISION_CONFLICT")

            existing_snapshot = StudyManifestSnapshot.model_validate({
                "study_id": row["study_id"],
                "revision": row["revision"],
                "payload_json": row["payload_json"],
                "payload_hash": row["payload_hash"],
                "snapshot_at": row["snapshot_at"],
                "schema_version": row["schema_version"],
                "supersedes": StudyManifest.from_json(
                    row["payload_json"]
                ).supersedes,
            })
        else:
            con.execute(
                "INSERT INTO study_manifest_snapshot "
                "(tenant_id,project_id,study_id,revision,payload_json,"
                "payload_hash,snapshot_at,schema_version) "
                "VALUES (?,?,?,?,?,?,?,?)",
                (
                    tenant_id, project_id, snapshot.study_id, snapshot.revision,
                    snapshot.payload_json, snapshot.payload_hash,
                    snapshot.snapshot_at.isoformat(), snapshot.schema_version,
                ),
            )
            con.commit()
    except BaseException:
        con.rollback()
        raise
    finally:
        con.close()

    if existing_snapshot is not None:
        return existing_snapshot
    return snapshot


def get_manifest_snapshot(db_path: str | Path, tenant_id: str, project_id: str,
                          study_id: str, revision: int) -> StudyManifestSnapshot | None:
    if not all((tenant_id, project_id, study_id)):
        raise ValueError("SNAPSHOT_SCOPE_REQUIRED")
    if not Path(db_path).exists():
        return None
    con = _connect(db_path)
    try:
        row = con.execute(
            "SELECT * FROM study_manifest_snapshot WHERE tenant_id=? AND project_id=? "
            "AND study_id=? AND revision=?",
            (tenant_id, project_id, study_id, revision),
        ).fetchone()
    finally:
        con.close()
    if row is None:
        return None
    snapshot = StudyManifestSnapshot.model_validate({
        "study_id": row["study_id"], "revision": row["revision"],
        "payload_json": row["payload_json"], "payload_hash": row["payload_hash"],
        "snapshot_at": row["snapshot_at"], "schema_version": row["schema_version"],
        "supersedes": StudyManifest.from_json(row["payload_json"]).supersedes,
    })
    if StudyManifest.from_json(snapshot.payload_json).project_id != project_id:
        raise ValueError("SNAPSHOT_PROJECT_MISMATCH")
    return snapshot


def list_manifest_snapshot_refs(db_path: str | Path, tenant_id: str,
                                project_id: str, study_id: str) -> list[tuple[str, str, int]]:
    if not all((tenant_id, project_id, study_id)):
        raise ValueError("SNAPSHOT_SCOPE_REQUIRED")
    if not Path(db_path).exists():
        return []
    con = _connect(db_path)
    try:
        rows = con.execute(
            "SELECT project_id,study_id,revision FROM study_manifest_snapshot "
            "WHERE tenant_id=? AND project_id=? AND study_id=? ORDER BY revision ASC",
            (tenant_id, project_id, study_id),
        ).fetchall()
    finally:
        con.close()
    return [(row["project_id"], row["study_id"], row["revision"]) for row in rows]
