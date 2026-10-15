"""Immutable Data Sufficiency assessment storage."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from ..platform.data_sufficiency import DataSufficiencyAssessment
from .sqlite_common import connect as _connect

_SCHEMA_VERSION = "1.0"
_MIGRATION_VERSION = 1


def initialize_store(db_path: str | Path) -> dict:
    sql_path = Path(__file__).resolve().parents[1] / "sql" / "data_sufficiency.sql"
    with _connect(db_path) as con:
        con.executescript(sql_path.read_text(encoding="utf-8"))
        con.execute(
            """INSERT INTO data_sufficiency_schema_version
               (singleton,schema_version,migration_version,updated_at)
               VALUES (1,?,?,?)
               ON CONFLICT(singleton) DO UPDATE SET
                 schema_version=excluded.schema_version,
                 migration_version=excluded.migration_version,
                 updated_at=excluded.updated_at""",
            (_SCHEMA_VERSION, _MIGRATION_VERSION, datetime.now(timezone.utc).isoformat()),
        )
    return {"state": "READY", "schema_version": _SCHEMA_VERSION, "migration_version": 1}


def _canonical(assessment: DataSufficiencyAssessment) -> tuple[str, str]:
    data = assessment.model_dump(mode="json")
    payload = json.dumps(
        data,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    semantic = dict(data)
    semantic.pop("created_at", None)
    semantic_json = json.dumps(
        semantic,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return payload, hashlib.sha256(semantic_json.encode("utf-8")).hexdigest()


def save(
    db_path: str | Path,
    assessment: DataSufficiencyAssessment,
) -> DataSufficiencyAssessment:
    initialize_store(db_path)
    payload, digest = _canonical(assessment)
    with _connect(db_path) as con:
        row = con.execute(
            """SELECT payload_hash,payload_json FROM data_sufficiency_assessment
               WHERE assessment_id=?""",
            (assessment.assessment_id,),
        ).fetchone()
        if row:
            if row["payload_hash"] != digest:
                raise ValueError("DATA_SUFFICIENCY_ASSESSMENT_CONFLICT")
            return DataSufficiencyAssessment.model_validate(
                json.loads(row["payload_json"])
            )
        con.execute(
            """INSERT INTO data_sufficiency_assessment (
                assessment_id,intake_id,intake_revision,readiness,
                requirement_set_hash,payload_json,payload_hash,created_at
            ) VALUES (?,?,?,?,?,?,?,?)""",
            (
                assessment.assessment_id,
                assessment.intake_id,
                assessment.intake_revision,
                assessment.readiness,
                assessment.requirement_set_hash,
                payload,
                digest,
                assessment.created_at.isoformat(),
            ),
        )
    return assessment


def get(
    db_path: str | Path,
    assessment_id: str,
) -> DataSufficiencyAssessment | None:
    path = Path(db_path)
    if not path.exists():
        return None
    with _connect(path) as con:
        row = con.execute(
            """SELECT payload_json FROM data_sufficiency_assessment
               WHERE assessment_id=?""",
            (assessment_id,),
        ).fetchone()
    return (
        DataSufficiencyAssessment.model_validate(json.loads(row["payload_json"]))
        if row else None
    )
