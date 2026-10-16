"""Whop v1 membership API reconciliation. Never trust webhook data for access."""
from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class WhopReconciliationError(ValueError):
    pass


KNOWN_EVENTS = frozenset({
    "membership.activated",
    "membership.deactivated",
    "membership.cancel_at_period_end_changed",
})


def membership_id_from_verified_event(event: dict) -> str:
    if event.get("api_version") != "v1" or event.get("type") not in KNOWN_EVENTS:
        raise WhopReconciliationError("UNSUPPORTED_EVENT")
    data = event.get("data")
    mid = data.get("id") if isinstance(data, dict) else None
    if not isinstance(mid, str) or not re.fullmatch(r"mem_[A-Za-z0-9_]{1,128}", mid):
        raise WhopReconciliationError("INVALID_MEMBERSHIP_ID")
    return mid


def fetch_membership(membership_id: str, api_key: str) -> dict:
    if not api_key:
        raise WhopReconciliationError("WHOP_API_KEY_MISSING")
    if not re.fullmatch(r"mem_[A-Za-z0-9_]{1,128}", membership_id):
        raise WhopReconciliationError("INVALID_MEMBERSHIP_ID")
    req = Request(
        "https://api.whop.com/api/v1/memberships/" + membership_id,
        headers={"Authorization": "Bearer " + api_key, "Accept": "application/json"},
        method="GET",
    )
    try:
        with urlopen(req, timeout=8) as response:
            if response.status != 200:
                raise WhopReconciliationError("WHOP_API_UNAVAILABLE")
            raw = response.read(256 * 1024 + 1)
            if len(raw) > 256 * 1024:
                raise WhopReconciliationError("WHOP_RESPONSE_TOO_LARGE")
            result = json.loads(raw)
    except (HTTPError, URLError, TimeoutError, OSError, ValueError) as exc:
        raise WhopReconciliationError("WHOP_API_UNAVAILABLE") from exc
    if not isinstance(result, dict) or result.get("id") != membership_id:
        raise WhopReconciliationError("WHOP_MEMBERSHIP_MISMATCH")
    return result


def _date(value: object) -> datetime:
    if not isinstance(value, str):
        raise WhopReconciliationError("INVALID_RENEWAL_END")
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise WhopReconciliationError("INVALID_RENEWAL_END") from exc
    if result.tzinfo is None:
        raise WhopReconciliationError("INVALID_RENEWAL_END")
    return result.astimezone(timezone.utc)


def reconcile_membership(path: str | Path, *, membership_id: str, membership: dict,
                         expected_plan_id: str, expected_company_id: str,
                         now: datetime | None = None) -> str:
    """Persist API-confirmed state, but NEVER grant VIDA identity-linked access.

    This is a staging snapshot only. Premium gate continues to deny users without
    a separately cryptographically verified identity link and approved entitlement.
    """
    if membership.get("id") != membership_id:
        raise WhopReconciliationError("MEMBERSHIP_MISMATCH")
    plan = membership.get("plan")
    company = membership.get("company")
    user = membership.get("user")
    if not all(isinstance(v, dict) for v in (plan, company, user)):
        raise WhopReconciliationError("MISSING_AUTHORITATIVE_FIELDS")
    if not expected_plan_id or plan.get("id") != expected_plan_id:
        raise WhopReconciliationError("PLAN_MISMATCH")
    if not expected_company_id or company.get("id") != expected_company_id:
        raise WhopReconciliationError("COMPANY_MISMATCH")
    uid = user.get("id")
    if not isinstance(uid, str) or not uid.startswith("user_"):
        raise WhopReconciliationError("INVALID_USER")
    status = membership.get("status")
    if status not in {"active", "trialing", "canceled", "expired", "past_due", "inactive"}:
        raise WhopReconciliationError("UNKNOWN_STATUS")
    expiry = _date(membership.get("renewal_period_end"))
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        raise WhopReconciliationError("INVALID_NOW")
    # Trialing and delinquent memberships are intentionally not automatically eligible.
    eligible = status == "active" and expiry > current.astimezone(timezone.utc)
    if membership.get("payment_collection_paused") is True:
        eligible = False
    if membership.get("cancel_at_period_end") not in (True, False):
        raise WhopReconciliationError("INVALID_CANCEL_FLAG")
    with sqlite3.connect(path, timeout=10) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS whop_api_membership_snapshot (
            membership_id TEXT PRIMARY KEY, whop_user_id TEXT NOT NULL,
            plan_id TEXT NOT NULL, company_id TEXT NOT NULL,
            provider_status TEXT NOT NULL, cancel_at_period_end INTEGER NOT NULL,
            renewal_period_end TEXT NOT NULL, eligible INTEGER NOT NULL,
            checked_at TEXT NOT NULL
        )""")
        db.execute("""INSERT INTO whop_api_membership_snapshot
            (membership_id,whop_user_id,plan_id,company_id,provider_status,
             cancel_at_period_end,renewal_period_end,eligible,checked_at)
            VALUES (?,?,?,?,?,?,?,?,?)
            ON CONFLICT(membership_id) DO UPDATE SET
             whop_user_id=excluded.whop_user_id,plan_id=excluded.plan_id,
             company_id=excluded.company_id,provider_status=excluded.provider_status,
             cancel_at_period_end=excluded.cancel_at_period_end,
             renewal_period_end=excluded.renewal_period_end,eligible=excluded.eligible,
             checked_at=excluded.checked_at""",
            (membership_id,uid,expected_plan_id,expected_company_id,status,
             int(membership["cancel_at_period_end"]),expiry.isoformat(),
             int(eligible),current.astimezone(timezone.utc).isoformat()))
    return "eligible_snapshot" if eligible else "ineligible_snapshot"
