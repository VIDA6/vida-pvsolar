"""ZarinPal (IRR) and YekPay (EUR) checkout.

Real subscription activation happens only when VIDA_PANEL_PAYMENT_MODE=live,
the merchant credential is present, and the gateway verification call succeeds
on the server. Sandbox or unconfigured results never become a live payment and
never activate a subscription. A repeated verification of the same authority
cannot create a second subscription.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from decimal import Decimal

import httpx

from . import settings
from .db import iso, read, transaction
from .errors import PanelError
from .security import audit, new_token
from .subscriptions import activate, get_plan

ZARINPAL_REQUEST = "https://payment.zarinpal.com/pg/v4/payment/request.json"
ZARINPAL_VERIFY = "https://payment.zarinpal.com/pg/v4/payment/verify.json"
ZARINPAL_START = "https://payment.zarinpal.com/pg/StartPay/"


@dataclass
class Verification:
    ok: bool
    already_verified: bool = False
    gateway_ref: str | None = None
    failure_reason: str | None = None
    paid_amount_minor: int | None = None


def post_json(url: str, payload: dict) -> dict:
    response = httpx.post(url, json=payload, timeout=20)
    response.raise_for_status()
    body = response.json()
    if not isinstance(body, dict):
        raise PanelError(502, "GATEWAY_INVALID", "پاسخ درگاه قابل استفاده نبود.")
    return body


def gateway_ready(gateway: str) -> bool:
    if settings.payment_mode() != "live":
        return False
    if gateway == "zarinpal":
        return bool(settings.zarinpal_merchant_id())
    if gateway == "yekpay":
        return bool(settings.yekpay_merchant_id())
    return False


def payment_status() -> dict:
    mode = settings.payment_mode()
    return {
        "mode": mode,
        "live_enabled": settings.live_payments_open(),
        "gateways": {
            "zarinpal": {
                "configured": bool(settings.zarinpal_merchant_id()),
                "checkout_enabled": gateway_ready("zarinpal"),
                "currency": "IRR",
                "reason_fa": _gateway_reason("zarinpal"),
            },
            "yekpay": {
                "configured": bool(settings.yekpay_merchant_id()),
                "checkout_enabled": gateway_ready("yekpay"),
                "currency": "EUR",
                "reason_fa": _gateway_reason("yekpay"),
            },
        },
    }


def _gateway_reason(gateway: str) -> str:
    if settings.payment_mode() != "live":
        return "پرداخت واقعی تا ارائه اطلاعات معتبر درگاه و انتخاب حالت live غیرفعال است."
    if gateway == "zarinpal" and not settings.zarinpal_merchant_id():
        return "شناسه پذیرنده زرین‌پال تنظیم نشده است."
    if gateway == "yekpay" and not settings.yekpay_merchant_id():
        return "شناسه پذیرنده یک‌پی تنظیم نشده است."
    if gateway == "zarinpal":
        return "پرداخت ریالی پس از تعیین قیمت ریالی توسط مدیر قابل شروع است."
    return "پرداخت یورویی از طریق یک‌پی آماده پیکربندی است."


def _eur_cents(price_eur: str) -> int:
    cents = int((Decimal(price_eur) * 100).to_integral_value())
    if cents <= 0:
        raise PanelError(500, "PRICE_INVALID", "قیمت یورویی اشتراک نامعتبر است.")
    return cents


def _billing(gateway: str, billing: dict | None) -> dict | None:
    if gateway != "yekpay":
        return None
    required = ("first_name", "last_name", "mobile", "address", "postal_code", "country", "city")
    data = billing or {}
    cleaned = {}
    for key in required:
        value = str(data.get(key) or "").strip()
        if not value or len(value) > 200 or any(ord(ch) < 32 for ch in value):
            raise PanelError(422, "BILLING_REQUIRED", "برای پرداخت یورویی، مشخصات صورتحساب یک‌پی لازم است.")
        cleaned[key] = value
    return cleaned


def start_checkout(
    user,
    *,
    plan_key: str,
    gateway: str,
    idempotency_key: str,
    billing: dict | None,
    callback_base: str,
) -> dict:
    if gateway not in {"zarinpal", "yekpay"}:
        raise PanelError(422, "GATEWAY_INVALID", "درگاه پرداخت شناخته نشد.")
    if not gateway_ready(gateway):
        raise PanelError(503, "PAYMENTS_DISABLED", _gateway_reason(gateway))
    key = idempotency_key.strip()
    if len(key) < 16 or len(key) > 80 or any(ch.isspace() for ch in key):
        raise PanelError(422, "IDEMPOTENCY_INVALID", "کلید یکتای پرداخت معتبر نیست.")
    profile = _billing(gateway, billing)
    with transaction() as connection:
        existing = connection.execute(
            "SELECT * FROM transactions WHERE idempotency_key = ?",
            (key,),
        ).fetchone()
        if existing is not None:
            if existing["user_id"] != user["id"] or existing["plan_key"] != plan_key or existing["gateway"] != gateway:
                raise PanelError(409, "IDEMPOTENCY_CONFLICT", "این کلید پرداخت برای درخواست دیگری استفاده شده است.")
            return _checkout_body(existing)
        plan = get_plan(connection, plan_key)
        if gateway == "zarinpal":
            if plan["price_irr"] is None:
                raise PanelError(409, "IRR_PRICE_NOT_SET", "قیمت ریالی این اشتراک هنوز توسط مدیر تعیین نشده است.")
            amount = int(plan["price_irr"])
            currency = "IRR"
        else:
            amount = _eur_cents(plan["price_eur"])
            currency = "EUR"
        tx_id = new_token()
        now = iso()
        connection.execute(
            """
            INSERT INTO transactions (
                id, user_id, plan_key, gateway, amount_minor, currency, status,
                settlement_mode, idempotency_key, billing_json, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, 'pending', 'live', ?, ?, ?, ?)
            """,
            (
                tx_id,
                user["id"],
                plan_key,
                gateway,
                amount,
                currency,
                key,
                json.dumps(profile, ensure_ascii=False) if profile else None,
                now,
                now,
            ),
        )
        authority, redirect = _request_gateway(
            gateway,
            amount=amount,
            currency=currency,
            order_id=tx_id,
            description=f"VIDA AI {plan['name']}",
            callback_url=f"{callback_base}/panel/api/payments/{gateway}/callback",
            email=user["email"],
            billing=profile,
        )
        connection.execute(
            "UPDATE transactions SET authority = ?, updated_at = ? WHERE id = ?",
            (authority, iso(), tx_id),
        )
        audit(
            "payment_checkout",
            "started",
            actor_user_id=user["id"],
            detail={"gateway": gateway, "plan": plan_key, "transaction_id": tx_id},
            connection=connection,
        )
        row = connection.execute("SELECT * FROM transactions WHERE id = ?", (tx_id,)).fetchone()
        body = _checkout_body(row)
        body["redirect_url"] = redirect
        return body


def _checkout_body(row) -> dict:
    return {
        "transaction_id": row["id"],
        "status": row["status"],
        "settlement_mode": row["settlement_mode"],
        "gateway": row["gateway"],
        "plan_key": row["plan_key"],
        "redirect_url": None,
        "subscription_id": row["subscription_id"],
    }


def _yekpay_base() -> str:
    return settings._raw("VIDA_YEKPAY_API_BASE", "https://gate.yekpay.com").rstrip("/")


def _request_gateway(gateway: str, **kwargs) -> tuple[str, str]:
    if gateway == "zarinpal":
        body = post_json(
            ZARINPAL_REQUEST,
            {
                "merchant_id": settings.zarinpal_merchant_id(),
                "amount": kwargs["amount"],
                "callback_url": kwargs["callback_url"],
                "description": kwargs["description"][:250],
                "metadata": {"email": kwargs["email"]},
            },
        )
        data = body.get("data") or {}
        authority = str(data.get("authority") or "")
        if data.get("code") != 100 or not authority:
            raise PanelError(502, "GATEWAY_REJECTED", "زرین‌پال درخواست پرداخت را نپذیرفت.")
        return authority, ZARINPAL_START + authority
    billing = kwargs["billing"] or {}
    amount = f"{Decimal(kwargs['amount']) / Decimal(100):.2f}"
    body = post_json(
        _yekpay_base() + "/api/payment/request",
        {
            "merchantId": settings.yekpay_merchant_id(),
            "fromCurrencyCode": 978,
            "toCurrencyCode": 978,
            "email": kwargs["email"],
            "mobile": billing["mobile"],
            "firstName": billing["first_name"],
            "lastName": billing["last_name"],
            "address": billing["address"],
            "postalCode": billing["postal_code"],
            "country": billing["country"],
            "city": billing["city"],
            "description": kwargs["description"][:250],
            "amount": amount,
            "orderNumber": kwargs["order_id"][:40],
            "callback": kwargs["callback_url"],
        },
    )
    authority = str(body.get("Authority") or body.get("authority") or "")
    code = body.get("Code", body.get("code"))
    if str(code) != "100" or not authority:
        raise PanelError(502, "GATEWAY_REJECTED", "یک‌پی درخواست پرداخت را نپذیرفت.")
    return authority, _yekpay_base() + "/api/payment/start/" + authority


def verify_with_gateway(gateway: str, authority: str, amount_minor: int) -> Verification:
    if gateway == "zarinpal":
        body = post_json(
            ZARINPAL_VERIFY,
            {
                "merchant_id": settings.zarinpal_merchant_id(),
                "amount": amount_minor,
                "authority": authority,
            },
        )
        data = body.get("data") or {}
        code = data.get("code")
        if code in (100, 101):
            return Verification(
                ok=True,
                already_verified=code == 101,
                gateway_ref=str(data.get("ref_id") or "") or None,
                paid_amount_minor=amount_minor,
            )
        return Verification(ok=False, failure_reason=f"ZARINPAL_{code or 'FAILED'}")
    body = post_json(
        _yekpay_base() + "/api/payment/verify",
        {"merchantId": settings.yekpay_merchant_id(), "authority": authority},
    )
    code = str(body.get("Code", body.get("code")))
    if code == "100":
        return Verification(ok=True, gateway_ref=authority, paid_amount_minor=amount_minor)
    if code == "-9":
        return Verification(
            ok=True,
            already_verified=True,
            gateway_ref=authority,
            paid_amount_minor=amount_minor,
        )
    return Verification(ok=False, failure_reason=f"YEKPAY_{code}")


def apply_verification(
    *,
    gateway: str,
    authority: str,
    verification: Verification,
    mode: str,
) -> dict:
    """Settle one stored authority. Live activation requires live mode in the environment."""
    effective = mode if mode == "live" and settings.payment_mode() == "live" else "sandbox"
    with transaction() as connection:
        row = connection.execute(
            "SELECT * FROM transactions WHERE gateway = ? AND authority = ?",
            (gateway, authority),
        ).fetchone()
        if row is None:
            audit(
                "payment_verify",
                "unknown_authority",
                detail={"gateway": gateway},
                connection=connection,
            )
            raise PanelError(404, "PAYMENT_NOT_FOUND", "تراکنش متناظر با این پرداخت پیدا نشد.")
        if row["status"] == "verified_live" and row["subscription_id"]:
            return _settled(row, created=False)
        if row["status"] in {"verified_sandbox", "failed", "verified_live"}:
            return _settled(row, created=False)
        if not verification.ok:
            _fail(connection, row["id"], verification.failure_reason or "VERIFICATION_FAILED")
            failed = connection.execute("SELECT * FROM transactions WHERE id = ?", (row["id"],)).fetchone()
            return _settled(failed, created=False)
        if verification.paid_amount_minor != row["amount_minor"]:
            _fail(connection, row["id"], "AMOUNT_MISMATCH")
            audit("payment_verify", "amount_mismatch", actor_user_id=row["user_id"], connection=connection)
            failed = connection.execute("SELECT * FROM transactions WHERE id = ?", (row["id"],)).fetchone()
            return _settled(failed, created=False)
        if effective != "live":
            connection.execute(
                """
                UPDATE transactions
                SET status = 'verified_sandbox', settlement_mode = 'sandbox',
                    gateway_ref = ?, verified_at = ?, updated_at = ?, failure_reason = NULL
                WHERE id = ? AND status = 'pending'
                """,
                (verification.gateway_ref, iso(), iso(), row["id"]),
            )
            audit(
                "payment_verify",
                "sandbox_not_activated",
                actor_user_id=row["user_id"],
                detail={"transaction_id": row["id"]},
                connection=connection,
            )
            settled = connection.execute("SELECT * FROM transactions WHERE id = ?", (row["id"],)).fetchone()
            return _settled(settled, created=False)
        subscription_id = activate(
            connection,
            user_id=row["user_id"],
            plan_key=row["plan_key"],
            source="payment",
            payment_id=row["id"],
        )
        updated = connection.execute(
            """
            UPDATE transactions
            SET status = 'verified_live', settlement_mode = 'live', gateway_ref = ?,
                subscription_id = ?, verified_at = ?, updated_at = ?, failure_reason = NULL
            WHERE id = ? AND status = 'pending'
            """,
            (verification.gateway_ref, subscription_id, iso(), iso(), row["id"]),
        )
        if updated.rowcount != 1:
            current = connection.execute("SELECT * FROM transactions WHERE id = ?", (row["id"],)).fetchone()
            return _settled(current, created=False)
        audit(
            "payment_verify",
            "activated",
            actor_user_id=row["user_id"],
            detail={"transaction_id": row["id"], "subscription_id": subscription_id},
            connection=connection,
        )
        settled = connection.execute("SELECT * FROM transactions WHERE id = ?", (row["id"],)).fetchone()
        return _settled(settled, created=True)


def _fail(connection, tx_id: str, reason: str) -> None:
    connection.execute(
        """
        UPDATE transactions
        SET status = 'failed', failure_reason = ?, updated_at = ?
        WHERE id = ? AND status = 'pending'
        """,
        (reason[:200], iso(), tx_id),
    )


def _settled(row, *, created: bool) -> dict:
    return {
        "transaction_id": row["id"],
        "status": row["status"],
        "settlement_mode": row["settlement_mode"],
        "subscription_id": row["subscription_id"],
        "created_subscription": created and row["status"] == "verified_live",
        "plan_key": row["plan_key"],
        "gateway": row["gateway"],
    }


def handle_callback(gateway: str, authority: str, reported_ok: bool) -> dict:
    if settings.payment_mode() != "live" or not gateway_ready(gateway):
        audit("payment_callback", "ignored_not_live", detail={"gateway": gateway})
        raise PanelError(503, "PAYMENTS_DISABLED", "تأیید پرداخت واقعی در این محیط فعال نیست.")
    if not authority:
        raise PanelError(422, "AUTHORITY_REQUIRED", "شناسه پرداخت دریافت نشد.")
    with read() as connection:
        row = connection.execute(
            "SELECT * FROM transactions WHERE gateway = ? AND authority = ?",
            (gateway, authority),
        ).fetchone()
    if row is None:
        audit("payment_callback", "unknown_authority", detail={"gateway": gateway})
        raise PanelError(404, "PAYMENT_NOT_FOUND", "تراکنش متناظر با این پرداخت پیدا نشد.")
    if not reported_ok:
        with transaction() as connection:
            _fail(connection, row["id"], "GATEWAY_REPORTED_FAILURE")
            audit("payment_callback", "failed", actor_user_id=row["user_id"], connection=connection)
            failed = connection.execute("SELECT * FROM transactions WHERE id = ?", (row["id"],)).fetchone()
        return _settled(failed, created=False)
    verification = verify_with_gateway(gateway, authority, int(row["amount_minor"]))
    return apply_verification(
        gateway=gateway,
        authority=authority,
        verification=verification,
        mode="live",
    )


def list_transactions(user_id: str) -> list[dict]:
    with read() as connection:
        rows = connection.execute(
            """
            SELECT id, plan_key, gateway, amount_minor, currency, status, settlement_mode,
                   subscription_id, created_at, verified_at, failure_reason
            FROM transactions
            WHERE user_id = ?
            ORDER BY created_at DESC
            LIMIT 100
            """,
            (user_id,),
        ).fetchall()
    return [dict(row) for row in rows]
