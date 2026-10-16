"""Fail-closed VIDA/Whop identity binding.

Only the trusted auth layer may construct AuthenticatedVidaUser.
Only a server-side Whop OAuth verifier may construct VerifiedWhopUser.
These are trusted-internal boundary objects, not HTTP request schemas.
"""
from __future__ import annotations
from dataclasses import dataclass
import os
import sqlite3
from pathlib import Path


class IdentityLinkRejected(ValueError):
    pass


@dataclass(frozen=True)
class AuthenticatedVidaUser:
    issuer: str
    subject: str
    verified: bool = False


@dataclass(frozen=True)
class VerifiedWhopUser:
    user_id: str
    verified: bool = False


def initialize(path: str | Path) -> None:
    if os.getenv("DATABASE_URL", "").strip():
        return  # Production schema is installed by a migration, never by HTTP.
    with sqlite3.connect(path) as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS whop_identity_link_dev (
                issuer TEXT NOT NULL,
                subject TEXT NOT NULL,
                whop_user_id TEXT NOT NULL UNIQUE,
                PRIMARY KEY (issuer,subject)
            );
        """)


def link_verified_accounts(path: str | Path, vida: AuthenticatedVidaUser,
                           whop: VerifiedWhopUser) -> None:
    if not (vida.verified and vida.issuer and vida.subject and
            whop.verified and whop.user_id.startswith("user_")):
        raise IdentityLinkRejected("IDENTITIES_NOT_VERIFIED")
    if os.getenv("DATABASE_URL", "").strip():
        from .whop_postgres import link_accounts
        return link_accounts(vida, whop)
    with sqlite3.connect(path, timeout=10, isolation_level=None) as db:
        db.execute("BEGIN IMMEDIATE")
        try:
            old = db.execute(
                "SELECT whop_user_id FROM whop_identity_link_dev WHERE issuer=? AND subject=?",
                (vida.issuer,vida.subject)
            ).fetchone()
            if old and old[0] != whop.user_id:
                raise IdentityLinkRejected("VIDA_ACCOUNT_ALREADY_LINKED")
            db.execute(
                "INSERT OR IGNORE INTO whop_identity_link_dev(issuer,subject,whop_user_id) VALUES(?,?,?)",
                (vida.issuer,vida.subject,whop.user_id)
            )
            linked = db.execute(
                "SELECT issuer,subject FROM whop_identity_link_dev WHERE whop_user_id=?",
                (whop.user_id,)
            ).fetchone()
            if linked != (vida.issuer,vida.subject):
                raise IdentityLinkRejected("WHOP_ACCOUNT_ALREADY_LINKED")
            db.execute("COMMIT")
        except Exception:
            db.execute("ROLLBACK")
            raise


def get_linked_whop_user(path: str | Path, vida: AuthenticatedVidaUser) -> str | None:
    if not vida.verified or not vida.issuer or not vida.subject:
        return None
    if os.getenv("DATABASE_URL", "").strip():
        from .whop_postgres import linked_user
        return linked_user(vida.issuer, vida.subject)
    with sqlite3.connect(path) as db:
        row=db.execute(
            "SELECT whop_user_id FROM whop_identity_link_dev WHERE issuer=? AND subject=?",
            (vida.issuer,vida.subject)
        ).fetchone()
    return row[0] if row else None

