"""SQLite inbox/project-draft storage for external integrations."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from ..platform.integrations import (
    IncomingRequest,
    IntegrationInboxPage,
    ProjectIntakeDraft,
)
from .sqlite_common import connect as _connect

_SCHEMA_VERSION = "1.0"
_MIGRATION_VERSION = 1


def initialize_store(db_path: str | Path) -> dict:
    sql_path = Path(__file__).resolve().parents[1] / "sql" / "integrations.sql"
    schema = sql_path.read_text(encoding="utf-8")
    now = datetime.now(timezone.utc).isoformat()
    with _connect(db_path) as con:
        con.executescript(schema)
        con.execute(
            """INSERT INTO integration_schema_version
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


def _row_to_request(row: sqlite3.Row) -> IncomingRequest:
    payload = json.loads(row["canonical_payload_json"])
    return IncomingRequest(
        request_id=row["request_id"],
        source=row["source"],
        **payload,
        status=row["status"],
        engineering_readiness=row["engineering_readiness"],
        blockers=json.loads(row["blockers_json"]),
        received_at=datetime.fromisoformat(row["received_at"]),
        raw_payload_hash=row["raw_payload_hash"],
        payload_hash=row["payload_hash"],
        project_id=row["project_id"],
    )


def get_by_source_request(
    db_path: str | Path, source: str, source_request_id: str
) -> IncomingRequest | None:
    path = Path(db_path)
    if not path.exists():
        return None
    with _connect(path) as con:
        row = con.execute(
            """SELECT * FROM integration_request
               WHERE source=? AND source_request_id=?""",
            (source, source_request_id),
        ).fetchone()
    return _row_to_request(row) if row else None


def get_request(db_path: str | Path, request_id: str) -> IncomingRequest | None:
    path = Path(db_path)
    if not path.exists():
        return None
    with _connect(path) as con:
        row = con.execute(
            "SELECT * FROM integration_request WHERE request_id=?",
            (request_id,),
        ).fetchone()
    return _row_to_request(row) if row else None
def insert_request(
    db_path: str | Path,
    request: IncomingRequest,
    canonical_payload_json: str,
) -> None:
    initialize_store(db_path)
    now = datetime.now(timezone.utc).isoformat()
    with _connect(db_path) as con:
        con.execute(
            """INSERT INTO integration_request (
                request_id,source,source_request_id,correlation_id,status,
                engineering_readiness,blockers_json,received_at,
                raw_payload_hash,payload_hash,canonical_payload_json,
                project_id,converted_at,created_at,updated_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                request.request_id, request.source, request.source_request_id,
                request.correlation_id, request.status,
                request.engineering_readiness,
                json.dumps(request.blockers, ensure_ascii=False),
                request.received_at.isoformat(), request.raw_payload_hash,
                request.payload_hash, canonical_payload_json,
                request.project_id, None, now, now,
            ),
        )


def list_requests(
    db_path: str | Path,
    *,
    source: str | None = None,
    status: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> IntegrationInboxPage:
    if limit < 1 or limit > 100 or offset < 0:
        raise ValueError("Invalid inbox pagination")
    path = Path(db_path)
    if not path.exists():
        return IntegrationInboxPage(
            items=[], total=0, limit=limit, offset=offset, has_more=False
        )
    clauses: list[str] = []
    params: list[object] = []
    if source:
        clauses.append("source=?")
        params.append(source)
    if status:
        clauses.append("status=?")
        params.append(status)
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    with _connect(path) as con:
        total = con.execute(
            "SELECT COUNT(*) FROM integration_request" + where, params
        ).fetchone()[0]
        rows = con.execute(
            """SELECT * FROM integration_request"""
            + where
            + " ORDER BY received_at DESC, request_id ASC LIMIT ? OFFSET ?",
            [*params, limit, offset],
        ).fetchall()
    items = [_row_to_request(row) for row in rows]
    return IntegrationInboxPage(
        items=items,
        total=total,
        limit=limit,
        offset=offset,
        has_more=offset + len(items) < total,
    )
def get_project_draft(
    db_path: str | Path, request_id: str
) -> ProjectIntakeDraft | None:
    path = Path(db_path)
    if not path.exists():
        return None
    with _connect(path) as con:
        row = con.execute(
            """SELECT draft_json FROM integration_project_draft
               WHERE request_id=?""",
            (request_id,),
        ).fetchone()
    return (
        ProjectIntakeDraft.model_validate(json.loads(row["draft_json"]))
        if row else None
    )


def save_project_draft(
    db_path: str | Path, draft: ProjectIntakeDraft
) -> ProjectIntakeDraft:
    initialize_store(db_path)
    now = datetime.now(timezone.utc).isoformat()
    payload = json.dumps(
        draft.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    with _connect(db_path) as con:
        existing = con.execute(
            """SELECT draft_json FROM integration_project_draft
               WHERE request_id=?""",
            (draft.request_id,),
        ).fetchone()
        if existing:
            return ProjectIntakeDraft.model_validate(
                json.loads(existing["draft_json"])
            )
        con.execute(
            """INSERT INTO integration_project_draft (
                project_id,request_id,source,revision,draft_json,
                created_at,updated_at
            ) VALUES (?,?,?,?,?,?,?)""",
            (
                draft.project_id, draft.request_id, draft.source,
                draft.revision, payload, now, now,
            ),
        )
        con.execute(
            """UPDATE integration_request
               SET status='CONVERTED', project_id=?, converted_at=?,
                   updated_at=?
               WHERE request_id=?""",
            (draft.project_id, now, now, draft.request_id),
        )
    return draft


def postgres_backend():
    """Return the real opt-in PostgreSQL gateway; does not switch SQLite APIs.

    Use only after selecting the PostgreSQL backend in an isolated test
    environment. Full domain API parity is tracked separately.
    """
    from .engineering_postgres_repository import EngineeringRepository

    return EngineeringRepository("integrations")
