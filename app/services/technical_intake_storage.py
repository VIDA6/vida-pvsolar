"""Revisioned SQLite storage for Technical Intake."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from ..platform.technical_intake import TechnicalIntake
from .sqlite_common import connect as _connect

_SCHEMA_VERSION = "1.0"
_MIGRATION_VERSION = 1


def initialize_store(db_path: str | Path) -> dict:
    sql_path = Path(__file__).resolve().parents[1] / "sql" / "technical_intake.sql"
    with _connect(db_path) as con:
        con.executescript(sql_path.read_text(encoding="utf-8"))
        con.execute(
            """INSERT INTO technical_intake_schema_version
               (singleton,schema_version,migration_version,updated_at)
               VALUES (1,?,?,?)
               ON CONFLICT(singleton) DO UPDATE SET
                 schema_version=excluded.schema_version,
                 migration_version=excluded.migration_version,
                 updated_at=excluded.updated_at""",
            (_SCHEMA_VERSION, _MIGRATION_VERSION, datetime.now(timezone.utc).isoformat()),
        )
    return {"state": "READY", "schema_version": _SCHEMA_VERSION, "migration_version": 1}


def _canonical(intake: TechnicalIntake) -> tuple[str, str]:
    data = intake.model_dump(mode="json")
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


def save_revision(db_path: str | Path, intake: TechnicalIntake) -> TechnicalIntake:
    initialize_store(db_path)
    payload, digest = _canonical(intake)
    with _connect(db_path) as con:
        row = con.execute(
            """SELECT payload_hash,payload_json FROM technical_intake_revision
               WHERE intake_id=? AND revision=?""",
            (intake.intake_id, intake.revision),
        ).fetchone()
        if row:
            if row["payload_hash"] != digest:
                raise ValueError("TECHNICAL_INTAKE_REVISION_CONFLICT")
            return TechnicalIntake.model_validate(json.loads(row["payload_json"]))
        con.execute(
            """INSERT INTO technical_intake_revision (
                intake_id,revision,project_id,source_request_id,readiness,
                payload_hash,payload_json,created_at
            ) VALUES (?,?,?,?,?,?,?,?)""",
            (
                intake.intake_id,
                intake.revision,
                intake.project_id,
                intake.source_request_id,
                intake.readiness,
                digest,
                payload,
                intake.created_at.isoformat(),
            ),
        )
    return intake


def get_latest(db_path: str | Path, intake_id: str) -> TechnicalIntake | None:
    path = Path(db_path)
    if not path.exists():
        return None
    with _connect(path) as con:
        row = con.execute(
            """SELECT payload_json FROM technical_intake_revision
               WHERE intake_id=? ORDER BY revision DESC LIMIT 1""",
            (intake_id,),
        ).fetchone()
    return TechnicalIntake.model_validate(json.loads(row["payload_json"])) if row else None


def list_revisions(db_path: str | Path, intake_id: str) -> list[TechnicalIntake]:
    path = Path(db_path)
    if not path.exists():
        return []
    with _connect(path) as con:
        rows = con.execute(
            """SELECT payload_json FROM technical_intake_revision
               WHERE intake_id=? ORDER BY revision ASC""",
            (intake_id,),
        ).fetchall()
    return [TechnicalIntake.model_validate(json.loads(row["payload_json"])) for row in rows]
