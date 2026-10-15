"""Immutable revision storage for review/proposal/project activation records."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from ..platform.commercial_lifecycle import (
    CommercialProposal,
    EngineeringReviewRecord,
    ProjectActivation,
)
from .sqlite_common import connect as _connect

_SCHEMA_VERSION = "1.0"
_MIGRATION_VERSION = 1
_MODELS = {
    "REVIEW": EngineeringReviewRecord,
    "PROPOSAL": CommercialProposal,
    "PROJECT_ACTIVATION": ProjectActivation,
}


def initialize_store(db_path: str | Path) -> dict:
    sql_path = Path(__file__).resolve().parents[1] / "sql" / "commercial_lifecycle.sql"
    with _connect(db_path) as con:
        con.executescript(sql_path.read_text(encoding="utf-8"))
        con.execute(
            """INSERT INTO commercial_lifecycle_schema_version
               (singleton,schema_version,migration_version,updated_at)
               VALUES (1,?,?,?)
               ON CONFLICT(singleton) DO UPDATE SET
                 schema_version=excluded.schema_version,
                 migration_version=excluded.migration_version,
                 updated_at=excluded.updated_at""",
            (_SCHEMA_VERSION, _MIGRATION_VERSION, datetime.now(timezone.utc).isoformat()),
        )
    return {"state": "READY", "schema_version": _SCHEMA_VERSION, "migration_version": 1}


def _identity(record_type: str, value):
    if record_type == "REVIEW":
        return value.review_id
    if record_type == "PROPOSAL":
        return value.proposal_id
    if record_type == "PROJECT_ACTIVATION":
        return value.activation_id
    raise ValueError("UNKNOWN_COMMERCIAL_RECORD_TYPE")


def save_revision(db_path: str | Path, record_type: str, value):
    model = _MODELS.get(record_type)
    if model is None or not isinstance(value, model):
        raise ValueError("INVALID_COMMERCIAL_RECORD")
    initialize_store(db_path)
    data = value.model_dump(mode="json")
    payload = json.dumps(
        data,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    semantic = dict(data)
    for key in (
        "created_at", "updated_at", "issued_at", "decision_at", "activated_at"
    ):
        semantic.pop(key, None)
    semantic_json = json.dumps(
        semantic,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    digest = hashlib.sha256(semantic_json.encode("utf-8")).hexdigest()
    record_id = _identity(record_type, value)
    status = getattr(value, "state", None) or getattr(value, "status")
    with _connect(db_path) as con:
        row = con.execute(
            """SELECT payload_hash,payload_json FROM commercial_lifecycle_revision
               WHERE record_type=? AND record_id=? AND revision=?""",
            (record_type, record_id, value.revision),
        ).fetchone()
        if row:
            if row["payload_hash"] != digest:
                raise ValueError("COMMERCIAL_LIFECYCLE_REVISION_CONFLICT")
            return model.model_validate(json.loads(row["payload_json"]))
        con.execute(
            """INSERT INTO commercial_lifecycle_revision (
                record_type,record_id,revision,project_id,status,payload_hash,
                payload_json,created_at,updated_at
            ) VALUES (?,?,?,?,?,?,?,?,?)""",
            (
                record_type, record_id, value.revision, value.project_id,
                status, digest, payload, value.created_at.isoformat(),
                value.updated_at.isoformat(),
            ),
        )
    return value


def list_revisions(db_path: str | Path, record_type: str, record_id: str):
    model = _MODELS.get(record_type)
    if model is None:
        raise ValueError("UNKNOWN_COMMERCIAL_RECORD_TYPE")
    path = Path(db_path)
    if not path.exists():
        return []
    with _connect(path) as con:
        rows = con.execute(
            """SELECT payload_json FROM commercial_lifecycle_revision
               WHERE record_type=? AND record_id=? ORDER BY revision ASC""",
            (record_type, record_id),
        ).fetchall()
    return [model.model_validate(json.loads(row["payload_json"])) for row in rows]
