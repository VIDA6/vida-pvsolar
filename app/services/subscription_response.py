"""Public subscription guidance; contains no tokens or user identifiers."""
from __future__ import annotations
import os

PURCHASE_URL = "https://vida-energy-expert.whop.site"
PLUGIN_URL = "https://chatgpt.com/plugins/plugin_f37bda8813388191989171e89b799413"
CHECKOUT_URLS = {
    "monthly": "https://whop.com/checkout/ch_QjHAIZEoRCVhp2L/",
    "annual": "https://whop.com/checkout/ch_VVPLflDJbT4YBat/",
    "one_time": "https://whop.com/checkout/ch_ZBgo1trZ0BPCWAK/",
}


def subscription_required() -> dict:
    return {
        "code": "SUBSCRIPTION_REQUIRED",
        "message": (
            "برای استفاده از امکانات پیشرفتهٔ ویدا، اشتراک فعال لازم است. "
            "برای خرید یا تمدید اشتراک به " + PURCHASE_URL + " مراجعه کنید. "
            "\n[خرید ماهانه](" + CHECKOUT_URLS["monthly"] + ") | "
            "[خرید سالانه](" + CHECKOUT_URLS["annual"] + ") | "
            "[خرید یک‌باره](" + CHECKOUT_URLS["one_time"] + ")\n"
            "پس از خرید به [صفحهٔ پلاگین](" + PLUGIN_URL + ") برگردید. "
            "حساب Whop خود را به حساب ویدا متصل کنید و درخواست را دوباره بفرستید."
        ),
        "purchase_url": PURCHASE_URL,
        "renewal_url": PURCHASE_URL,
        "checkout_urls": dict(CHECKOUT_URLS),
        "post_purchase_url": PLUGIN_URL,
        "account_link_start_path": "/v1/auth/whop/open",
        "billing_model": "subscription",
        "retry_after_purchase": True,
    }


def subscription_tool_result(principal=None, reason: str = "") -> dict:
    guidance = subscription_required()
    if reason in {"SUBSCRIPTION_CHECK_UNAVAILABLE", "WHOP_PLAN_NOT_CONFIGURED"}:
        guidance = {
            "code": "SUBSCRIPTION_CHECK_UNAVAILABLE",
            "message": "بررسی اشتراک ویدا موقتاً در دسترس نیست. کمی بعد دوباره تلاش کنید؛ نیازی به پرداخت مجدد نیست.",
            "retryable": True,
        }
    elif (principal and getattr(principal, "auth_type", None) == "oidc"
            and getattr(principal, "issuer", None) and getattr(principal, "subject", None)
            and os.getenv("DATABASE_URL", "").strip()
            and os.getenv("VIDA_WHOP_OAUTH_CLIENT_ID", "").startswith("app_")):
        from .whop_postgres import issue_handoff
        import psycopg
        try:
            ticket = issue_handoff(principal.issuer, principal.subject)
            guidance["account_link_url"] = (
                "https://vida-pvsolar.onrender.com/v1/auth/whop/open?ticket=" + ticket
            )
            guidance["message"] += "\n[اتصال امن حساب Whop به VIDA](" + guidance["account_link_url"] + ")"
        except (psycopg.Error, OSError, ValueError):
            guidance = {"code": "SUBSCRIPTION_CHECK_UNAVAILABLE",
                "message": "اتصال حساب ویدا موقتاً در دسترس نیست. دوباره تلاش کنید؛ نیازی به پرداخت مجدد نیست.",
                "retryable": True}
    return {
        "isError": True,
        "content": [{"type": "text", "text": guidance["message"]}],
        "structuredContent": guidance,
    }
