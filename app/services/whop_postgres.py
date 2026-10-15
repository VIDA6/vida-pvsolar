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


def linked_user(issuer: str, subject: str) -> str | None:
    with _connect() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT whop_user_id FROM vida_billing.whop_identity_links WHERE issuer=%s AND subject=%s",
            (issuer, subject),
        )
        row = cur.fetchone()
    return row[0] if row else None


def issue_handoff(issuer: str, subject: str) -> str:
    import secrets
    from .whop_oauth_flow import _digest
    if not issuer or not subject:
        raise WhopPostgresError("INVALID_PRINCIPAL")
    ticket = secrets.token_urlsafe(32)
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM vida_billing.whop_oauth_handoffs WHERE expires_at<=now()")
        cur.execute(
            """INSERT INTO vida_billing.whop_oauth_handoffs VALUES
               (%s,%s,%s,now()+interval '5 minutes')""",
            (_digest(ticket), issuer, subject),
        )
    return ticket


def consume_handoff(ticket: str) -> tuple[str, str]:
    from .whop_oauth_flow import OAuthFlowRejected, _digest
    if not ticket or len(ticket) > 512:
        raise OAuthFlowRejected("INVALID_HANDOFF")
    with _connect() as conn, conn.cursor() as cur:
        cur.execute(
            """DELETE FROM vida_billing.whop_oauth_handoffs WHERE ticket_digest=%s
               RETURNING issuer,subject,expires_at""", (_digest(ticket),),
        )
        row = cur.fetchone()
    if not row or row[2] <= datetime.now(timezone.utc):
        raise OAuthFlowRejected("HANDOFF_REJECTED")
    return row[0], row[1]


def link_accounts(vida, whop) -> None:
    from .whop_identity_link_dev import IdentityLinkRejected
    if not (vida.verified and vida.issuer and vida.subject and
            whop.verified and whop.user_id.startswith("user_")):
        raise IdentityLinkRejected("IDENTITIES_NOT_VERIFIED")
    with _connect() as conn, conn.cursor() as cur:
        cur.execute(
            """INSERT INTO vida_billing.whop_identity_links (issuer,subject,whop_user_id)
               VALUES (%s,%s,%s) ON CONFLICT DO NOTHING""",
            (vida.issuer, vida.subject, whop.user_id),
        )
        cur.execute(
            "SELECT whop_user_id FROM vida_billing.whop_identity_links WHERE issuer=%s AND subject=%s",
            (vida.issuer, vida.subject),
        )
        if cur.fetchone() != (whop.user_id,):
            raise IdentityLinkRejected("ACCOUNT_ALREADY_LINKED")


def issue_oauth_flow(*, issuer: str, subject: str, ttl: int = 300):
    import secrets
    from .whop_oauth_client import generate_pkce_verifier
    from .whop_oauth_flow import PendingOAuthFlow, OAuthFlowRejected, _digest
    if not issuer or not subject or not 0 < ttl <= 600:
        raise OAuthFlowRejected("INVALID_PRINCIPAL")
    flow = PendingOAuthFlow(secrets.token_urlsafe(32), secrets.token_urlsafe(32),
                            generate_pkce_verifier(), secrets.token_urlsafe(32))
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM vida_billing.whop_oauth_flows WHERE expires_at <= now()")
        cur.execute(
            """INSERT INTO vida_billing.whop_oauth_flows
               (state_digest,browser_digest,issuer,subject,code_verifier,nonce,expires_at)
               VALUES (%s,%s,%s,%s,%s,%s,now() + %s * interval '1 second')""",
            (_digest(flow.state), _digest(flow.browser_binding), issuer, subject,
             flow.code_verifier, flow.nonce, ttl),
        )
    return flow


def consume_oauth_flow(*, state: str, browser_binding: str):
    import secrets
    from .whop_oauth_flow import ConsumedOAuthFlow, OAuthFlowRejected, _digest
    if not state or not browser_binding or len(state) > 512 or len(browser_binding) > 512:
        raise OAuthFlowRejected("INVALID_FLOW")
    # Atomic DELETE RETURNING consumes the state across processes, including on
    # bad browser binding. Validate only after the deletion has committed.
    with _connect() as conn, conn.cursor() as cur:
        cur.execute(
            """DELETE FROM vida_billing.whop_oauth_flows WHERE state_digest=%s
               RETURNING browser_digest,issuer,subject,code_verifier,nonce,expires_at""",
            (_digest(state),),
        )
        row = cur.fetchone()
    if (row is None or not secrets.compare_digest(row[0], _digest(browser_binding))
            or row[5] <= datetime.now(timezone.utc)):
        raise OAuthFlowRejected("FLOW_REJECTED")
    return ConsumedOAuthFlow(row[1], row[2], row[3], row[4])


def membership_access(*, user_id: str, plan_id: str, company_id: str,
                      at: datetime, api_key: str = "") -> bool:
    if not user_id or not plan_id or not company_id or not api_key:
        return False
    # Re-check Whop for every authorization. Persisted events discover membership
    # IDs; stale or missed cancellation webhooks cannot authorize a paid action.
    with _connect() as conn, conn.cursor() as cur:
        cur.execute(
            """SELECT membership_id FROM vida_billing.whop_memberships
               WHERE whop_user_id=%s AND plan_id=%s AND company_id=%s
               ORDER BY checked_at DESC LIMIT 10""", (user_id, plan_id, company_id),
        )
        membership_ids = [row[0] for row in cur.fetchall()]
    for membership_id in membership_ids:
        membership = fetch_membership(membership_id, api_key)
        uid, status, expiry, cancel, eligible = _validated_snapshot(
            membership_id, membership, plan_id, company_id)
        if uid == user_id and eligible and expiry > at:
            return True
    return False


def subscription_runtime_status(*, probe_database: bool = False) -> dict:
    """Safe readiness information only; no credentials or account identifiers."""
    return {
        "billing_model": "subscription",
        "database": tls_diagnostic() if probe_database else {"configured": bool(os.getenv("DATABASE_URL"))},
        "api_key_configured": bool(os.getenv("VIDA_WHOP_API_KEY") or os.getenv("WHOP_API_KEY")),
        "product_configured": bool(os.getenv("VIDA_WHOP_PRODUCT_ID")),
        "plan_configured": bool(os.getenv("VIDA_WHOP_PLAN_ID")),
        "company_configured": bool(os.getenv("VIDA_WHOP_COMPANY_ID")),
        "oauth_client_configured": os.getenv("VIDA_WHOP_OAUTH_CLIENT_ID", "").startswith("app_"),
        "oauth_redirect_configured": os.getenv("VIDA_WHOP_OAUTH_REDIRECT_URI", "") ==
            "https://vida-pvsolar.onrender.com/v1/auth/whop/callback",
        "webhook_configured": bool(os.getenv("VIDA_WHOP_WEBHOOK_SECRET")),
        "reconciliation_enabled": os.getenv("VIDA_WHOP_RECONCILE_ENABLED", "").lower() == "true",
        "provider": _provider_readiness() if probe_database else {"probed": False},
    }


def _provider_readiness() -> dict:
    from .whop_live_access import configured_product_company
    from urllib.error import HTTPError
    try:
        configured_product_company()
        return {"probed": True, "product_api_ready": True}
    except HTTPError as exc:
        return {"probed": True, "product_api_ready": False,
                "error_code": "WHOP_HTTP_ERROR", "http_status": exc.code}
    except ValueError as exc:
        allowed = {"WHOP_PRODUCT_NOT_CONFIGURED", "WHOP_PRODUCT_UNAVAILABLE",
                   "WHOP_PRODUCT_MISMATCH", "WHOP_COMPANY_MISSING", "WHOP_COMPANY_MISMATCH"}
        return {"probed": True, "product_api_ready": False,
                "error_code": str(exc) if str(exc) in allowed else "WHOP_RESPONSE_INVALID"}
    except (OSError, RuntimeError):
        return {"probed": True, "product_api_ready": False,
                "error_code": "WHOP_CONNECTION_UNAVAILABLE"}


def billing_storage_diagnostic() -> dict:
    """Exercise identity/PKCE storage with a transaction that ALWAYS rolls back.

    No membership is created and no access is granted. The probe also verifies
    that the runtime role can write/read/delete these tables after deployment.
    """
    import secrets
    marker = secrets.token_hex(24)
    try:
        with _connect() as conn:
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        """INSERT INTO vida_billing.whop_identity_links
                           (issuer,subject,whop_user_id) VALUES (%s,%s,%s)""",
                        ("https://diagnostic.vida.invalid", marker, "user_" + marker),
                    )
                    cur.execute(
                        """INSERT INTO vida_billing.whop_oauth_handoffs
                           VALUES (%s,%s,%s,now()+interval '5 minutes')""",
                        (marker, "https://diagnostic.vida.invalid", marker),
                    )
                    cur.execute(
                        """DELETE FROM vida_billing.whop_oauth_handoffs WHERE ticket_digest=%s
                           RETURNING subject""", (marker,),
                    )
                    handoff_ok = cur.fetchone() == (marker,)
                    cur.execute(
                        """INSERT INTO vida_billing.whop_oauth_flows VALUES
                           (%s,%s,%s,%s,%s,%s,now()+interval '5 minutes')""",
                        (marker, marker, "https://diagnostic.vida.invalid", marker, marker, marker),
                    )
                    cur.execute(
                        """DELETE FROM vida_billing.whop_oauth_flows WHERE state_digest=%s
                           RETURNING subject""", (marker,),
                    )
                    flow_ok = cur.fetchone() == (marker,)
                return {"identity_write_ok": True, "oauth_write_ok": flow_ok,
                        "handoff_write_ok": handoff_ok, "rolled_back": True}
            finally:
                conn.rollback()
    except (psycopg.Error, OSError, ValueError):
        return {"identity_write_ok": False, "oauth_write_ok": False,
                "handoff_write_ok": False, "rolled_back": True}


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
    plan = membership.get("plan") or membership.get("variant") or {"id": membership.get("plan_id")}
    company = membership.get("company") or membership.get("account")
    user = membership.get("user") or {"id": membership.get("user_id")}
    if not all(isinstance(v, dict) for v in (plan, company, user)):
        raise WhopReconciliationError("MISSING_AUTHORITATIVE_FIELDS")
    if not plan_id or plan.get("id") != plan_id or not company_id or company.get("id") != company_id:
        raise WhopReconciliationError("PLAN_OR_COMPANY_MISMATCH")
    uid = user.get("id")
    if not isinstance(uid, str) or not uid.startswith("user_"):
        raise WhopReconciliationError("INVALID_USER")
    status = membership.get("status")
    if status not in {"active", "trialing", "canceled", "expired", "past_due", "inactive",
                      "completed", "unresolved", "drafted", "canceling"}:
        raise WhopReconciliationError("UNKNOWN_STATUS")
    expiry = _date(membership.get("renewal_period_end") or membership.get("current_period_end"))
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
                # A pooler terminates TLS before opening its own DB session.
                # pg_stat_ssl describes that other hop, not this client socket.
                tls = bool(conn.pgconn.ssl_in_use)
                return {
                    "configured": True, "connected": True,
                    "tls": tls, "query_ok": query_ok,
                    "ok": bool(tls and query_ok),
                }
    except (psycopg.Error, OSError, ValueError, WhopPostgresError):
        return {"configured": True, "connected": False, "tls": False,
                "query_ok": False, "ok": False}

