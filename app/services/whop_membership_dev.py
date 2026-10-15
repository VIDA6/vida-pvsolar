"""Development-only durable Whop membership lifecycle.

Input MUST be obtained from authenticated Whop API or verified webhook adapter.
This module does not verify webhook signatures or bind Whop users to VIDA users.
Do not expose apply_verified_event directly as a public endpoint.
"""
from __future__ import annotations
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


class MembershipRejected(ValueError):
    pass


@dataclass(frozen=True)
class VerifiedWhopEvent:
    event_id: str
    membership_id: str
    plan_id: str
    whop_user_id: str
    kind: str
    effective_at: datetime
    paid_through: datetime | None
    authenticated: bool = False


def _iso(value: datetime) -> str:
    if value.tzinfo is None:
        raise MembershipRejected("TIMEZONE_REQUIRED")
    return value.astimezone(timezone.utc).isoformat()


def initialize(path: str | Path) -> None:
    with sqlite3.connect(path, timeout=10) as db:
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript("""
            CREATE TABLE IF NOT EXISTS whop_membership_dev (
                membership_id TEXT PRIMARY KEY,
                whop_user_id TEXT NOT NULL,
                plan_id TEXT NOT NULL,
                status TEXT NOT NULL,
                paid_through TEXT,
                last_effective_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS whop_event_dev (
                event_id TEXT PRIMARY KEY,
                membership_id TEXT NOT NULL,
                kind TEXT NOT NULL,
                recorded_at TEXT NOT NULL
            );
        """)


def apply_verified_event(path: str | Path, event: VerifiedWhopEvent, *, expected_plan_id: str) -> str:
    """Apply a previously authenticated event, atomically and idempotently.

    Supported normalized kinds: purchase, renewal, cancel_at_period_end,
    revoke, expire. A cancellation keeps paid-through access until expiry.
    """
    if not event.authenticated:
        raise MembershipRejected("UNVERIFIED_EVENT")
    if not all((event.event_id, event.membership_id, event.whop_user_id,
                event.plan_id, expected_plan_id)):
        raise MembershipRejected("MISSING_EVENT_IDENTITY")
    if event.plan_id != expected_plan_id:
        raise MembershipRejected("WRONG_PLAN")
    if event.kind not in {"purchase", "renewal", "cancel_at_period_end", "revoke", "expire"}:
        raise MembershipRejected("UNKNOWN_EVENT")
    timestamp = _iso(event.effective_at)
    paid = _iso(event.paid_through) if event.paid_through else None
    if event.kind in {"purchase", "renewal"} and (not paid or paid <= timestamp):
        raise MembershipRejected("INVALID_PAID_PERIOD")
    with sqlite3.connect(path, timeout=10, isolation_level=None) as db:
        db.execute("BEGIN IMMEDIATE")
        try:
            if db.execute("SELECT 1 FROM whop_event_dev WHERE event_id=?", (event.event_id,)).fetchone():
                db.execute("COMMIT")
                return "duplicate"
            old = db.execute(
                "SELECT whop_user_id,plan_id,status,paid_through,last_effective_at "
                "FROM whop_membership_dev WHERE membership_id=?", (event.membership_id,)
            ).fetchone()
            if old and (old[0] != event.whop_user_id or old[1] != event.plan_id):
                raise MembershipRejected("MEMBERSHIP_IDENTITY_CONFLICT")
            if old and timestamp < old[4]:
                # Never let delayed events resurrect or alter a newer state.
                result = "stale"
            else:
                if event.kind in {"purchase", "renewal"}:
                    status, expiry = "active", paid
                    if old and old[3] and expiry < old[3]:
                        raise MembershipRejected("PAID_PERIOD_REGRESSION")
                elif event.kind == "cancel_at_period_end":
                    if not old:
                        raise MembershipRejected("UNKNOWN_MEMBERSHIP")
                    status, expiry = "canceled_pending", old[3]
                else:
                    if not old:
                        raise MembershipRejected("UNKNOWN_MEMBERSHIP")
                    status, expiry = "revoked", old[3]
                db.execute(
                    "INSERT INTO whop_membership_dev "
                    "(membership_id,whop_user_id,plan_id,status,paid_through,last_effective_at) "
                    "VALUES (?,?,?,?,?,?) ON CONFLICT(membership_id) DO UPDATE SET "
                    "status=excluded.status,paid_through=excluded.paid_through,"
                    "last_effective_at=excluded.last_effective_at",
                    (event.membership_id, event.whop_user_id, event.plan_id, status, expiry, timestamp)
                )
                result = "applied"
            db.execute(
                "INSERT INTO whop_event_dev(event_id,membership_id,kind,recorded_at) VALUES (?,?,?,?)",
                (event.event_id,event.membership_id,event.kind,datetime.now(timezone.utc).isoformat())
            )
            db.execute("COMMIT")
            return result
        except Exception:
            db.execute("ROLLBACK")
            raise


def membership_access(path: str | Path, *, whop_user_id: str,
                      expected_plan_id: str, at: datetime) -> bool:
    """Provider-side state only; caller must separately verify VIDA account link."""
    moment = _iso(at)
    if not whop_user_id or not expected_plan_id:
        return False
    with sqlite3.connect(path) as db:
        rows = db.execute(
            "SELECT status,paid_through FROM whop_membership_dev "
            "WHERE whop_user_id=? AND plan_id=?",
            (whop_user_id, expected_plan_id)
        ).fetchall()
    return any(status in {"active", "canceled_pending"} and
               expiry is not None and expiry > moment for status, expiry in rows)
