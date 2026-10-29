"""Session, rate-limit, and audit helpers for the panel."""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import sqlite3
from datetime import timedelta
from urllib.parse import urlparse

from fastapi import Request

from . import settings
from .db import connect, iso, parse_iso, read, secret, transaction, utcnow
from .errors import PanelError

SESSION_COOKIE = "vida_panel_session"
PANEL_HEADER = "x-vida-panel"
SESSION_IDLE = timedelta(hours=12)
SESSION_ABSOLUTE = timedelta(days=14)


def digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def hash_otp(email: str, code: str) -> str:
    message = f"{email.strip().lower()}:{code}".encode("utf-8")
    return hmac.new(secret(), message, hashlib.sha256).hexdigest()


def new_token() -> str:
    return secrets.token_urlsafe(32)


def client_ip(request: Request) -> str:
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def audit(
    event: str,
    outcome: str,
    *,
    actor_user_id: str | None = None,
    ip: str | None = None,
    detail: dict | str | None = None,
    connection: sqlite3.Connection | None = None,
) -> None:
    payload = detail if isinstance(detail, str) else json.dumps(detail or {}, ensure_ascii=False, default=str)
    if len(payload) > 2000:
        payload = payload[:2000]
    statement = """
        INSERT INTO security_events (id, created_at, event, outcome, actor_user_id, ip, detail)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """
    values = (new_token(), iso(), event, outcome, actor_user_id, ip, payload)
    if connection is not None:
        connection.execute(statement, values)
        return
    with transaction() as owned:
        owned.execute(statement, values)


def enforce_rate(bucket: str, limit: int, window_seconds: int) -> None:
    now = utcnow()
    cutoff = iso(now - timedelta(seconds=window_seconds))
    blocked = False
    with transaction() as connection:
        connection.execute(
            "DELETE FROM rate_hits WHERE bucket = ? AND created_at < ?",
            (bucket, cutoff),
        )
        count = connection.execute(
            "SELECT COUNT(*) AS n FROM rate_hits WHERE bucket = ? AND created_at >= ?",
            (bucket, cutoff),
        ).fetchone()["n"]
        if count >= limit:
            connection.execute(
                """
                INSERT INTO security_events (id, created_at, event, outcome, actor_user_id, ip, detail)
                VALUES (?, ?, 'rate_limit', 'deny', NULL, NULL, ?)
                """,
                (new_token(), iso(now), bucket[:180]),
            )
            blocked = True
        else:
            connection.execute(
                "INSERT INTO rate_hits (bucket, created_at) VALUES (?, ?)",
                (bucket, iso(now)),
            )
    if blocked:
        raise PanelError(429, "RATE_LIMITED", "تعداد تلاش بیش از حد مجاز است. کمی بعد دوباره امتحان کنید.")


def issue_session(user_id: str, user_agent: str | None) -> tuple[str, str]:
    token = new_token()
    csrf = new_token()
    now = utcnow()
    with transaction() as connection:
        connection.execute(
            """
            INSERT INTO sessions (
                id_hash, user_id, csrf_token, created_at, expires_at,
                absolute_expires_at, user_agent
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                digest(token),
                user_id,
                csrf,
                iso(now),
                iso(now + SESSION_IDLE),
                iso(now + SESSION_ABSOLUTE),
                (user_agent or "")[:300],
            ),
        )
    return token, csrf


def revoke_session(token: str | None) -> None:
    if not token:
        return
    with transaction() as connection:
        connection.execute(
            "UPDATE sessions SET revoked_at = ? WHERE id_hash = ? AND revoked_at IS NULL",
            (iso(), digest(token)),
        )


def revoke_user_sessions(user_id: str, connection: sqlite3.Connection | None = None) -> None:
    statement = "UPDATE sessions SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL"
    values = (iso(), user_id)
    if connection is not None:
        connection.execute(statement, values)
        return
    with transaction() as owned:
        owned.execute(statement, values)


def _slide(connection: sqlite3.Connection, row: sqlite3.Row) -> None:
    now = utcnow()
    absolute = parse_iso(row["absolute_expires_at"])
    idle = now + SESSION_IDLE
    expires = idle if idle < absolute else absolute
    connection.execute(
        "UPDATE sessions SET expires_at = ? WHERE id_hash = ?",
        (iso(expires), row["id_hash"]),
    )


def user_from_session(token: str | None) -> tuple[sqlite3.Row, sqlite3.Row] | None:
    if not token:
        return None
    now = iso()
    with transaction() as connection:
        row = connection.execute(
            """
            SELECT * FROM sessions
            WHERE id_hash = ? AND revoked_at IS NULL AND expires_at > ? AND absolute_expires_at > ?
            """,
            (digest(token), now, now),
        ).fetchone()
        if row is None:
            return None
        user = connection.execute("SELECT * FROM users WHERE id = ?", (row["user_id"],)).fetchone()
        if user is None or user["disabled"]:
            return None
        _sync_role(connection, user)
        user = connection.execute("SELECT * FROM users WHERE id = ?", (row["user_id"],)).fetchone()
        _slide(connection, row)
        return user, row


def _sync_role(connection: sqlite3.Connection, user: sqlite3.Row) -> None:
    role = "admin" if user["email"].lower() in settings.admin_emails() else "user"
    if user["role"] != role:
        connection.execute(
            "UPDATE users SET role = ?, updated_at = ? WHERE id = ?",
            (role, iso(), user["id"]),
        )


def is_admin(user: sqlite3.Row) -> bool:
    return user["email"].lower() in settings.admin_emails()


def require_panel_header(request: Request) -> None:
    if request.headers.get(PANEL_HEADER) != "1":
        raise PanelError(403, "PANEL_HEADER_REQUIRED", "درخواست از مبدأ پنل VIDA AI تأیید نشد.")


def require_csrf(request: Request, session: sqlite3.Row) -> None:
    supplied = request.headers.get("x-csrf-token", "")
    if not supplied or not hmac.compare_digest(supplied, session["csrf_token"]):
        audit(
            "csrf",
            "deny",
            actor_user_id=session["user_id"],
            ip=client_ip(request),
        )
        raise PanelError(403, "CSRF_FAILED", "نشست تأیید نشد. صفحه را تازه کنید و دوباره وارد شوید.")


def origin_allowed(request: Request) -> None:
    """Allow the browser origin when its host is this request's host.

    Render terminates TLS, so the app may see http while the browser origin is
    https. The host still has to match; a foreign site cannot set that origin.
    """
    origin = request.headers.get("origin")
    if not origin:
        return
    parsed = urlparse(origin)
    host = (request.headers.get("host") or request.url.netloc).split(":")[0].lower()
    if parsed.scheme in {"http", "https"} and parsed.hostname and parsed.hostname.lower() == host:
        return
    audit("origin", "deny", ip=client_ip(request), detail={"origin": origin[:200]})
    raise PanelError(403, "ORIGIN_REJECTED", "مبدأ درخواست مجاز نیست.")


def public_user(user: sqlite3.Row) -> dict:
    return {
        "id": user["id"],
        "email": user["email"],
        "display_name": user["display_name"],
        "role": "admin" if is_admin(user) else "user",
        "theme": user["theme"],
        "ui_language": user["ui_language"] if "ui_language" in user.keys() else None,
        "google_connected": bool(user["google_sub"]),
        "email_verified": bool(user["email_verified"]),
        "created_at": user["created_at"],
    }


def load_user(user_id: str) -> sqlite3.Row | None:
    with read() as connection:
        return connection.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
