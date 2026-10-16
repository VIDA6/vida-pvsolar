"""Process signature-verified Expert events. API remains authorization authority."""
from __future__ import annotations
import re
from .whop_postgres import _connect, _record

EXPERT_PRODUCT_ID = "prod_XmqLVW2UqjUuL"
ACTIVE_EVENTS = {"membership.activated", "membership.updated"}
INACTIVE_EVENTS = {"membership.deactivated", "payment.refunded", "refund.created"}


def expert_event_state(event: dict) -> tuple[str, str | None]:
    kind = event.get("type")
    if kind not in ACTIVE_EVENTS | INACTIVE_EVENTS:
        return "ignored_unsupported", None
    data = event.get("data")
    if not isinstance(data, dict):
        return "ignored_invalid", None
    membership = data.get("membership") if isinstance(data.get("membership"), dict) else data
    product = membership.get("product") or data.get("product")
    if not isinstance(product, dict):
        return "ignored_invalid", None
    if product.get("id") != EXPERT_PRODUCT_ID:
        return "ignored_other_product", None
    user = membership.get("user") or data.get("user")
    uid = user.get("id") if isinstance(user, dict) else None
    if not isinstance(uid, str) or not re.fullmatch(r"user_[A-Za-z0-9_]{1,128}", uid):
        return "ignored_invalid", None
    if kind in INACTIVE_EVENTS:
        return "expert_inactive", uid
    return ("expert_active" if membership.get("status") in {"active", "trialing"}
            else "expert_inactive"), uid


def process_expert_delivery(*, event: dict, event_id: str, raw_body: bytes) -> str:
    state, _ = expert_event_state(event)
    with _connect() as conn, conn.cursor() as cur:
        recorded = _record(cur, event_id=event_id, event=event, raw_body=raw_body)
        if recorded != "duplicate":
            cur.execute("UPDATE vida_billing.whop_events SET state=%s,processed_at=now() WHERE event_id=%s",
                        (state, event_id))
    return state


def expert_revoked(user_id: str) -> bool:
    """A processed signed deactivation/refund fails closed until a later activation.

    This is a denial overlay only; active events alone never bypass the live API.
    Duplicate delivery does not advance processed_at.
    """
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT state FROM vida_billing.whop_events
            WHERE state IN ('expert_active','expert_inactive')
              AND COALESCE(raw_body #>> '{data,membership,user,id}',
                           raw_body #>> '{data,user,id}') = %s
            ORDER BY processed_at DESC,event_id DESC LIMIT 1""", (user_id,))
        row = cur.fetchone()
    return bool(row and row[0] == 'expert_inactive')
