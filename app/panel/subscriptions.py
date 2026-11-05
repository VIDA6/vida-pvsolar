"""Three VIDA AI plans. Quota is enforced on the server for every paid tool."""
from __future__ import annotations

import sqlite3
from datetime import timedelta

from .db import add_days, iso, parse_iso, read, transaction, utcnow
from .errors import PanelError
from .security import audit, is_admin, new_token

PLAN_KEYS = ("monthly", "annual", "lifetime")


def plans() -> list[dict]:
    with read() as connection:
        rows = connection.execute(
            "SELECT * FROM plan_settings ORDER BY CASE plan_key "
            "WHEN 'monthly' THEN 1 WHEN 'annual' THEN 2 ELSE 3 END"
        ).fetchall()
    return [_plan_dict(row) for row in rows]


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
    with transaction() as connection:
        current = get_plan(connection, plan_key)
        irr = current["price_irr"] if price_irr is None else price_irr
        quota = current["quota_limit"] if quota_limit is None else quota_limit
        if irr is not None and (not isinstance(irr, int) or isinstance(irr, bool) or irr <= 0):
            raise PanelError(422, "PRICE_INVALID", "قیمت ریالی باید عدد صحیح مثبت به ریال باشد.")
        if not isinstance(quota, int) or isinstance(quota, bool) or quota < 0 or quota > 1_000_000:
            raise PanelError(422, "QUOTA_INVALID", "سهمیه مصرف معتبر نیست.")
        connection.execute(
            """
            UPDATE plan_settings
            SET price_irr = ?, quota_limit = ?, updated_at = ?
            WHERE plan_key = ?
            """,
            (irr, quota, iso(), plan_key),
        )
        audit(
            "plan_settings",
            "updated",
            actor_user_id=actor_id,
            detail={"plan": plan_key, "price_irr": irr, "quota_limit": quota},
            connection=connection,
        )
        row = get_plan(connection, plan_key)
        return _plan_dict(row)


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
    """Commit expiry and lifetime fair-use rollover before a request can fail."""
    with transaction() as connection:
        _refresh(connection, user_id)


def subscription_view(user, *, connection: sqlite3.Connection | None = None) -> dict:
    if is_admin(user):
        return {
            "active": True,
            "unlimited": True,
            "status": "active",
            "plan_key": "admin",
            "plan_name_fa": "دسترسی مدیریتی",
            "activated_at": None,
            "expires_at": None,
            "lifetime": True,
            "quota_used": 0,
            "quota_limit": None,
            "quota_remaining": None,
            "source": "admin",
            "fair_use_note": "مدیر اصلی بدون سهمیه پولی از ابزارهای متصل استفاده می‌کند.",
        }

    def build(conn: sqlite3.Connection) -> dict:
        row = _active_row(conn, user["id"])
        if row is None:
            return {
                "active": False,
                "unlimited": False,
                "status": "none",
                "plan_key": None,
                "plan_name_fa": None,
                "activated_at": None,
                "expires_at": None,
                "lifetime": False,
                "quota_used": 0,
                "quota_limit": 0,
                "quota_remaining": 0,
                "source": None,
                "fair_use_note": None,
                "reason": "SUBSCRIPTION_REQUIRED",
            }
        plan = get_plan(conn, row["plan_key"])
        remaining = max(0, plan["quota_limit"] - row["quota_used"])
        return {
            "active": True,
            "unlimited": False,
            "status": "active",
            "id": row["id"],
            "plan_key": row["plan_key"],
            "plan_name_fa": plan["name_fa"],
            "activated_at": row["activated_at"],
            "expires_at": row["expires_at"],
            "lifetime": plan["duration_days"] is None,
            "quota_used": row["quota_used"],
            "quota_limit": plan["quota_limit"],
            "quota_remaining": remaining,
            "quota_exhausted": remaining <= 0,
            "source": row["source"],
            "fair_use_note": plan["fair_use_note"],
            "quota_period_start": row["quota_period_start"],
            "quota_period_end": row["quota_period_end"],
        }

    if connection is not None:
        return build(connection)
    with transaction() as owned:
        return build(owned)


def require_paid_tool(user, connection: sqlite3.Connection) -> dict:
    view = subscription_view(user, connection=connection)
    if not view["active"]:
        raise PanelError(403, "SUBSCRIPTION_REQUIRED", "برای ابزارهای مهندسی متصل، اشتراک فعال لازم است.")
    if view.get("quota_exhausted"):
        raise PanelError(403, "QUOTA_EXHAUSTED", "سهمیه این دوره تمام شده است.")
    return view


def charge(connection: sqlite3.Connection, user, tool_key: str) -> str | None:
    view = require_paid_tool(user, connection)
    subscription_id = view.get("id")
    charged = 0
    if subscription_id:
        plan = get_plan(connection, view["plan_key"])
        updated = connection.execute(
            """
            UPDATE subscriptions
            SET quota_used = quota_used + 1, updated_at = ?
            WHERE id = ? AND status = 'active' AND quota_used < ?
            """,
            (iso(), subscription_id, plan["quota_limit"]),
        )
        if updated.rowcount != 1:
            raise PanelError(403, "QUOTA_EXHAUSTED", "سهمیه این دوره تمام شده است.")
        charged = 1
    connection.execute(
        """
        INSERT INTO usage_events (id, user_id, tool_key, quota_charged, created_at, subscription_id)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (new_token(), user["id"], tool_key, charged, iso(), subscription_id),
    )
    return subscription_id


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
    with transaction() as connection:
        user = connection.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if user is None:
            raise PanelError(404, "USER_NOT_FOUND", "کاربر پیدا نشد.")
        subscription_id = activate(
            connection,
            user_id=user_id,
            plan_key=plan_key,
            source="trial",
            payment_id=None,
        )
        audit(
            "subscription_grant",
            "trial",
            actor_user_id=actor_id,
            detail={"user_id": user_id, "plan": plan_key, "subscription_id": subscription_id},
            connection=connection,
        )
        return subscription_id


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
    if not isinstance(days, int) or isinstance(days, bool) or not 1 <= days <= 3650:
        raise PanelError(422, "EXTENSION_INVALID", "مدت تمدید معتبر نیست.")
    with transaction() as connection:
        row = connection.execute(
            "SELECT * FROM subscriptions WHERE id = ?",
            (subscription_id,),
        ).fetchone()
        if row is None:
            raise PanelError(404, "SUBSCRIPTION_NOT_FOUND", "اشتراک پیدا نشد.")
        if row["expires_at"] is None:
            raise PanelError(409, "LIFETIME_HAS_NO_EXPIRY", "اشتراک مادام‌العمر تاریخ انقضا ندارد.")
        base = parse_iso(row["expires_at"])
        now = utcnow()
        if base < now:
            base = now
        expires = iso(base + timedelta(days=days))
        connection.execute(
            """
            UPDATE subscriptions
            SET status = 'active', expires_at = ?, updated_at = ?
            WHERE id = ?
            """,
            (expires, iso(now), subscription_id),
        )
        audit(
            "subscription_extend",
            "extended",
            actor_user_id=actor_id,
            detail={"subscription_id": subscription_id, "days": days},
            connection=connection,
        )
