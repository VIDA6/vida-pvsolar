"""Purchase guidance. Billing handoffs never authenticate the application."""
from __future__ import annotations

PURCHASE_URL = "https://vida-energy-expert.whop.site"
PLUGIN_URL = "https://chatgpt.com/plugins/plugin_f37bda8813388191989171e89b799413"
PRICING_URL = "https://vida-pvsolar.onrender.com/pricing"


def subscription_required() -> dict:
    return {
        "code": "SUBSCRIPTION_REQUIRED",
        "message": "برای امکانات پیشرفتهٔ ویدا، اشتراک فعال لازم است. [مشاهدهٔ پلن‌ها](" + PRICING_URL + "). ورود Auth0 و اتصال ChatGPT مستقل از خرید هستند.",
        "purchase_url": PRICING_URL,
        "renewal_url": PRICING_URL,
        "post_purchase_url": PLUGIN_URL,
        "billing_model": "subscription",
        "retry_after_purchase": True,
    }


def subscription_tool_result(principal=None, reason: str = "") -> dict:
    from .vida_commerce import enabled, identity, CommerceError
    import psycopg
    guidance = subscription_required()
    if reason in {"SUBSCRIPTION_CHECK_UNAVAILABLE", "WHOP_PLAN_NOT_CONFIGURED"}:
        guidance = {"code": "SUBSCRIPTION_CHECK_UNAVAILABLE",
            "message": "بررسی اشتراک ویدا موقتاً در دسترس نیست. کمی بعد دوباره تلاش کنید؛ نیازی به پرداخت مجدد نیست.", "retryable": True}
    elif enabled() and principal:
        try:
            issuer, subject = identity(principal)
            from .vida_commerce_store import session
            ticket = session(issuer, subject)
            guidance["purchase_url"] = PRICING_URL + "#ticket=" + ticket
            guidance["message"] += "\n[انتخاب پلن و پرداخت امن](" + guidance["purchase_url"] + ")"
        except (CommerceError, psycopg.Error, OSError):
            guidance = {"code": "SUBSCRIPTION_CHECK_UNAVAILABLE",
                "message": "ساخت لینک پرداخت موقتاً ممکن نیست؛ کمی بعد دوباره تلاش کنید.", "retryable": True}
    return {"isError": True, "content": [{"type": "text", "text": guidance["message"]}], "structuredContent": guidance}
