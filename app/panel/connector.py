"""Future SolarSanj connection boundary.

SolarSanj is not modified and its database is never opened. A connection is a
signed request, a VIDA user decision, an active subscription, and one project
grant. The grant can be revoked. Reading project data from SolarSanj stays
disabled until an HTTPS API base is configured.
"""
from __future__ import annotations

import json
from urllib.parse import quote

import httpx

from ..services.integration_security import WebhookSecurityError, verify_hmac
from . import settings
from .db import iso, read, transaction
from .errors import PanelError
from .security import audit, is_admin, new_token
from .subscriptions import subscription_view


def ingest(raw_body: bytes, timestamp: str | None, signature: str | None, ip: str) -> dict:
    secret = settings.connector_secret()
    if not secret:
        raise PanelError(
            503,
            "CONNECTOR_NOT_CONFIGURED",
            "دریافت اتصال سولارسنج تا تنظیم راز اختصاصی پنل غیرفعال است.",
        )
    try:
        verify_hmac(
            secret=secret,
            timestamp=timestamp,
            signature=signature,
            body=raw_body,
            max_skew_seconds=300,
        )
    except WebhookSecurityError as exc:
        audit("solarsanj_connector", "signature_rejected", ip=ip, detail={"reason": str(exc)})
        raise PanelError(401, "CONNECTOR_SIGNATURE_INVALID", "امضای درخواست اتصال معتبر نیست.") from None
    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise PanelError(422, "CONNECTOR_BODY_INVALID", "بدنه درخواست اتصال معتبر نیست.") from None
    if not isinstance(payload, dict):
        raise PanelError(422, "CONNECTOR_BODY_INVALID", "بدنه درخواست اتصال معتبر نیست.")
    subject = str(payload.get("external_subject") or "").strip()
    project_id = str(payload.get("external_project_id") or "").strip()
    email = str(payload.get("vida_user_email") or "").strip().lower()
    if not subject or not project_id or len(subject) > 200 or len(project_id) > 200:
        raise PanelError(422, "CONNECTOR_FIELDS_REQUIRED", "هویت بیرونی و شناسه پروژه لازم است.")
    engineering = payload.get("engineering")
    if engineering is not None and not isinstance(engineering, dict):
        raise PanelError(422, "CONNECTOR_PAYLOAD_INVALID", "داده مهندسی باید شیء JSON باشد.")
    if engineering is not None and len(json.dumps(engineering)) > 100_000:
        raise PanelError(413, "CONNECTOR_PAYLOAD_TOO_LARGE", "حجم داده مهندسی بیش از حد مجاز است.")
    now = iso()
    request_id = new_token()
    with transaction() as connection:
        user = None
        if email:
            user = connection.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        connection.execute(
            """
            INSERT INTO connector_requests (
                id, source, external_subject, external_project_id, vida_user_email,
                vida_user_id, status, payload_json, created_at, updated_at
            ) VALUES (?, 'solarsanj', ?, ?, ?, ?, 'pending', ?, ?, ?)
            """,
            (
                request_id,
                subject,
                project_id,
                email or None,
                user["id"] if user else None,
                json.dumps(engineering, ensure_ascii=False) if engineering is not None else None,
                now,
                now,
            ),
        )
        audit("solarsanj_connector", "received", actor_user_id=user["id"] if user else None, ip=ip, connection=connection)
    return {"id": request_id, "status": "pending", "linked_user": bool(user)}


def list_requests(user) -> list[dict]:
    with read() as connection:
        rows = connection.execute(
            """
            SELECT * FROM connector_requests
            WHERE vida_user_id = ? OR vida_user_email = ?
            ORDER BY created_at DESC
            """,
            (user["id"], user["email"].lower()),
        ).fetchall()
        grants = connection.execute(
            """
            SELECT * FROM connector_grants
            WHERE user_id = ?
            ORDER BY created_at DESC
            """,
            (user["id"],),
        ).fetchall()
    return {
        "pull_enabled": bool(settings.connector_api_base().startswith("https://")),
        "requests": [
            {
                "id": row["id"],
                "external_subject": row["external_subject"],
                "external_project_id": row["external_project_id"],
                "status": row["status"],
                "has_payload": bool(row["payload_json"]),
                "created_at": row["created_at"],
            }
            for row in rows
        ],
        "grants": [dict(row) for row in grants],
    }


def approve(user, request_id: str, project_id: str) -> dict:
    view = subscription_view(user)
    if not view["active"]:
        raise PanelError(403, "SUBSCRIPTION_REQUIRED", "تأیید اتصال سولارسنج به اشتراک فعال VIDA نیاز دارد.")
    with transaction() as connection:
        request = connection.execute(
            "SELECT * FROM connector_requests WHERE id = ?",
            (request_id,),
        ).fetchone()
        if request is None or not _owns_request(user, request):
            raise PanelError(404, "CONNECTOR_REQUEST_NOT_FOUND", "درخواست اتصال پیدا نشد.")
        if request["status"] != "pending":
            raise PanelError(409, "CONNECTOR_NOT_PENDING", "این درخواست دیگر در انتظار تأیید نیست.")
        project = connection.execute(
            "SELECT * FROM projects WHERE id = ? AND user_id = ? AND archived = 0",
            (project_id, user["id"]),
        ).fetchone()
        if project is None:
            raise PanelError(404, "PROJECT_NOT_FOUND", "پروژه پیدا نشد.")
        now = iso()
        grant_id = new_token()
        connection.execute(
            """
            INSERT INTO connector_grants (id, request_id, user_id, project_id, status, created_at)
            VALUES (?, ?, ?, ?, 'active', ?)
            """,
            (grant_id, request_id, user["id"], project_id, now),
        )
        connection.execute(
            """
            UPDATE connector_requests
            SET status = 'approved', vida_user_id = ?, updated_at = ?
            WHERE id = ?
            """,
            (user["id"], now, request_id),
        )
        connection.execute(
            """
            UPDATE projects
            SET external_source = 'solarsanj', external_project_id = ?, external_snapshot_json = ?, updated_at = ?
            WHERE id = ?
            """,
            (request["external_project_id"], request["payload_json"], now, project_id),
        )
        audit(
            "solarsanj_connector",
            "approved",
            actor_user_id=user["id"],
            detail={"request_id": request_id, "project_id": project_id, "grant_id": grant_id},
            connection=connection,
        )
    return {"grant_id": grant_id, "status": "active", "project_id": project_id}


def revoke(user, grant_id: str) -> dict:
    with transaction() as connection:
        grant = connection.execute(
            "SELECT * FROM connector_grants WHERE id = ?",
            (grant_id,),
        ).fetchone()
        if grant is None or (grant["user_id"] != user["id"] and not is_admin(user)):
            raise PanelError(404, "GRANT_NOT_FOUND", "مجوز اتصال پیدا نشد.")
        if grant["user_id"] != user["id"] and is_admin(user):
            pass
        now = iso()
        connection.execute(
            "UPDATE connector_grants SET status = 'revoked', revoked_at = ? WHERE id = ?",
            (now, grant_id),
        )
        connection.execute(
            "UPDATE connector_requests SET status = 'revoked', updated_at = ? WHERE id = ?",
            (now, grant["request_id"]),
        )
        audit("solarsanj_connector", "revoked", actor_user_id=user["id"], detail={"grant_id": grant_id}, connection=connection)
    return {"grant_id": grant_id, "status": "revoked"}


def fetch_remote_project(base: str, token: str, external_project_id: str) -> dict:
    url = base.rstrip("/") + "/projects/" + quote(external_project_id, safe="")
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
    response = httpx.get(url, headers=headers, timeout=20)
    response.raise_for_status()
    body = response.json()
    if not isinstance(body, dict):
        raise PanelError(502, "CONNECTOR_READ_INVALID", "پاسخ سرویس سولارسنج قابل استفاده نبود.")
    return body


def pull(user, grant_id: str) -> dict:
    base = settings.connector_api_base()
    token = settings.connector_api_token()
    if not base.startswith("https://") or not token:
        raise PanelError(
            503,
            "CONNECTOR_READ_NOT_CONFIGURED",
            "خواندن اطلاعات از سرویس سولارسنج هنوز پیکربندی نشده است. دسترسی مستقیم به پایگاه داده آن انجام نمی‌شود.",
        )
    view = subscription_view(user)
    if not view["active"]:
        raise PanelError(403, "SUBSCRIPTION_REQUIRED", "خواندن پروژه متصل به اشتراک فعال نیاز دارد.")
    with transaction() as connection:
        grant = connection.execute(
            """
            SELECT g.*, r.external_project_id
            FROM connector_grants g
            JOIN connector_requests r ON r.id = g.request_id
            WHERE g.id = ? AND g.user_id = ? AND g.status = 'active'
            """,
            (grant_id, user["id"]),
        ).fetchone()
        if grant is None:
            raise PanelError(404, "GRANT_NOT_FOUND", "مجوز فعال پیدا نشد.")
        try:
            snapshot = fetch_remote_project(base, token, grant["external_project_id"])
        except PanelError:
            raise
        except Exception:
            audit("solarsanj_connector", "pull_failed", actor_user_id=user["id"], connection=connection)
            raise PanelError(502, "CONNECTOR_READ_FAILED", "خواندن پروژه از سرویس سولارسنج انجام نشد.") from None
        encoded = json.dumps(snapshot, ensure_ascii=False)
        if len(encoded) > 100_000:
            raise PanelError(413, "CONNECTOR_PAYLOAD_TOO_LARGE", "حجم داده دریافتی بیش از حد مجاز است.")
        now = iso()
        connection.execute(
            """
            UPDATE projects
            SET external_snapshot_json = ?, updated_at = ?
            WHERE id = ? AND user_id = ?
            """,
            (encoded, now, grant["project_id"], user["id"]),
        )
        audit("solarsanj_connector", "pulled", actor_user_id=user["id"], detail={"grant_id": grant_id}, connection=connection)
    return {"grant_id": grant_id, "project_id": grant["project_id"], "stored": True}


def _owns_request(user, request) -> bool:
    if request["vida_user_id"] and request["vida_user_id"] == user["id"]:
        return True
    email = (request["vida_user_email"] or "").lower()
    return bool(email) and email == user["email"].lower()
