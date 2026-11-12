"""Free VIDA access with historical billing records retained for audit."""
from __future__ import annotations

import sqlite3
from datetime import timedelta

from .db import add_days, iso, parse_iso, read, transaction, utcnow
from .errors import PanelError
from .security import audit, is_admin, new_token

PLAN_KEYS = ("monthly", "annual", "lifetime")


def plans() -> list[dict]:
    """No purchasable plans are offered."""
    return []


def _plan_dict(row: sqlite3.Row) -> dict:
    # Numeric amounts historically stored as EUR match the approved USD list
    # ($9.99 / $99 / $299). Keep price_eur for compatibility; expose USD for UI.
    price_text = str(row["price_eur"])
    keys = row.keys()
    price_usd = row["price_usd"] if "price_usd" in keys and row["price_usd"] else price_text
    return {
        "key": row["plan_key"],
        "name": row["name"],
        "name_fa": row["name_fa"],
        "price_eur": row["price_eur"],
        "price_usd": price_usd,
        "price_irr": row["price_irr"],
        "currency_display": "USD",
        "duration_days": row["duration_days"],
        "quota_limit": row["quota_limit"],
        "fair_use_note": row["fair_use_note"],
        "lifetime": row["duration_days"] is None,
        # New UI catalog deliberately excludes the legacy $79 one-time commerce SKU.
        "visible_in_vida_ai_ui": True,
    }


def get_plan(connection: sqlite3.Connection, plan_key: str) -> sqlite3.Row:
    if plan_key not in PLAN_KEYS:
        raise PanelError(422, "PLAN_INVALID", "فقط سه اشتراک ماهانه، سالانه و مادام‌العمر وجود دارد.")
    row = connection.execute(
        "SELECT * FROM plan_settings WHERE plan_key = ?",
        (plan_key,),
    ).fetchone()
    if row is None:
        raise PanelError(500, "PLAN_MISSING", "تنظیمات اشتراک در پایگاه داده پیدا نشد.")
    return row


def update_plan(plan_key: str, *, price_irr: int | None, quota_limit: int | None, actor_id: str) -> dict:
    raise PanelError(410, "BILLING_RETIRED", "ویدا رایگان است؛ خرید یا تمدید اشتراک لازم نیست.")


def _refresh(connection: sqlite3.Connection, user_id: str) -> None:
    now = utcnow()
    stamp = iso(now)
    connection.execute(
        """
        UPDATE subscriptions
        SET status = 'expired', updated_at = ?
        WHERE user_id = ? AND status = 'active' AND expires_at IS NOT NULL AND expires_at <= ?
        """,
        (stamp, user_id, stamp),
    )
    rows = connection.execute(
        """
        SELECT * FROM subscriptions
        WHERE user_id = ? AND status = 'active' AND plan_key = 'lifetime'
        """,
        (user_id,),
    ).fetchall()
    for row in rows:
        end_raw = row["quota_period_end"]
        if not end_raw or end_raw > stamp:
            continue
        start = parse_iso(end_raw)
        end = add_days(start, 365)
        while iso(end) <= stamp:
            start = end
            end = add_days(start, 365)
        connection.execute(
            """
            UPDATE subscriptions
            SET quota_used = 0, quota_period_start = ?, quota_period_end = ?, updated_at = ?
            WHERE id = ?
            """,
            (iso(start), iso(end), stamp, row["id"]),
        )


def _active_row(connection: sqlite3.Connection, user_id: str) -> sqlite3.Row | None:
    _refresh(connection, user_id)
    return connection.execute(
        """
        SELECT * FROM subscriptions
        WHERE user_id = ? AND status = 'active'
        ORDER BY activated_at DESC
        LIMIT 1
        """,
        (user_id,),
    ).fetchone()


def sync_user(user_id: str) -> None:
    """Compatibility hook: access no longer depends on subscription expiry."""
    return None


def subscription_view(user, *, connection: sqlite3.Connection | None = None) -> dict:
    """All authenticated panel users have free access; never alter legacy purchases."""
    return {
        "active": True, "unlimited": True, "status": "active",
        "plan_key": "free", "plan_name_fa": "دسترسی رایگان",
        "activated_at": None, "expires_at": None, "lifetime": True,
        "quota_used": 0, "quota_limit": None, "quota_remaining": None,
        "quota_exhausted": False, "source": "free",
        "fair_use_note": "امکانات ویدا رایگان است؛ محدودیت‌های فنی اجرای امن برقرارند.",
    }


def require_paid_tool(user, connection: sqlite3.Connection) -> dict:
    """Compatibility name; session/ownership checks remain at their boundaries."""
    return subscription_view(user, connection=connection)


def charge(connection: sqlite3.Connection, user, tool_key: str) -> str | None:
    """Record usage without charging or modifying a subscription."""
    connection.execute(
        "INSERT INTO usage_events (id, user_id, tool_key, quota_charged, created_at, subscription_id) "
        "VALUES (?, ?, ?, 0, ?, NULL)",
        (new_token(), user["id"], tool_key, iso()),
    )
    return None


def note_reference_use(connection: sqlite3.Connection, user, tool_key: str) -> None:
    """Record a read-only lookup. An active subscription is required; calculation quota is not spent."""
    view = subscription_view(user, connection=connection)
    if not view["active"]:
        raise PanelError(
            403,
            "SUBSCRIPTION_REQUIRED",
            "برای این مراجعه، اشتراک فعال لازم است. سهمیه محاسبه کم نشده است.",
        )
    connection.execute(
        """
        INSERT INTO usage_events (id, user_id, tool_key, quota_charged, created_at, subscription_id)
        VALUES (?, ?, ?, 0, ?, ?)
        """,
        (new_token(), user["id"], tool_key, iso(), view.get("id")),
    )


def _supersede(connection: sqlite3.Connection, user_id: str) -> None:
    connection.execute(
        """
        UPDATE subscriptions
        SET status = 'superseded', updated_at = ?
        WHERE user_id = ? AND status = 'active'
        """,
        (iso(), user_id),
    )


def activate(
    connection: sqlite3.Connection,
    *,
    user_id: str,
    plan_key: str,
    source: str,
    payment_id: str | None,
) -> str:
    plan = get_plan(connection, plan_key)
    now = utcnow()
    expires = None if plan["duration_days"] is None else iso(add_days(now, int(plan["duration_days"])))
    period_end = iso(add_days(now, 365)) if plan["duration_days"] is None else expires
    _supersede(connection, user_id)
    subscription_id = new_token()
    connection.execute(
        """
        INSERT INTO subscriptions (
            id, user_id, plan_key, status, activated_at, expires_at, quota_used,
            quota_period_start, quota_period_end, source, payment_id, created_at, updated_at
        ) VALUES (?, ?, ?, 'active', ?, ?, 0, ?, ?, ?, ?, ?, ?)
        """,
        (
            subscription_id,
            user_id,
            plan_key,
            iso(now),
            expires,
            iso(now),
            period_end,
            source,
            payment_id,
            iso(now),
            iso(now),
        ),
    )
    return subscription_id


def grant_trial(actor_id: str, user_id: str, plan_key: str) -> str:
    raise PanelError(410, "BILLING_RETIRED", "ویدا رایگان است؛ خرید یا تمدید اشتراک لازم نیست.")


def cancel_subscription(actor_id: str, subscription_id: str) -> None:
    with transaction() as connection:
        row = connection.execute(
            "SELECT * FROM subscriptions WHERE id = ?",
            (subscription_id,),
        ).fetchone()
        if row is None:
            raise PanelError(404, "SUBSCRIPTION_NOT_FOUND", "اشتراک پیدا نشد.")
        connection.execute(
            "UPDATE subscriptions SET status = 'cancelled', updated_at = ? WHERE id = ?",
            (iso(), subscription_id),
        )
        audit(
            "subscription_cancel",
            "cancelled",
            actor_user_id=actor_id,
            detail={"subscription_id": subscription_id},
            connection=connection,
        )


def extend_subscription(actor_id: str, subscription_id: str, days: int) -> None:
    raise PanelError(410, "BILLING_RETIRED", "ویدا رایگان است؛ خرید یا تمدید اشتراک لازم نیست.")
