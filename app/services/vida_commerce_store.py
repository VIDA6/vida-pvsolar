"""Durable commerce transactions; no runtime DDL or ephemeral billing fallback."""
from __future__ import annotations
import hashlib
import json
import secrets
from datetime import datetime, timezone
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from .whop_postgres import _connect as _billing_connect, WhopPostgresError
from .vida_commerce import (CommerceError, Whop, plans, nested_id, resource_id,
                            membership_access, paid_single, timestamp, money)


def _connect():
    try:
        return _billing_connect()
    except WhopPostgresError:
        raise CommerceError("COMMERCE_DATABASE_NOT_CONFIGURED") from None


def input_digest(payload: dict) -> str:
    return digest(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode())


def candidates(issuer: str, subject: str, payload: dict) -> list[str]:
    with _connect() as conn:
        rows = conn.execute("""SELECT e.provider_id FROM vida_commerce.entitlements e
            JOIN vida_commerce.orders o ON o.id=e.order_id
            LEFT JOIN vida_commerce.reports r ON r.provider_id=e.provider_id
            WHERE o.issuer=%s AND o.subject=%s AND o.plan_key='one_time'
            AND (r.input_hash=%s OR (r.id IS NULL AND NOT e.revoked))
            ORDER BY (r.id IS NOT NULL) DESC,o.created_at,e.provider_id""",
            (issuer, subject, input_digest(payload))).fetchall()
    return [row[0] for row in rows]


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def lock(conn, value: str):
    # Stable database-wide transaction lock, including before a row exists.
    conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (value,))


def session(issuer: str, subject: str) -> str:
    ticket = secrets.token_urlsafe(32)
    with _connect() as conn:
        conn.execute("DELETE FROM vida_commerce.sessions WHERE expires_at < now()")
        conn.execute("INSERT INTO vida_commerce.sessions VALUES(%s,%s,%s,'ticket',now()+interval '10 minutes')",
                     (digest(ticket.encode()), issuer, subject))
    return ticket


def exchange(ticket: str) -> str:
    if not isinstance(ticket, str) or not 40 <= len(ticket) <= 100:
        raise CommerceError("INVALID_BILLING_TICKET")
    token = secrets.token_urlsafe(32)
    with _connect() as conn:
        row = conn.execute("DELETE FROM vida_commerce.sessions WHERE token_hash=%s AND phase='ticket' AND expires_at>now() RETURNING issuer,subject",
                           (digest(ticket.encode()),)).fetchone()
        if not row:
            raise CommerceError("INVALID_BILLING_TICKET")
        conn.execute("INSERT INTO vida_commerce.sessions VALUES(%s,%s,%s,'session',now()+interval '15 minutes')",
                     (digest(token.encode()), *row))
    return token


def browser_identity(token: str) -> tuple[str, str]:
    if not token or len(token) > 100:
        raise CommerceError("BILLING_SESSION_REQUIRED")
    with _connect() as conn:
        row = conn.execute("SELECT issuer,subject FROM vida_commerce.sessions WHERE token_hash=%s AND phase='session' AND expires_at>now()",
                           (digest(token.encode()),)).fetchone()
    if not row:
        raise CommerceError("BILLING_SESSION_REQUIRED")
    return tuple(row)


def checkout(issuer: str, subject: str, key: str) -> str:
    plan = plans().get(key)
    if not plan:
        raise CommerceError("UNKNOWN_PLAN")
    provider = Whop()
    products = provider.validate_catalog()
    order = secrets.token_urlsafe(32)
    with _connect() as conn:
        conn.execute("INSERT INTO vida_commerce.orders(id,issuer,subject,plan_key,product_id) VALUES(%s,%s,%s,%s,%s)",
                     (order, issuer, subject, key, products[key]))
        response = provider.checkout(plan, order)
        conn.execute("UPDATE vida_commerce.orders SET checkout_id=%s,checkout_url=%s WHERE id=%s",
                     (response["id"], response["purchase_url"], order))
    return response["purchase_url"]


def _bind(conn, row: dict, user: str):
    resource_id(user, "user")
    conn.execute("INSERT INTO vida_commerce.identities VALUES(%s,%s,%s) ON CONFLICT DO NOTHING",
                 (row["issuer"], row["subject"], user))
    linked = conn.execute("SELECT whop_user FROM vida_commerce.identities WHERE issuer=%s AND subject=%s",
                          (row["issuer"], row["subject"])).fetchone()
    if not linked or linked["whop_user"] != user:
        raise CommerceError("WHOP_IDENTITY_CONFLICT")


def process_delivery(event: dict, event_id: str, raw: bytes) -> str:
    if not event_id or len(event_id) > 256:
        raise CommerceError("INVALID_DELIVERY_ID")
    kind = event.get("type", "")
    data = event.get("data")
    if not isinstance(data, dict):
        raise CommerceError("INVALID_EVENT_DATA")
    provider = Whop()
    with _connect() as conn:
        conn.row_factory = dict_row
        lock(conn, "delivery:" + event_id)
        prior = conn.execute("SELECT body_hash FROM vida_commerce.deliveries WHERE id=%s", (event_id,)).fetchone()
        if prior:
            if prior["body_hash"] != digest(raw):
                raise CommerceError("DELIVERY_CONFLICT")
            return "duplicate"
        # Unknown signed events are harmless, acknowledged explicitly as ignored.
        resource = None
        if kind.startswith("membership."):
            resource = "memberships"
        elif kind.startswith("payment."):
            resource = "payments"
        elif kind.startswith("refund."):
            refund = provider.retrieve("refunds", data.get("id"))
            data = {"id": nested_id(refund, "payment")}
            resource = "payments"
        outcome = "ignored"
        if resource:
            canonical = provider.retrieve(resource, data.get("id"))
            order_id = (canonical.get("metadata") or {}).get("vida_order")
            if isinstance(order_id, str) and len(order_id) <= 100:
                lock(conn, "order:" + order_id)
                row = conn.execute("SELECT * FROM vida_commerce.orders WHERE id=%s FOR UPDATE", (order_id,)).fetchone()
                if row:
                    # Read again after the order lock, so older events cannot overwrite newer state.
                    canonical = provider.retrieve(resource, data.get("id"))
                    if (canonical.get("metadata") or {}).get("vida_order") != order_id:
                        raise CommerceError("ORDER_BINDING_MISMATCH")
                    plan = plans()[row["plan_key"]]
                    user = nested_id(canonical, "user")
                    revoked = False
                    if plan.key == "one_time":
                        if resource == "payments":
                            if canonical.get("checkout_configuration_id") != row["checkout_id"]:
                                raise CommerceError("CHECKOUT_BINDING_MISMATCH")
                            active = paid_single(canonical, plan, company=provider.company, product=row["product_id"])
                            # Pending payments do not permanently consume the order.
                            if active or money(canonical.get("refunded_amount") or 0) > 0 or canonical.get("disputes"):
                                _bind(conn, row, user)
                                revoked = not active
                                outcome = _entitlement(conn, canonical["id"], order_id, user, revoked)
                    else:
                        payment = canonical if resource == "payments" else None
                        membership_id = nested_id(payment, "membership") if payment else canonical["id"]
                        canonical = provider.retrieve("memberships", membership_id)
                        if (canonical.get("metadata") or {}).get("vida_order") != order_id:
                            raise CommerceError("ORDER_BINDING_MISMATCH")
                        if payment and nested_id(payment, "user") != nested_id(canonical, "user"):
                            raise CommerceError("PAYMENT_USER_MISMATCH")
                        user = nested_id(canonical, "user")
                        membership_access(canonical, plan, company=provider.company, user=user,
                                          checkout=row["checkout_id"], product=row["product_id"])
                        if payment:
                            if (nested_id(payment, "plan") != plan.id or nested_id(payment, "company") != provider.company):
                                raise CommerceError("PAYMENT_BINDING_MISMATCH")
                            revoked = money(payment.get("refunded_amount") or 0) > 0 or bool(payment.get("disputes"))
                        _bind(conn, row, user)
                        outcome = _entitlement(conn, canonical["id"], order_id, user, revoked)
        conn.execute("INSERT INTO vida_commerce.deliveries(id,body_hash) VALUES(%s,%s)", (event_id, digest(raw)))
    return outcome


def _entitlement(conn, provider_id: str, order_id: str, user: str, revoked: bool) -> str:
    # A refunded/disputed entitlement stays revoked, even if Whop leaves membership active.
    # New payments for a new checkout create a separate entitlement.
    conn.execute("""INSERT INTO vida_commerce.entitlements(provider_id,order_id,whop_user,revoked)
        VALUES(%s,%s,%s,%s) ON CONFLICT(provider_id) DO UPDATE SET
        revoked=vida_commerce.entitlements.revoked OR EXCLUDED.revoked, checked_at=now()""",
        (provider_id, order_id, user, revoked))
    return "reconciled"


def _rows(conn, issuer: str, subject: str):
    return conn.execute("""SELECT e.*,o.plan_key,o.checkout_id,o.product_id FROM vida_commerce.entitlements e
        JOIN vida_commerce.orders o ON o.id=e.order_id WHERE o.issuer=%s AND o.subject=%s""", (issuer, subject)).fetchall()


def _current(provider: Whop, row: dict) -> tuple[bool, dict]:
    plan = plans()[row["plan_key"]]
    if row["revoked"]:
        return False, {"status": "revoked"}
    data = provider.retrieve("payments" if plan.key == "one_time" else "memberships", row["provider_id"])
    if nested_id(data, "user") != row["whop_user"]:
        raise CommerceError("WHOP_IDENTITY_CONFLICT")
    if plan.key == "one_time":
        if data.get("checkout_configuration_id") != row["checkout_id"]:
            raise CommerceError("CHECKOUT_BINDING_MISMATCH")
        active = paid_single(data, plan, company=provider.company, product=row["product_id"])
    else:
        active = membership_access(data, plan, company=provider.company, user=row["whop_user"],
                                   checkout=row["checkout_id"], product=row["product_id"])
        if active:
            payments = provider.membership_payments(row["provider_id"])
            for payment in payments:
                if nested_id(payment, "user") != row["whop_user"]:
                    raise CommerceError("WHOP_PAYMENT_USER_MISMATCH")
                if money(payment.get("refunded_amount") or 0) > 0 or payment.get("dispute_alerted_at") or payment.get("substatus") in {"refunded", "auto_refunded", "partially_refunded", "dispute_needs_response", "dispute_under_review", "dispute_lost", "open_dispute"}:
                    active = False
            data["vida_payment_status"] = payments[0].get("status") if payments else "trial_no_charge" if data.get("status") == "trialing" else "no_payment_found"
    return active, data


def status(issuer: str, subject: str) -> list[dict]:
    provider = Whop()
    with _connect() as conn:
        conn.row_factory = dict_row
        rows = _rows(conn, issuer, subject)
        result = []
        for row in rows:
            active, data = _current(provider, row)
            result.append({"plan": row["plan_key"], "active": active, "status": data.get("status"),
                "trial": data.get("status") == "trialing", "start": data.get("renewal_period_start") or data.get("paid_at"),
                "end": data.get("renewal_period_end"), "cancel_at_period_end": data.get("cancel_at_period_end"),
                "payment_status": data.get("status") if row["plan_key"] == "one_time" else data.get("vida_payment_status", "revoked"),
                "manage_url": data.get("manage_url"),
                "purchase_id": row["provider_id"],
                "report_id": (conn.execute("SELECT id FROM vida_commerce.reports WHERE provider_id=%s", (row["provider_id"],)).fetchone() or {}).get("id")})
    return result


def has_subscription(issuer: str, subject: str) -> bool:
    provider = Whop()
    with _connect() as conn:
        conn.row_factory = dict_row
        for row in _rows(conn, issuer, subject):
            if row["plan_key"] != "one_time" and _current(provider, row)[0]:
                return True
    return False


def evaluate(issuer: str, subject: str, purchase: str, payload: dict, runner) -> dict:
    """Hold the purchase row lock through execution and durable report commit.

    A crashed transaction rolls back its result and quota together. Execution
    must remain a deterministic evaluation, never an external purchase/action.
    """
    payload_hash = input_digest(payload)
    with _connect() as conn:
        conn.row_factory = dict_row
        lock(conn, "evaluation:" + purchase)
        row = next((r for r in _rows(conn, issuer, subject) if r["provider_id"] == purchase and r["plan_key"] == "one_time"), None)
        if not row:
            raise CommerceError("PURCHASE_NOT_FOUND")
        existing = conn.execute("SELECT * FROM vida_commerce.reports WHERE provider_id=%s", (purchase,)).fetchone()
        if existing:
            if existing["input_hash"] != payload_hash:
                raise CommerceError("SINGLE_PROJECT_QUOTA_EXHAUSTED")
            return {"report_id": existing["id"], "result": existing["result"]}
        if not _current(Whop(), row)[0]:
            raise CommerceError("PAYMENT_NOT_ACTIVE")
        result = runner(payload)
        if result.get("state") != "REPORT_READY" or not result.get("report_reference"):
            return {"report_id": None, "quota_consumed": False, "result": result}
        report = secrets.token_urlsafe(24)
        conn.execute("INSERT INTO vida_commerce.reports(id,provider_id,project_id,input_hash,result) VALUES(%s,%s,%s,%s,%s)",
                     (report, purchase, payload["project_id"], payload_hash, Jsonb(result)))
        return {"report_id": report, "result": result}


def report(issuer: str, subject: str, report_id: str) -> dict:
    # Purchased historical reports remain accessible after refund; no new evaluation is granted.
    with _connect() as conn:
        conn.row_factory = dict_row
        row = conn.execute("""SELECT r.result FROM vida_commerce.reports r JOIN vida_commerce.entitlements e
            ON e.provider_id=r.provider_id JOIN vida_commerce.orders o ON o.id=e.order_id
            WHERE r.id=%s AND o.issuer=%s AND o.subject=%s""", (report_id, issuer, subject)).fetchone()
    if not row:
        raise CommerceError("REPORT_NOT_FOUND")
    return row["result"]
