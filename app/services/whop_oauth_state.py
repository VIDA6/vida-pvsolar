"""One-time OAuth callback state store. This does NOT authenticate a Whop user."""
from __future__ import annotations
import hashlib
import secrets
import sqlite3
import time
from pathlib import Path

class OAuthStateRejected(ValueError):
    pass

def issue_state(path: str | Path, *, issuer: str, subject: str, ttl: int = 300) -> str:
    if not issuer or not subject or not 0 < ttl <= 600:
        raise OAuthStateRejected("INVALID_PRINCIPAL")
    state = secrets.token_urlsafe(32)
    digest = hashlib.sha256(state.encode()).hexdigest()
    with sqlite3.connect(path, timeout=10) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS whop_oauth_state (
            state_sha256 TEXT PRIMARY KEY, issuer TEXT NOT NULL,
            subject TEXT NOT NULL, expires_at INTEGER NOT NULL
        )""")
        db.execute("INSERT INTO whop_oauth_state VALUES (?,?,?,?)",
                   (digest, issuer, subject, int(time.time()) + ttl))
    return state

def consume_state(path: str | Path, *, state: str, issuer: str, subject: str) -> None:
    if not state or not issuer or not subject:
        raise OAuthStateRejected("INVALID_STATE")
    digest = hashlib.sha256(state.encode()).hexdigest()
    with sqlite3.connect(path, timeout=10, isolation_level=None) as db:
        db.execute("BEGIN IMMEDIATE")
        try:
            row = db.execute(
                "SELECT issuer,subject,expires_at FROM whop_oauth_state WHERE state_sha256=?",
                (digest,),
            ).fetchone()
            # Valid states are consumed atomically; rejected states cannot authorize.
            db.execute("DELETE FROM whop_oauth_state WHERE state_sha256=?", (digest,))
            accepted = bool(row and row[0] == issuer and row[1] == subject and row[2] > int(time.time()))
            db.execute("COMMIT")
            if not accepted:
                raise OAuthStateRejected("STATE_REJECTED")
        except Exception:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
