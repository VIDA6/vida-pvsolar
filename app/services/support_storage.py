"""SQLite storage for Vida-native support runtime."""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

from ..platform.crm import Ticket
from ..platform.support import (
    SupportAuditEvent,
    SupportInbox,
    SupportMessage,
    SupportTemplate,
)
from .sqlite_common import connect as _connect

_SCHEMA_VERSION = "1.0"
_MIGRATION_VERSION = 1


def initialize_store(db_path: str | Path) -> dict:
    sql_path = Path(__file__).resolve().parents[1] / "sql" / "support.sql"
    now = datetime.now(timezone.utc).isoformat()
    with _connect(db_path) as con:
        con.executescript(sql_path.read_text(encoding="utf-8"))
        con.execute(
            """INSERT INTO support_schema_version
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


def _canonical(model) -> tuple[str, dict]:
    payload = model.model_dump(mode="json")
    return (
        json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
        payload,
    )


def _hash(payload_json: str) -> str:
    return hashlib.sha256(payload_json.encode("utf-8")).hexdigest()


def _audit(
    con,
    *,
    ticket_id: str,
    action: str,
    actor_id: str,
    before_json: str | None,
    after_json: str,
    changed_fields: list[str],
) -> None:
    con.execute(
        """INSERT INTO support_audit_event (
            event_id,ticket_id,action,actor_id,occurred_at,before_hash,
            after_hash,changed_fields_json
        ) VALUES (?,?,?,?,?,?,?,?)""",
        (
            f"support-audit.{uuid.uuid4().hex}",
            ticket_id,
            action,
            actor_id,
            datetime.now(timezone.utc).isoformat(),
            _hash(before_json) if before_json is not None else None,
            _hash(after_json),
            json.dumps(changed_fields, ensure_ascii=False),
        ),
    )


def put_ticket(
    db_path: str | Path,
    ticket: Ticket,
    *,
    actor_id: str,
    action: str | None = None,
) -> Ticket:
    initialize_store(db_path)
    payload_json, payload = _canonical(ticket)
    now = datetime.now(timezone.utc).isoformat()
    with _connect(db_path) as con:
        row = con.execute(
            "SELECT payload_json,created_at FROM support_ticket WHERE ticket_id=?",
            (ticket.ticket_id,),
        ).fetchone()
        before = json.loads(row["payload_json"]) if row else None
        changed = sorted(
            key for key in set(before or {}) | set(payload)
            if (before or {}).get(key) != payload.get(key)
        )
        if row and not changed:
            return ticket
        con.execute(
            """INSERT INTO support_ticket (
                ticket_id,payload_json,subject_type,subject_id,status,priority,
                channel,assigned_to,created_at,updated_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(ticket_id) DO UPDATE SET
                payload_json=excluded.payload_json,
                subject_type=excluded.subject_type,
                subject_id=excluded.subject_id,
                status=excluded.status,
                priority=excluded.priority,
                channel=excluded.channel,
                assigned_to=excluded.assigned_to,
                updated_at=excluded.updated_at""",
            (
                ticket.ticket_id,
                payload_json,
                ticket.subject_type,
                ticket.subject_id,
                ticket.status,
                ticket.priority,
                ticket.channel,
                ticket.assigned_to,
                row["created_at"] if row else ticket.created_at.isoformat(),
                now,
            ),
        )
        before_json = (
            json.dumps(before, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            if before is not None else None
        )
        _audit(
            con,
            ticket_id=ticket.ticket_id,
            action=action or ("CREATE" if row is None else "UPDATE"),
            actor_id=actor_id,
            before_json=before_json,
            after_json=payload_json,
            changed_fields=changed,
        )
    return ticket


def get_ticket(db_path: str | Path, ticket_id: str) -> Ticket | None:
    path = Path(db_path)
    if not path.exists():
        return None
    with _connect(path) as con:
        row = con.execute(
            "SELECT payload_json FROM support_ticket WHERE ticket_id=?",
            (ticket_id,),
        ).fetchone()
    return Ticket.model_validate(json.loads(row["payload_json"])) if row else None


def list_tickets(
    db_path: str | Path,
    *,
    status: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> list[Ticket]:
    if limit < 1 or limit > 100 or offset < 0:
        raise ValueError("INVALID_SUPPORT_PAGINATION")
    path = Path(db_path)
    if not path.exists():
        return []
    where = ""
    params: list[object] = []
    if status:
        where = " WHERE status=?"
        params.append(status)
    with _connect(path) as con:
        rows = con.execute(
            """SELECT payload_json FROM support_ticket"""
            + where
            + " ORDER BY created_at DESC,ticket_id ASC LIMIT ? OFFSET ?",
            [*params, limit, offset],
        ).fetchall()
    return [Ticket.model_validate(json.loads(row["payload_json"])) for row in rows]


def add_message(
    db_path: str | Path,
    message: SupportMessage,
    *,
    actor_id: str,
) -> tuple[SupportMessage, bool]:
    initialize_store(db_path)
    payload_json, _ = _canonical(message)
    with _connect(db_path) as con:
        if con.execute(
            "SELECT 1 FROM support_ticket WHERE ticket_id=?",
            (message.ticket_id,),
        ).fetchone() is None:
            raise ValueError("SUPPORT_TICKET_NOT_FOUND")
        row = con.execute(
            "SELECT payload_json FROM support_message WHERE message_id=?",
            (message.message_id,),
        ).fetchone()
        if row:
            existing = SupportMessage.model_validate(json.loads(row["payload_json"]))
            if existing != message:
                raise ValueError("SUPPORT_MESSAGE_ID_CONFLICT")
            return existing, True
        con.execute(
            """INSERT INTO support_message
               (message_id,ticket_id,payload_json,created_at)
               VALUES (?,?,?,?)""",
            (
                message.message_id,
                message.ticket_id,
                payload_json,
                message.created_at.isoformat(),
            ),
        )
        _audit(
            con,
            ticket_id=message.ticket_id,
            action="MESSAGE_ADDED",
            actor_id=actor_id,
            before_json=None,
            after_json=payload_json,
            changed_fields=["message_id"],
        )
    return message, False


def list_messages(db_path: str | Path, ticket_id: str) -> list[SupportMessage]:
    path = Path(db_path)
    if not path.exists():
        return []
    with _connect(path) as con:
        rows = con.execute(
            """SELECT payload_json FROM support_message
               WHERE ticket_id=? ORDER BY created_at ASC,message_id ASC""",
            (ticket_id,),
        ).fetchall()
    return [SupportMessage.model_validate(json.loads(row["payload_json"])) for row in rows]


def put_inbox(db_path: str | Path, inbox: SupportInbox) -> SupportInbox:
    initialize_store(db_path)
    payload, _ = _canonical(inbox)
    with _connect(db_path) as con:
        con.execute(
            """INSERT INTO support_inbox(inbox_id,payload_json,updated_at)
               VALUES (?,?,?)
               ON CONFLICT(inbox_id) DO UPDATE SET
                 payload_json=excluded.payload_json,
                 updated_at=excluded.updated_at""",
            (inbox.inbox_id, payload, inbox.updated_at.isoformat()),
        )
    return inbox


def put_template(db_path: str | Path, template: SupportTemplate) -> SupportTemplate:
    initialize_store(db_path)
    payload, _ = _canonical(template)
    with _connect(db_path) as con:
        con.execute(
            """INSERT INTO support_template(template_id,payload_json,updated_at)
               VALUES (?,?,?)
               ON CONFLICT(template_id) DO UPDATE SET
                 payload_json=excluded.payload_json,
                 updated_at=excluded.updated_at""",
            (template.template_id, payload, template.updated_at.isoformat()),
        )
    return template


def list_audit_events(
    db_path: str | Path,
    ticket_id: str,
) -> list[SupportAuditEvent]:
    path = Path(db_path)
    if not path.exists():
        return []
    with _connect(path) as con:
        rows = con.execute(
            """SELECT * FROM support_audit_event
               WHERE ticket_id=?
               ORDER BY occurred_at ASC,event_id ASC""",
            (ticket_id,),
        ).fetchall()
    return [
        SupportAuditEvent(
            event_id=row["event_id"],
            ticket_id=row["ticket_id"],
            action=row["action"],
            actor_id=row["actor_id"],
            occurred_at=datetime.fromisoformat(row["occurred_at"]),
            before_hash=row["before_hash"],
            after_hash=row["after_hash"],
            changed_fields=json.loads(row["changed_fields_json"]),
        )
        for row in rows
    ]
