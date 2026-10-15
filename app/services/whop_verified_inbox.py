"""Durable, fail-closed inbox for signature-verified Whop webhook deliveries.

Recording a delivery NEVER grants premium access. Reconciliation must be
implemented separately against the authoritative Whop membership API.
"""
from __future__ import annotations

import hashlib
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


class WhopInboxRejected(ValueError):
    pass


def record_verified_delivery(path: str | Path, *, event_id: str, event_type: str,
                             raw_body: bytes) -> str:
    if not event_id or len(event_id) > 256 or not event_type or len(event_type) > 256:
        raise WhopInboxRejected("INVALID_EVENT_METADATA")
    if not raw_body or len(raw_body) > 1024 * 1024:
        raise WhopInboxRejected("INVALID_EVENT_BODY")
    digest = hashlib.sha256(raw_body).hexdigest()
    with sqlite3.connect(path, timeout=10, isolation_level=None) as db:
        db.execute("PRAGMA busy_timeout=10000")
        db.execute("""CREATE TABLE IF NOT EXISTS whop_verified_delivery (
            event_id TEXT PRIMARY KEY,
            event_type TEXT NOT NULL,
            body_sha256 TEXT NOT NULL,
            raw_body BLOB NOT NULL,
            state TEXT NOT NULL DEFAULT 'pending_reconciliation',
            received_at TEXT NOT NULL
        )""")
        db.execute("BEGIN IMMEDIATE")
        try:
            existing = db.execute(
                "SELECT event_type,body_sha256 FROM whop_verified_delivery WHERE event_id=?",
                (event_id,),
            ).fetchone()
            if existing:
                if existing != (event_type, digest):
                    raise WhopInboxRejected("EVENT_ID_CONFLICT")
                db.execute("COMMIT")
                return "duplicate"
            db.execute(
                "INSERT INTO whop_verified_delivery "
                "(event_id,event_type,body_sha256,raw_body,received_at) VALUES (?,?,?,?,?)",
                (event_id,event_type,digest,raw_body,datetime.now(timezone.utc).isoformat()),
            )
            db.execute("COMMIT")
            return "recorded"
        except Exception:
            db.execute("ROLLBACK")
            raise
