"""Purchase guidance. Billing handoffs never authenticate the application."""
from __future__ import annotations

PURCHASE_URL = "https://vida-energy-expert.whop.site"
PLUGIN_URL = "https://chatgpt.com/plugins/plugin_f37bda8813388191989171e89b799413"
PRICING_URL = "https://vida-pvsolar.onrender.com/pricing"


def subscription_required() -> dict:
    """Compatibility status, with no checkout or renewal handoff."""
    return {"code": "FREE_ACCESS", "message": "ویدا رایگان است؛ خرید یا تمدید اشتراک لازم نیست.",
            "billing_model": "free", "retry_after_purchase": False}


def subscription_tool_result(principal=None, reason: str = "") -> dict:
    authenticated = bool(principal and getattr(principal, "issuer", None) and getattr(principal, "subject", None))
    guidance = subscription_required() if authenticated else {
        "code": "AUTHENTICATION_REQUIRED", "message": "برای استفاده از ویدا وارد حساب شوید. استفاده از ویدا رایگان است."}
    return {"isError": not authenticated, "content": [{"type": "text", "text": guidance["message"]}],
            "structuredContent": guidance}
