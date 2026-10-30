"""Runtime settings for the VIDA AI panel.

Values are read on each call so tests can isolate configuration without touching
the process-wide MCP and OIDC settings object.
"""
from __future__ import annotations

import os
from decimal import Decimal
from pathlib import Path


def _raw(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def _flag(name: str) -> bool:
    return _raw(name).lower() in {"1", "true", "yes"}


def environment() -> str:
    return _raw("VIDA_ENVIRONMENT", "development").lower() or "development"


def on_render() -> bool:
    return _raw("RENDER").lower() == "true"


def production() -> bool:
    return environment() == "production" or on_render()


def db_path() -> Path:
    return Path(_raw("VIDA_PANEL_DB_PATH", "data/vida_panel.sqlite3"))


def outbox_dir() -> Path:
    return Path(_raw("VIDA_PANEL_OUTBOX_DIR", "data/panel_outbox"))


def public_base_url() -> str:
    return _raw("VIDA_PANEL_PUBLIC_BASE_URL", "http://127.0.0.1:8080").rstrip("/")


def admin_emails() -> frozenset[str]:
    return frozenset(
        part.strip().lower()
        for part in _raw("VIDA_PANEL_ADMIN_EMAILS").split(",")
        if part.strip()
    )


def otp_ttl_seconds() -> int:
    raw = _raw("VIDA_PANEL_OTP_TTL_SECONDS", "600")
    value = int(raw)
    if not 60 <= value <= 3600:
        raise ValueError("VIDA_PANEL_OTP_TTL_SECONDS must be between 60 and 3600")
    return value


def otp_max_attempts() -> int:
    return 5


def otp_email_limit() -> int:
    return max(1, int(_raw("VIDA_PANEL_OTP_EMAIL_LIMIT", "5")))


def otp_ip_limit() -> int:
    return max(1, int(_raw("VIDA_PANEL_OTP_IP_LIMIT", "20")))


def resend_config() -> dict[str, str] | None:
    """HTTPS email provider, preferred over SMTP on Render Free."""
    api_key = os.getenv("RESEND_API_KEY", "").strip()
    from_address = _raw("VIDA_EMAIL_FROM")
    if not api_key or not from_address:
        return None
    return {"api_key": api_key, "from": from_address}


def smtp_config() -> dict[str, str] | None:
    host = _raw("VIDA_PANEL_SMTP_HOST")
    from_address = _raw("VIDA_PANEL_SMTP_FROM")
    if not host or not from_address:
        return None
    return {
        "host": host,
        "port": _raw("VIDA_PANEL_SMTP_PORT", "587"),
        "username": _raw("VIDA_PANEL_SMTP_USERNAME"),
        "password": os.getenv("VIDA_PANEL_SMTP_PASSWORD", ""),
        "from": from_address,
        "starttls": "false" if _flag("VIDA_PANEL_SMTP_SSL") else "true",
    }


def dev_outbox_enabled() -> bool:
    """Local mail capture. Never available on Render or in production."""
    return _flag("VIDA_PANEL_DEV_OUTBOX") and not production()


def google_config() -> dict[str, str] | None:
    client_id = _raw("VIDA_PANEL_GOOGLE_CLIENT_ID")
    client_secret = os.getenv("VIDA_PANEL_GOOGLE_CLIENT_SECRET", "").strip()
    redirect_uri = _raw("VIDA_PANEL_GOOGLE_REDIRECT_URI")
    if not client_id or not client_secret or not redirect_uri:
        return None
    return {
        "client_id": client_id,
        "client_secret": client_secret,
        "redirect_uri": redirect_uri,
    }


def payment_mode() -> str:
    mode = _raw("VIDA_PANEL_PAYMENT_MODE", "disabled").lower()
    if mode not in {"disabled", "sandbox", "live"}:
        return "disabled"
    return mode


def zarinpal_merchant_id() -> str:
    return _raw("VIDA_ZARINPAL_MERCHANT_ID")


def yekpay_merchant_id() -> str:
    return _raw("VIDA_YEKPAY_MERCHANT_ID")


def live_payments_open() -> bool:
    """Real checkout stays closed until an operator explicitly selects live mode."""
    if payment_mode() != "live":
        return False
    return bool(zarinpal_merchant_id() or yekpay_merchant_id())


def connector_secret() -> str:
    return os.getenv("VIDA_PANEL_SOLARSANJ_CONNECTOR_SECRET", "").strip()


def connector_api_base() -> str:
    return _raw("VIDA_PANEL_SOLARSANJ_API_BASE").rstrip("/")


def connector_api_token() -> str:
    return os.getenv("VIDA_PANEL_SOLARSANJ_API_TOKEN", "").strip()


def cookie_secure() -> bool:
    raw = _raw("VIDA_PANEL_COOKIE_SECURE")
    if raw:
        return raw.lower() in {"1", "true", "yes"}
    return production()


UI_LANGUAGES = frozenset({"fa", "en"})


PLAN_CATALOG: dict[str, dict[str, object]] = {
    "monthly": {
        "name": "VIDA AI Monthly",
        "name_fa": "VIDA AI ماهانه",
        "price_eur": Decimal("9.99"),
        "duration_days": 30,
        "quota_limit": 40,
        "fair_use_note": "سهمیه دوره اشتراک ماهانه است و با تمدید دوباره شارژ می‌شود.",
    },
    "annual": {
        "name": "VIDA AI Annual",
        "name_fa": "VIDA AI سالانه",
        "price_eur": Decimal("99.00"),
        "duration_days": 365,
        "quota_limit": 480,
        "fair_use_note": "سهمیه دوره اشتراک سالانه است و با تمدید دوباره شارژ می‌شود.",
    },
    "lifetime": {
        "name": "VIDA AI Lifetime",
        "name_fa": "VIDA AI مادام‌العمر",
        "price_eur": Decimal("299.00"),
        "duration_days": None,
        "quota_limit": 2000,
        "fair_use_note": (
            "اشتراک مادام‌العمر تاریخ انقضا ندارد، اما مشمول سیاست مصرف منصفانه است: "
            "سهمیه هر ۳۶۵ روز یک‌بار از نو محاسبه می‌شود و مدیر می‌تواند سقف را تغییر دهد."
        ),
    },
}
