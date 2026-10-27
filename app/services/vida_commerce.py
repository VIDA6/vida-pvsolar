"""Whop commerce domain. Auth0 remains the only application identity provider.

No checkout redirect, client price, email, or webhook body is an access grant.
The transport and durable repository are deliberately separate from this policy.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import os
import re
from urllib.parse import urlsplit

import httpx


class CommerceError(ValueError):
    pass


@dataclass(frozen=True)
class Plan:
    key: str
    id: str
    price: Decimal
    period: int | None
    trial: int


def plans() -> dict[str, Plan]:
    return {
        "one_time": Plan("one_time", os.getenv("VIDA_WHOP_SINGLE_PLAN_ID", "plan_V0QyqJg4uwHY9"), Decimal("79"), None, 0),
        "monthly": Plan("monthly", os.getenv("VIDA_WHOP_MONTHLY_PLAN_ID", "plan_sq5cKY5oz0NNZ"), Decimal("9.99"), 30, 7),
        "annual": Plan("annual", os.getenv("VIDA_WHOP_ANNUAL_PLAN_ID", "plan_ndfC5jqj1rIPk"), Decimal("99"), 365, 7),
    }


def enabled() -> bool:
    return os.getenv("VIDA_COMMERCE_ENABLED", "").lower() == "true"


def identity(principal) -> tuple[str, str]:
    if (not principal or getattr(principal, "auth_type", "") != "oidc"
            or not principal.issuer or not principal.subject):
        raise CommerceError("VERIFIED_AUTH0_REQUIRED")
    return principal.issuer, principal.subject


def money(value) -> Decimal:
    try:
        number = Decimal(str(value))
        if not number.is_finite() or number < 0:
            raise ValueError
        return number
    except (InvalidOperation, TypeError, ValueError):
        raise CommerceError("INVALID_PROVIDER_AMOUNT") from None


def resource_id(value, prefix: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(prefix + r"_[A-Za-z0-9]{1,128}", value):
        raise CommerceError("INVALID_PROVIDER_ID")
    return value


def nested_id(data: dict, key: str) -> str | None:
    value = data.get(key)
    return value.get("id") if isinstance(value, dict) else None


def whop_url(value: str, prefix: str) -> str:
    parsed = urlsplit(value)
    if (parsed.scheme != "https" or parsed.netloc != "whop.com"
            or not parsed.path.startswith(prefix) or parsed.username or parsed.password):
        raise CommerceError("INVALID_PROVIDER_URL")
    return value


def timestamp(value) -> datetime:
    if not isinstance(value, str):
        raise CommerceError("PROVIDER_PERIOD_REQUIRED")
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if result.tzinfo is None:
            raise ValueError
        return result.astimezone(timezone.utc)
    except ValueError:
        raise CommerceError("INVALID_PROVIDER_PERIOD") from None


def verify_plan(plan: Plan, data: dict, company: str) -> str:
    """Exact prices, no intro fee/FX pricing, seven-day trials, no split pay."""
    resource_id(plan.id, "plan")
    if (data.get("id") != plan.id or nested_id(data, "account") != company
            or data.get("currency") != "usd"
            or data.get("plan_type") != ("one_time" if plan.key == "one_time" else "renewal")
            or data.get("billing_period") != plan.period
            or data.get("trial_period_days") not in ({None, 0} if not plan.trial else {plan.trial})
            or data.get("adaptive_pricing_enabled") is not False
            or data.get("release_method") != "buy_now"
            or data.get("split_pay_required_payments") not in (None, 0)
            or money(data.get("initial_price")) != (plan.price if plan.key == "one_time" else Decimal(0))
            or money(data.get("renewal_price")) != (Decimal(0) if plan.key == "one_time" else plan.price)):
        raise CommerceError("WHOP_PLAN_MISMATCH:" + plan.key)
    return resource_id(nested_id(data, "product"), "prod")


class Whop:
    """Fixed API origin, no redirect following or secret-bearing diagnostic errors."""
    def __init__(self):
        self.key = os.getenv("VIDA_WHOP_API_KEY", "")
        self.company = resource_id(os.getenv("VIDA_WHOP_COMPANY_ID", ""), "biz")
        if not self.key:
            raise CommerceError("WHOP_API_NOT_CONFIGURED")

    def request(self, method: str, path: str, payload=None) -> dict:
        try:
            with httpx.Client(timeout=8, follow_redirects=False) as client:
                with client.stream(method, "https://api.whop.com/api/v1/" + path,
                    headers={"Authorization": "Bearer " + self.key, "Accept": "application/json"},
                    json=payload) as response:
                    if response.status_code not in (200, 201):
                        raise CommerceError("WHOP_API_UNAVAILABLE")
                    raw = bytearray()
                    for chunk in response.iter_bytes():
                        raw.extend(chunk)
                        if len(raw) > 1024 * 1024:
                            raise CommerceError("WHOP_RESPONSE_TOO_LARGE")
                    import json
                    data = json.loads(raw)
            if not isinstance(data, dict):
                raise CommerceError("WHOP_INVALID_RESPONSE")
            return data
        except (httpx.HTTPError, ValueError) as exc:
            if isinstance(exc, CommerceError):
                raise
            raise CommerceError("WHOP_API_UNAVAILABLE") from None

    def retrieve(self, kind: str, id: str) -> dict:
        prefix = {"variants": "plan", "memberships": "mem", "payments": "pay", "refunds": "rf"}[kind]
        resource_id(id, prefix)
        data = self.request("GET", kind + "/" + id)
        if data.get("id") != id:
            raise CommerceError("WHOP_RESOURCE_MISMATCH")
        return data

    def membership_payments(self, membership_id: str) -> list[dict]:
        from urllib.parse import urlencode
        resource_id(membership_id, "mem")
        result = []
        cursor = None
        for _ in range(10):
            query = {"query": membership_id, "account_id": self.company, "first": 100,
                     "order": "created_at", "direction": "desc", "include_free": "true"}
            if cursor:
                query["after"] = cursor
            page = self.request("GET", "payments?" + urlencode(query))
            if not isinstance(page.get("data"), list) or not isinstance(page.get("page_info"), dict):
                raise CommerceError("WHOP_INVALID_PAYMENTS")
            for item in page["data"]:
                if not isinstance(item, dict) or nested_id(item, "membership") != membership_id:
                    raise CommerceError("WHOP_PAYMENT_MEMBERSHIP_MISMATCH")
                if nested_id(item, "company") != self.company:
                    raise CommerceError("WHOP_PAYMENT_COMPANY_MISMATCH")
                result.append(item)
            info = page["page_info"]
            if info.get("has_next_page") is False:
                return result
            cursor = info.get("end_cursor")
            if not isinstance(cursor, str) or not cursor:
                raise CommerceError("WHOP_INVALID_PAGINATION")
        raise CommerceError("WHOP_PAYMENT_HISTORY_LIMIT")

    def validate_catalog(self) -> dict[str, str]:
        return {p.key: verify_plan(p, self.retrieve("variants", p.id), self.company) for p in plans().values()}

    def checkout(self, plan: Plan, order: str) -> dict:
        # Existing plan_id union; never create or modify a Whop plan.
        result = self.request("POST", "checkout_configurations", {
            "plan_id": plan.id, "mode": "payment", "metadata": {"vida_order": order},
            "redirect_url": "https://vida-pvsolar.onrender.com/pricing",
        })
        resource_id(result.get("id"), "ch")
        if (nested_id(result, "plan") != plan.id
                or result.get("metadata", {}).get("vida_order") != order
                or result.get("company_id") != self.company):
            raise CommerceError("CHECKOUT_MISMATCH")
        whop_url(result.get("purchase_url", ""), "/checkout/")
        return result


def membership_access(data: dict, plan: Plan, *, company: str, user: str,
                      checkout: str, product: str, now: datetime | None = None) -> bool:
    """Cancellation at period end keeps access only through provider's current period."""
    if (plan.key == "one_time" or nested_id(data, "plan") != plan.id
            or nested_id(data, "company") != company or nested_id(data, "user") != user
            or nested_id(data, "product") != product
            or data.get("checkout_configuration_id") != checkout):
        raise CommerceError("MEMBERSHIP_BINDING_MISMATCH")
    if data.get("status") not in {"active", "trialing"}:
        return False
    start, end = timestamp(data.get("renewal_period_start")), timestamp(data.get("renewal_period_end"))
    now = now or datetime.now(timezone.utc)
    return start <= now < end


def paid_single(data: dict, plan: Plan, *, company: str, product: str) -> bool:
    if (plan.key != "one_time" or nested_id(data, "plan") != plan.id
            or nested_id(data, "company") != company or nested_id(data, "product") != product
            or data.get("currency") != "usd"):
        raise CommerceError("PAYMENT_BINDING_MISMATCH")
    return (data.get("status") == "paid" and money(data.get("subtotal")) == plan.price
            and money(data.get("refunded_amount") or 0) == 0
            and not data.get("disputes"))
