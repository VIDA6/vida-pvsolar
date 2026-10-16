"""One-time browser-bound PKCE transaction store for VIDA -> Whop account linking.

No premium access is issued by this module. For production, the database must
be persistent and shared by all app instances.
"""
from __future__ import annotations

import os
import hashlib
import secrets
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path

from .whop_oauth_client import generate_pkce_verifier


class OAuthFlowRejected(ValueError):
    pass


@dataclass(frozen=True)
class PendingOAuthFlow:
    state: str
    browser_binding: str
    code_verifier: str
    nonce: str


@dataclass(frozen=True)
class ConsumedOAuthFlow:
    issuer: str
    subject: str
    code_verifier: str
    nonce: str


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _initialize(db: sqlite3.Connection) -> None:
    db.execute("""CREATE TABLE IF NOT EXISTS whop_oauth_flow (
        state_digest TEXT PRIMARY KEY,
        browser_digest TEXT NOT NULL,
        issuer TEXT NOT NULL,
        subject TEXT NOT NULL,
        code_verifier TEXT NOT NULL,
        nonce TEXT NOT NULL,
        expires_at INTEGER NOT NULL
    )""")


def issue_flow(path: str | Path, *, issuer: str, subject: str, ttl: int = 300) -> PendingOAuthFlow:
    if os.getenv("DATABASE_URL", "").strip():
        from .whop_postgres import issue_oauth_flow
        return issue_oauth_flow(issuer=issuer, subject=subject, ttl=ttl)
    if not issuer or not subject or not 0 < ttl <= 600:
        raise OAuthFlowRejected("INVALID_PRINCIPAL")
    flow = PendingOAuthFlow(
        state=secrets.token_urlsafe(32),
        browser_binding=secrets.token_urlsafe(32),
        code_verifier=generate_pkce_verifier(),
        nonce=secrets.token_urlsafe(32),
    )
    with sqlite3.connect(path, timeout=10) as db:
        _initialize(db)
        db.execute(
            "INSERT INTO whop_oauth_flow VALUES (?,?,?,?,?,?,?)",
            (_digest(flow.state), _digest(flow.browser_binding),
             issuer, subject, flow.code_verifier, flow.nonce, int(time.time()) + ttl),
        )
    return flow


def consume_flow(path: str | Path, *, state: str, browser_binding: str) -> ConsumedOAuthFlow:
    if os.getenv("DATABASE_URL", "").strip():
        from .whop_postgres import consume_oauth_flow
        return consume_oauth_flow(state=state, browser_binding=browser_binding)
    if not state or not browser_binding or len(state) > 512 or len(browser_binding) > 512:
        raise OAuthFlowRejected("INVALID_FLOW")
    with sqlite3.connect(path, timeout=10, isolation_level=None) as db:
        db.execute("BEGIN IMMEDIATE")
        try:
            row = db.execute(
                "SELECT browser_digest,issuer,subject,code_verifier,nonce,expires_at "
                "FROM whop_oauth_flow WHERE state_digest=?",
                (_digest(state),),
            ).fetchone()
            # Consume even if browser binding is wrong: prevent repeated guesses.
            db.execute("DELETE FROM whop_oauth_flow WHERE state_digest=?", (_digest(state),))
            db.execute("COMMIT")
        except Exception:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
    if row is None or not secrets.compare_digest(row[0], _digest(browser_binding)) or row[5] <= int(time.time()):
        raise OAuthFlowRejected("FLOW_REJECTED")
    return ConsumedOAuthFlow(issuer=row[1], subject=row[2], code_verifier=row[3], nonce=row[4])

