"""Durable PostgreSQL Whop inbox and API-confirmed membership snapshots.

No entitlement is issued by this module. Database connections require TLS.
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import psycopg

from .whop_api_reconciliation import (
    KNOWN_EVENTS, WhopReconciliationError, fetch_membership,
    membership_id_from_verified_event, _date,
)


class WhopPostgresError(ValueError):
    pass


def _connection_url() -> str:
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        raise WhopPostgresError("DATABASE_URL_MISSING")
    parsed = urlsplit(url)
    if parsed.scheme not in ("postgresql", "postgres") or not parsed.hostname:
        raise WhopPostgresError("INVALID_DATABASE_URL")
    query = dict(parse_qsl(parsed.query, keep_blank_values=True))
    if query.get("sslmode") in ("disable", "allow", "prefer"):
        raise WhopPostgresError("DATABASE_TLS_REQUIRED")
    query["sslmode"] = "verify-full" if os.environ.get("VIDA_DB_SSL_VERIFY_FULL") == "true" else "require"
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, urlencode(query), parsed.fragment))


def _connect():
    return psycopg.connect(_connection_url(), connect_timeout=8)


def database_health() -> bool:
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT 1")
            return cur.fetchone() == (1,)


def _record(cur, *, event_id: str, event: dict, raw_body: bytes) -> str:
    if not event_id or len(event_id) > 256 or len(raw_body) > 1024 * 1024:
        raise WhopPostgresError("INVALID_EVENT_METADATA")
    event_type = event.get("type")
    if not isinstance(event_type, str) or not event_type or len(event_type) > 256:
        raise WhopPostgresError("INVALID_EVENT_TYPE")
    digest = hashlib.sha256(raw_body).hexdigest()
    cur.execute(
        """INSERT INTO vida_billing.whop_events
           (event_id,event_type,body_sha256,raw_body)
           VALUES (%s,%s,%s,%s::jsonb) ON CONFLICT (event_id) DO NOTHING""",
        (event_id, event_type, digest, raw_body.decode("utf-8")),
    )
    inserted = cur.rowcount == 1
    if not inserted:
        cur.execute("SELECT event_type,body_sha256 FROM vida_billing.whop_events WHERE event_id=%s", (event_id,))
        if cur.fetchone() != (event_type, digest):
            raise WhopPostgresError("EVENT_ID_CONFLICT")
    return "recorded" if inserted else "duplicate"


def _validated_snapshot(membership_id: str, membership: dict, plan_id: str, company_id: str):
    if membership.get("id") != membership_id:
        raise WhopReconciliationError("MEMBERSHIP_MISMATCH")
    plan, company, user = (membership.get(k) for k in ("plan", "company", "user"))
    if not all(isinstance(v, dict) for v in (plan, company, user)):
        raise WhopReconciliationError("MISSING_AUTHORITATIVE_FIELDS")
    if not plan_id or plan.get("id") != plan_id or not company_id or company.get("id") != company_id:
        raise WhopReconciliationError("PLAN_OR_COMPANY_MISMATCH")
    uid = user.get("id")
    if not isinstance(uid, str) or not uid.startswith("user_"):
        raise WhopReconciliationError("INVALID_USER")
    status = membership.get("status")
    if status not in {"active", "trialing", "canceled", "expired", "past_due", "inactive"}:
        raise WhopReconciliationError("UNKNOWN_STATUS")
    expiry = _date(membership.get("renewal_period_end"))
    cancel = membership.get("cancel_at_period_end")
    if not isinstance(cancel, bool):
        raise WhopReconciliationError("INVALID_CANCEL_FLAG")
    eligible = status == "active" and expiry > datetime.now(timezone.utc)
    if membership.get("payment_collection_paused") is True:
        eligible = False
    return uid, status, expiry, cancel, eligible


def process_postgres_delivery(*, event: dict, event_id: str, raw_body: bytes,
                              reconcile: bool, api_key: str = "",
                              plan_id: str = "", company_id: str = "") -> str:
    """Store verified event durably, then reconcile supported events from Whop API.

    Unsupported events are safely recorded as ignored. No user access is granted.
    """
    with _connect() as conn:
        with conn.cursor() as cur:
            _record(cur, event_id=event_id, event=event, raw_body=raw_body)
            if event.get("type") not in KNOWN_EVENTS:
                cur.execute(
                    "UPDATE vida_billing.whop_events SET state='ignored_unsupported',processed_at=now() WHERE event_id=%s",
                    (event_id,),
                )
                return "ignored_unsupported"
    if not reconcile:
        return "pending_reconciliation"
    membership_id = membership_id_from_verified_event(event)
    if not all((api_key, plan_id, company_id)):
        raise WhopReconciliationError("RECONCILIATION_NOT_CONFIGURED")
    authoritative = fetch_membership(membership_id, api_key)
    uid, status, expiry, cancel, eligible = _validated_snapshot(
        membership_id, authoritative, plan_id, company_id
    )
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """INSERT INTO vida_billing.whop_memberships
                   (membership_id,whop_user_id,plan_id,company_id,provider_status,
                    cancel_at_period_end,renewal_period_end,eligible,checked_at)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,now())
                   ON CONFLICT (membership_id) DO UPDATE SET
                     whop_user_id=EXCLUDED.whop_user_id,
                     plan_id=EXCLUDED.plan_id,company_id=EXCLUDED.company_id,
                     provider_status=EXCLUDED.provider_status,
                     cancel_at_period_end=EXCLUDED.cancel_at_period_end,
                     renewal_period_end=EXCLUDED.renewal_period_end,
                     eligible=EXCLUDED.eligible,checked_at=now()""",
                (membership_id, uid, plan_id, company_id, status, cancel, expiry, eligible),
            )
            outcome = "eligible_snapshot" if eligible else "ineligible_snapshot"
            cur.execute(
                "UPDATE vida_billing.whop_events SET state=%s,processed_at=now() WHERE event_id=%s",
                ("reconciled_" + outcome, event_id),
            )
    return outcome


def tls_diagnostic() -> dict:
    """Read-only live DB probe. Return no host, credentials or exception text."""
    if not os.environ.get("DATABASE_URL", "").strip():
        return {"configured": False, "connected": False, "tls": False, "query_ok": False}
    try:
        with _connect() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
                query_ok = cur.fetchone() == (1,)
                cur.execute(
                    "SELECT ssl, version IS NOT NULL FROM pg_stat_ssl WHERE pid = pg_backend_pid()"
                )
                ssl_row = cur.fetchone()
                tls = bool(ssl_row and ssl_row[0])
                return {
                    "configured": True, "connected": True,
                    "tls": tls, "query_ok": query_ok,
                    "ok": bool(tls and query_ok),
                }
    except (psycopg.Error, OSError, ValueError, WhopPostgresError):
        return {"configured": True, "connected": False, "tls": False,
                "query_ok": False, "ok": False}
