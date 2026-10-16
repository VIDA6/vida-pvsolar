"""Tenant-scoped idempotent storage for external provider snapshots.

This store persists only sanitized mapped snapshots. Provider credentials and
Authorization headers are never accepted by this API and therefore cannot be
stored accidentally.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from ..platform.integration_providers import ProviderMappedRecord


_SCHEMA = """
CREATE TABLE IF NOT EXISTS provider_import_snapshots (
    tenant_id TEXT NOT NULL,
    provider TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    external_id TEXT NOT NULL,
    canonical_kind TEXT NOT NULL,
    canonical_id TEXT NOT NULL,
    raw_payload_hash TEXT NOT NULL,
    mapped_json TEXT NOT NULL,
    first_seen_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    PRIMARY KEY (tenant_id, provider, resource_type, external_id)
);
"""


def _connect(db_path: str | Path) -> sqlite3.Connection:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(path))
    connection.row_factory = sqlite3.Row
    connection.executescript(_SCHEMA)
    return connection


def import_record(
    db_path: str | Path,
    *,
    tenant_id: str,
    record: ProviderMappedRecord,
) -> dict:
    tenant = (tenant_id or "").strip()
    if not tenant:
        raise ValueError("TENANT_ID_REQUIRED")
    now = datetime.now(timezone.utc).isoformat()
    payload = record.model_dump(mode="json")
    encoded = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    with _connect(db_path) as conn:
        existing = conn.execute(
            """
            SELECT raw_payload_hash, canonical_id, first_seen_at
            FROM provider_import_snapshots
            WHERE tenant_id=? AND provider=? AND resource_type=? AND external_id=?
            """,
            (
                tenant,
                record.identity.provider,
                record.identity.resource_type,
                record.identity.external_id,
            ),
        ).fetchone()
        idempotent = bool(
            existing is not None
            and existing["raw_payload_hash"] == record.raw_payload_hash
            and existing["canonical_id"] == record.canonical_id
        )
        first_seen = existing["first_seen_at"] if existing is not None else now
        conn.execute(
            """
            INSERT INTO provider_import_snapshots (
                tenant_id, provider, resource_type, external_id,
                canonical_kind, canonical_id, raw_payload_hash, mapped_json,
                first_seen_at, last_seen_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(tenant_id, provider, resource_type, external_id)
            DO UPDATE SET
                canonical_kind=excluded.canonical_kind,
                canonical_id=excluded.canonical_id,
                raw_payload_hash=excluded.raw_payload_hash,
                mapped_json=excluded.mapped_json,
                last_seen_at=excluded.last_seen_at
            """,
            (
                tenant,
                record.identity.provider,
                record.identity.resource_type,
                record.identity.external_id,
                record.canonical_kind,
                record.canonical_id,
                record.raw_payload_hash,
                encoded,
                first_seen,
                now,
            ),
        )
    return {
        "tenant_id": tenant,
        "provider": record.identity.provider,
        "resource_type": record.identity.resource_type,
        "external_id": record.identity.external_id,
        "canonical_id": record.canonical_id,
        "idempotent_replay": idempotent,
    }


def get_record(
    db_path: str | Path,
    *,
    tenant_id: str,
    provider: str,
    resource_type: str,
    external_id: str,
) -> ProviderMappedRecord | None:
    tenant = (tenant_id or "").strip()
    if not tenant:
        raise ValueError("TENANT_ID_REQUIRED")
    with _connect(db_path) as conn:
        row = conn.execute(
            """
            SELECT mapped_json
            FROM provider_import_snapshots
            WHERE tenant_id=? AND provider=? AND resource_type=? AND external_id=?
            """,
            (tenant, provider, resource_type, external_id),
        ).fetchone()
    if row is None:
        return None
    return ProviderMappedRecord.model_validate(json.loads(row["mapped_json"]))
