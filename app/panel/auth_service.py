"""Email one-time codes and Google sign-in for VIDA AI website users.

Google identities are bound to the provider subject (`sub`). An existing email
account is never attached just because the addresses match.
"""
from __future__ import annotations

import re
import secrets
import smtplib
from email.message import EmailMessage

import httpx
import jwt
from jwt import PyJWKClient

from . import settings
from .db import iso, transaction, utcnow
from .errors import PanelError
from .security import audit, enforce_rate, hash_otp, new_token

_EMAIL = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")


def normalize_email(value: str) -> str:
    email = value.strip().lower()
    if not _EMAIL.fullmatch(email) or len(email) > 254:
        raise PanelError(422, "EMAIL_INVALID", "نشانی ایمیل معتبر نیست.")
    return email


def clean_name(value: str) -> str:
    name = " ".join(value.split())
    if not name or len(name) > 80 or any(ord(ch) < 32 for ch in name):
        raise PanelError(422, "NAME_INVALID", "نام نمایشی معتبر نیست.")
    return name


def email_delivery_enabled() -> bool:
    return settings.resend_config() is not None or settings.smtp_config() is not None or settings.dev_outbox_enabled()


def _deliver(email: str, code: str) -> None:
    resend = settings.resend_config()
    if resend is not None:
        response = httpx.post(
            "https://api.resend.com/emails",
            headers={"Authorization": f"Bearer {resend['api_key']}"},
            json={
                "from": resend["from"],
                "to": [email],
                "subject": "کد ورود VIDA AI",
                "text": (
                    f"کد ورود VIDA AI شما: {code}\n"
                    f"این کد تا {settings.otp_ttl_seconds() // 60} دقیقه معتبر است.\n"
                    "اگر این درخواست را شما نداده‌اید، آن را نادیده بگیرید."
                ),
            },
            timeout=20,
        )
        response.raise_for_status()
        return
    smtp = settings.smtp_config()
    if smtp is not None:
        message = EmailMessage()
        message["Subject"] = "کد ورود VIDA AI"
        message["From"] = smtp["from"]
        message["To"] = email
        message.set_content(
            "کد ورود VIDA AI شما: "
            f"{code}\nاین کد تا {settings.otp_ttl_seconds() // 60} دقیقه معتبر است.\n"
            "اگر این درخواست را شما نداده‌اید، آن را نادیده بگیرید."
        )
        with smtplib.SMTP(smtp["host"], int(smtp["port"]), timeout=20) as client:
            client.ehlo()
            if smtp["starttls"] == "true":
                client.starttls()
                client.ehlo()
            if smtp["username"]:
                client.login(smtp["username"], smtp["password"])
            client.send_message(message)
        return
    if settings.dev_outbox_enabled():
        folder = settings.outbox_dir()
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / f"{email.replace('/', '_')}.txt"
        target.write_text(code + "\n", encoding="utf-8")
        return
    raise PanelError(
        503,
        "EMAIL_DELIVERY_NOT_CONFIGURED",
        "ارسال ایمیل هنوز پیکربندی نشده و ورود ایمیلی غیرفعال است.",
    )


def request_email_code(email: str, ip: str) -> None:
    if not email_delivery_enabled():
        raise PanelError(
            503,
            "EMAIL_DELIVERY_NOT_CONFIGURED",
            "ارسال ایمیل هنوز پیکربندی نشده و ورود ایمیلی غیرفعال است.",
        )
    normalized = normalize_email(email)
    enforce_rate(f"otp-email:{normalized}", settings.otp_email_limit(), 900)
    enforce_rate(f"otp-ip:{ip}", settings.otp_ip_limit(), 900)
    code = f"{secrets.randbelow(1_000_000):06d}"
    code_hash = hash_otp(normalized, code)
    now = utcnow()

    with transaction() as connection:
        connection.execute(
            """
            UPDATE email_codes
            SET consumed_at = ?
            WHERE email = ? AND consumed_at IS NULL
            """,
            (iso(now), normalized),
        )
        connection.execute(
            """
            INSERT INTO email_codes (
                id, email, code_hash, expires_at, attempts, max_attempts, created_at, request_ip
            ) VALUES (?, ?, ?, ?, 0, ?, ?, ?)
            """,
            (
                new_token(),
                normalized,
                code_hash,
                iso(now.replace(microsecond=0) + _ttl()),
                settings.otp_max_attempts(),
                iso(now),
                ip,
            ),
        )
    try:
        _deliver(normalized, code)
    except PanelError:
        raise
    except Exception:
        audit("email_otp", "delivery_failed", ip=ip, detail={"email_domain": normalized.split("@")[-1]})
        raise PanelError(502, "EMAIL_DELIVERY_FAILED", "ارسال کد ورود انجام نشد.") from None
    audit("email_otp", "sent", ip=ip, detail={"email_domain": normalized.split("@")[-1]})


def _ttl():
    from datetime import timedelta

    return timedelta(seconds=settings.otp_ttl_seconds())


def verify_email_code(email: str, code: str, ip: str) -> str:
    normalized = normalize_email(email)
    supplied = code.strip()
    if not supplied.isdigit() or len(supplied) != 6:
        raise PanelError(422, "CODE_INVALID", "کد تأیید باید شش رقم باشد.")
    enforce_rate(f"otp-verify-ip:{ip}", 30, 900)
    now = iso()
    failure: PanelError | None = None
    user_id = ""
    with transaction() as connection:
        row = connection.execute(
            """
            SELECT * FROM email_codes
            WHERE email = ? AND consumed_at IS NULL
            ORDER BY created_at DESC
            LIMIT 1
            """,
            (normalized,),
        ).fetchone()
        if row is None or row["expires_at"] <= now:
            audit("email_otp", "expired", ip=ip, connection=connection)
            failure = PanelError(401, "CODE_EXPIRED", "کد تأیید منقضی یا نامعتبر است.")
        elif row["attempts"] >= row["max_attempts"]:
            audit("email_otp", "locked", ip=ip, connection=connection)
            failure = PanelError(429, "CODE_LOCKED", "تعداد تلاش برای این کد تمام شده است. کد تازه بگیرید.")
        elif not secrets.compare_digest(hash_otp(normalized, supplied), row["code_hash"]):
            connection.execute(
                "UPDATE email_codes SET attempts = attempts + 1 WHERE id = ?",
                (row["id"],),
            )
            audit("email_otp", "mismatch", ip=ip, connection=connection)
            failure = PanelError(401, "CODE_REJECTED", "کد تأیید نادرست است.")
        else:
            connection.execute(
                "UPDATE email_codes SET consumed_at = ? WHERE id = ?",
                (now, row["id"]),
            )
            user = connection.execute(
                "SELECT * FROM users WHERE email = ?",
                (normalized,),
            ).fetchone()
            if user and user["disabled"]:
                audit("email_otp", "disabled", actor_user_id=user["id"], ip=ip, connection=connection)
                failure = PanelError(403, "ACCOUNT_DISABLED", "این حساب غیرفعال است.")
            elif user is None:
                user_id = new_token()
                local = normalized.split("@", 1)[0][:80] or "کاربر VIDA"
                role = "admin" if normalized in settings.admin_emails() else "user"
                connection.execute(
                    """
                    INSERT INTO users (
                        id, email, display_name, role, email_verified, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, 1, ?, ?)
                    """,
                    (user_id, normalized, local, role, now, now),
                )
                audit("email_otp", "accepted", actor_user_id=user_id, ip=ip, connection=connection)
            else:
                user_id = user["id"]
                role = "admin" if normalized in settings.admin_emails() else "user"
                connection.execute(
                    """
                    UPDATE users
                    SET email_verified = 1, role = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (role, now, user_id),
                )
                audit("email_otp", "accepted", actor_user_id=user_id, ip=ip, connection=connection)
    if failure is not None:
        raise failure
    return user_id


def google_enabled() -> bool:
    return settings.google_config() is not None


def create_google_state() -> str:
    if not google_enabled():
        raise PanelError(503, "GOOGLE_NOT_CONFIGURED", "ورود با گوگل هنوز پیکربندی نشده است.")
    state = new_token()
    now = utcnow()
    from datetime import timedelta

    with transaction() as connection:
        connection.execute(
            "INSERT INTO oauth_states (state_hash, created_at, expires_at) VALUES (?, ?, ?)",
            (hash_otp("google-state", state), iso(now), iso(now + timedelta(minutes=10))),
        )
    return state


def _consume_state(state: str) -> None:
    now = iso()
    with transaction() as connection:
        row = connection.execute(
            """
            SELECT * FROM oauth_states
            WHERE state_hash = ? AND consumed_at IS NULL AND expires_at > ?
            """,
            (hash_otp("google-state", state), now),
        ).fetchone()
        if row is None:
            raise PanelError(401, "GOOGLE_STATE_INVALID", "وضعیت ورود گوگل نامعتبر یا منقضی است.")
        connection.execute(
            "UPDATE oauth_states SET consumed_at = ? WHERE state_hash = ?",
            (now, row["state_hash"]),
        )


def exchange_google_code(code: str) -> dict:
    """Exchange an authorization code and return verified identity claims."""
    config = settings.google_config()
    if config is None:
        raise PanelError(503, "GOOGLE_NOT_CONFIGURED", "ورود با گوگل هنوز پیکربندی نشده است.")
    try:
        response = httpx.post(
            "https://oauth2.googleapis.com/token",
            data={
                "code": code,
                "client_id": config["client_id"],
                "client_secret": config["client_secret"],
                "redirect_uri": config["redirect_uri"],
                "grant_type": "authorization_code",
            },
            timeout=20,
        )
        response.raise_for_status()
        token = response.json().get("id_token")
        if not token:
            raise PanelError(401, "GOOGLE_TOKEN_MISSING", "گوگل هویت قابل تأییدی برنگرداند.")
        signing_key = PyJWKClient("https://www.googleapis.com/oauth2/v3/certs").get_signing_key_from_jwt(token)
        claims = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            audience=config["client_id"],
            issuer=["https://accounts.google.com", "accounts.google.com"],
        )
    except PanelError:
        raise
    except Exception:
        raise PanelError(401, "GOOGLE_VERIFICATION_FAILED", "تأیید هویت گوگل ناموفق بود.") from None
    return claims


def login_with_google_claims(claims: dict, ip: str) -> str:
    email_verified = claims.get("email_verified")
    if email_verified is not True and str(email_verified).lower() != "true":
        raise PanelError(401, "GOOGLE_EMAIL_UNVERIFIED", "ایمیل حساب گوگل تأیید نشده است.")
    email = normalize_email(str(claims.get("email") or ""))
    subject = str(claims.get("sub") or "").strip()
    if not subject or len(subject) > 255:
        raise PanelError(401, "GOOGLE_SUBJECT_MISSING", "شناسه حساب گوگل دریافت نشد.")
    now = iso()
    failure: PanelError | None = None
    user_id = ""
    with transaction() as connection:
        by_subject = connection.execute(
            "SELECT * FROM users WHERE google_sub = ?",
            (subject,),
        ).fetchone()
        by_email = connection.execute(
            "SELECT * FROM users WHERE email = ?",
            (email,),
        ).fetchone()
        if by_subject is None and by_email is not None:
            audit("google_login", "link_refused", actor_user_id=by_email["id"], ip=ip, connection=connection)
            failure = PanelError(
                409,
                "GOOGLE_LINK_REFUSED",
                "این ایمیل قبلاً با روش دیگری ثبت شده است. اتصال خودکار حساب‌ها فقط بر اساس ایمیل انجام نمی‌شود.",
            )
        elif by_subject is not None and by_email is not None and by_subject["id"] != by_email["id"]:
            audit("google_login", "link_refused", actor_user_id=by_subject["id"], ip=ip, connection=connection)
            failure = PanelError(
                409,
                "GOOGLE_LINK_REFUSED",
                "این ایمیل به حساب دیگری تعلق دارد و به شناسه گوگل فعلی متصل نمی‌شود.",
            )
        elif by_subject is not None and by_subject["disabled"]:
            failure = PanelError(403, "ACCOUNT_DISABLED", "این حساب غیرفعال است.")
        else:
            if by_subject is not None:
                if by_subject["email"] != email and by_email is None:
                    connection.execute(
                        "UPDATE users SET email = ?, email_verified = 1, updated_at = ? WHERE id = ?",
                        (email, now, by_subject["id"]),
                    )
                user_id = by_subject["id"]
            else:
                user_id = new_token()
                name = str(claims.get("name") or email.split("@", 1)[0])[:80]
                try:
                    name = clean_name(name)
                except PanelError:
                    name = email.split("@", 1)[0][:80]
                role = "admin" if email in settings.admin_emails() else "user"
                connection.execute(
                    """
                    INSERT INTO users (
                        id, email, display_name, role, google_sub, email_verified, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, 1, ?, ?)
                    """,
                    (user_id, email, name, role, subject, now, now),
                )
            role = "admin" if email in settings.admin_emails() else "user"
            connection.execute(
                "UPDATE users SET role = ?, updated_at = ? WHERE id = ?",
                (role, now, user_id),
            )
            audit("google_login", "accepted", actor_user_id=user_id, ip=ip, connection=connection)
    if failure is not None:
        raise failure
    return user_id


def finish_google_login(code: str, state: str, ip: str) -> str:
    _consume_state(state)
    claims = exchange_google_code(code)
    return login_with_google_claims(claims, ip)


def update_profile(user_id: str, *, display_name: str | None, theme: str | None, ui_language: str | None = None) -> None:
    assignments: list[str] = []
    values: list[str] = []
    if display_name is not None:
        assignments.append("display_name = ?")
        values.append(clean_name(display_name))
    if theme is not None:
        if theme not in {"system", "light", "dark"}:
            raise PanelError(422, "THEME_INVALID", "حالت نمایش معتبر نیست.")
        assignments.append("theme = ?")
        values.append(theme)
    if ui_language is not None:
        if ui_language not in settings.UI_LANGUAGES:
            raise PanelError(422, "LANGUAGE_INVALID", "زبان رابط پشتیبانی نمی‌شود.")
        assignments.append("ui_language = ?")
        values.append(ui_language)
    if not assignments:
        return
    assignments.append("updated_at = ?")
    values.append(iso())
    values.append(user_id)
    with transaction() as connection:
        connection.execute(
            f"UPDATE users SET {', '.join(assignments)} WHERE id = ?",
            values,
        )


def google_start_url(state: str) -> str:
    config = settings.google_config()
    if config is None:
        raise PanelError(503, "GOOGLE_NOT_CONFIGURED", "ورود با گوگل هنوز پیکربندی نشده است.")
    from urllib.parse import urlencode

    query = urlencode(
        {
            "client_id": config["client_id"],
            "redirect_uri": config["redirect_uri"],
            "response_type": "code",
            "scope": "openid email profile",
            "state": state,
            "prompt": "select_account",
        }
    )
    return f"https://accounts.google.com/o/oauth2/v2/auth?{query}"
