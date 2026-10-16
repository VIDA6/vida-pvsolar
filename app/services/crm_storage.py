"""SQLite persistence for the Vida-native CRM core."""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import TypeVar

from ..platform.crm import (
    CRMAuditEvent,
    CRMActivity,
    CRMCustomField,
    CRMOwnership,
    CRMTask,
    Company,
    Customer,
    FollowUp,
    Lead,
    Opportunity,
    ProjectReference,
)
from ..platform.models import Model
from .sqlite_common import connect as _connect

_SCHEMA_VERSION = "1.0"
_MIGRATION_VERSION = 1

_RECORD_MODELS = {
    "LEAD": Lead,
    "CUSTOMER": Customer,
    "COMPANY": Company,
    "OPPORTUNITY": Opportunity,
    "PROJECT": ProjectReference,
    "FOLLOW_UP": FollowUp,
    "ACTIVITY": CRMActivity,
    "TASK": CRMTask,
    "CUSTOM_FIELD": CRMCustomField,
    "OWNERSHIP": CRMOwnership,
}

T = TypeVar("T", bound=Model)


def initialize_store(db_path: str | Path) -> dict:
    sql_path = Path(__file__).resolve().parents[1] / "sql" / "crm.sql"
    now = datetime.now(timezone.utc).isoformat()
    with _connect(db_path) as con:
        con.executescript(sql_path.read_text(encoding="utf-8"))
        con.execute(
            """INSERT INTO crm_schema_version
               (singleton,schema_version,migration_version,updated_at)
               VALUES (1,?,?,?)
               ON CONFLICT(singleton) DO UPDATE SET
                 schema_version=excluded.schema_version,
                 migration_version=excluded.migration_version,
                 updated_at=excluded.updated_at""",
            (_SCHEMA_VERSION, _MIGRATION_VERSION, now),
        )
    return {
        "state": "READY",
        "schema_version": _SCHEMA_VERSION,
        "migration_version": _MIGRATION_VERSION,
    }


def _canonical_payload(record: Model) -> tuple[str, dict]:
    payload = record.model_dump(mode="json")
    return (
        json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ),
        payload,
    )


def _payload_hash(payload_json: str) -> str:
    return hashlib.sha256(payload_json.encode("utf-8")).hexdigest()


def _record_id(record_type: str, record: Model) -> str:
    field = {
        "LEAD": "lead_id",
        "CUSTOMER": "customer_id",
        "COMPANY": "company_id",
        "OPPORTUNITY": "opportunity_id",
        "PROJECT": "project_id",
        "FOLLOW_UP": "follow_up_id",
        "ACTIVITY": "activity_id",
        "TASK": "task_id",
    }.get(record_type)
    if field:
        return str(getattr(record, field))
    if record_type == "CUSTOM_FIELD":
        return f"{record.subject_type}:{record.subject_id}:{record.field_key}"
    if record_type == "OWNERSHIP":
        return f"{record.subject_type}:{record.subject_id}"
    raise ValueError("UNKNOWN_CRM_RECORD_TYPE")


def _changed_fields(before: dict | None, after: dict) -> list[str]:
    if before is None:
        return sorted(after)
    return sorted(
        key for key in set(before) | set(after)
        if before.get(key) != after.get(key)
    )


def put_record(
    db_path: str | Path,
    record_type: str,
    record: Model,
    *,
    actor_id: str,
) -> Model:
    if record_type not in _RECORD_MODELS:
        raise ValueError("UNKNOWN_CRM_RECORD_TYPE")
    initialize_store(db_path)
    record_id = _record_id(record_type, record)
    payload_json, payload = _canonical_payload(record)
    now = datetime.now(timezone.utc).isoformat()

    with _connect(db_path) as con:
        row = con.execute(
            """SELECT payload_json, created_at FROM crm_record
               WHERE record_type=? AND record_id=?""",
            (record_type, record_id),
        ).fetchone()
        before = json.loads(row["payload_json"]) if row else None
        before_json = (
            json.dumps(before, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            if before is not None else None
        )
        changed = _changed_fields(before, payload)
        if row and not changed:
            return record

        con.execute(
            """INSERT INTO crm_record (
                record_type,record_id,payload_json,status,source,
                subject_type,subject_id,correlation_id,customer_id,company_id,
                project_id,study_id,created_at,updated_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(record_type,record_id) DO UPDATE SET
                payload_json=excluded.payload_json,
                status=excluded.status,
                source=excluded.source,
                subject_type=excluded.subject_type,
                subject_id=excluded.subject_id,
                correlation_id=excluded.correlation_id,
                customer_id=excluded.customer_id,
                company_id=excluded.company_id,
                project_id=excluded.project_id,
                study_id=excluded.study_id,
                updated_at=excluded.updated_at""",
            (
                record_type,
                record_id,
                payload_json,
                payload.get("status"),
                payload.get("source"),
                payload.get("subject_type"),
                payload.get("subject_id"),
                payload.get("correlation_id"),
                payload.get("customer_id"),
                payload.get("company_id"),
                payload.get("project_id"),
                payload.get("study_id"),
                row["created_at"] if row else now,
                now,
            ),
        )

        event = CRMAuditEvent(
            event_id=f"audit.{uuid.uuid4().hex}",
            subject_type=(
                record_type if record_type in {
                    "LEAD", "CUSTOMER", "COMPANY", "OPPORTUNITY", "PROJECT"
                } else payload.get("subject_type", "PROJECT")
            ),
            subject_id=(
                record_id if record_type in {
                    "LEAD", "CUSTOMER", "COMPANY", "OPPORTUNITY", "PROJECT"
                } else str(payload.get("subject_id"))
            ),
            action="CREATE" if row is None else "UPDATE",
            actor_id=actor_id,
            occurred_at=datetime.now(timezone.utc),
            before_hash=_payload_hash(before_json) if before_json is not None else None,
            after_hash=_payload_hash(payload_json),
            changed_fields=changed,
        )
        con.execute(
            """INSERT INTO crm_audit_event (
                event_id,subject_type,subject_id,action,actor_id,occurred_at,
                before_hash,after_hash,changed_fields_json
            ) VALUES (?,?,?,?,?,?,?,?,?)""",
            (
                event.event_id,
                event.subject_type,
                event.subject_id,
                event.action,
                event.actor_id,
                event.occurred_at.isoformat(),
                event.before_hash,
                event.after_hash,
                json.dumps(event.changed_fields, ensure_ascii=False),
            ),
        )
    return record


def get_record(
    db_path: str | Path,
    record_type: str,
    record_id: str,
):
    model = _RECORD_MODELS.get(record_type)
    if model is None:
        raise ValueError("UNKNOWN_CRM_RECORD_TYPE")
    path = Path(db_path)
    if not path.exists():
        return None
    with _connect(path) as con:
        row = con.execute(
            """SELECT payload_json FROM crm_record
               WHERE record_type=? AND record_id=?""",
            (record_type, record_id),
        ).fetchone()
    return model.model_validate(json.loads(row["payload_json"])) if row else None


def list_records(
    db_path: str | Path,
    record_type: str,
    *,
    status: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> list[Model]:
    model = _RECORD_MODELS.get(record_type)
    if model is None:
        raise ValueError("UNKNOWN_CRM_RECORD_TYPE")
    if limit < 1 or limit > 100 or offset < 0:
        raise ValueError("INVALID_CRM_PAGINATION")
    path = Path(db_path)
    if not path.exists():
        return []
    where = "record_type=?"
    params: list[object] = [record_type]
    if status is not None:
        where += " AND status=?"
        params.append(status)
    with _connect(path) as con:
        rows = con.execute(
            f"""SELECT payload_json FROM crm_record WHERE {where}
                ORDER BY created_at DESC, record_id ASC LIMIT ? OFFSET ?""",
            [*params, limit, offset],
        ).fetchall()
    return [model.model_validate(json.loads(row["payload_json"])) for row in rows]


def get_external_link(
    db_path: str | Path,
    source: str,
    source_request_id: str,
) -> str | None:
    path = Path(db_path)
    if not path.exists():
        return None
    with _connect(path) as con:
        row = con.execute(
            """SELECT lead_id FROM crm_external_link
               WHERE source=? AND source_request_id=?""",
            (source, source_request_id),
        ).fetchone()
    return str(row["lead_id"]) if row else None


def save_external_link(
    db_path: str | Path,
    *,
    source: str,
    source_request_id: str,
    integration_request_id: str,
    lead_id: str,
) -> None:
    initialize_store(db_path)
    with _connect(db_path) as con:
        con.execute(
            """INSERT INTO crm_external_link (
                source,source_request_id,integration_request_id,lead_id,created_at
            ) VALUES (?,?,?,?,?)""",
            (
                source,
                source_request_id,
                integration_request_id,
                lead_id,
                datetime.now(timezone.utc).isoformat(),
            ),
        )


def list_audit_events(
    db_path: str | Path,
    subject_type: str,
    subject_id: str,
) -> list[CRMAuditEvent]:
    path = Path(db_path)
    if not path.exists():
        return []
    with _connect(path) as con:
        rows = con.execute(
            """SELECT * FROM crm_audit_event
               WHERE subject_type=? AND subject_id=?
               ORDER BY occurred_at ASC, event_id ASC""",
            (subject_type, subject_id),
        ).fetchall()
    return [
        CRMAuditEvent(
            event_id=row["event_id"],
            subject_type=row["subject_type"],
            subject_id=row["subject_id"],
            action=row["action"],
            actor_id=row["actor_id"],
            occurred_at=datetime.fromisoformat(row["occurred_at"]),
            before_hash=row["before_hash"],
            after_hash=row["after_hash"],
            changed_fields=json.loads(row["changed_fields_json"]),
        )
        for row in rows
    ]
