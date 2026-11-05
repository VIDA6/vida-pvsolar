"""Executable coverage for the independent VIDA AI panel."""
from __future__ import annotations

import json
import time
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient
from starlette.routing import Mount

from app.auth import MCPHTTPAuthorizationMiddleware
from app.main import app
from app.panel.db import reset_ready_cache
from app.panel.payments import Verification, apply_verification
from app.services.integration_security import sign_payload

HEADER = {"X-VIDA-Panel": "1"}


@pytest.fixture()
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("VIDA_PANEL_DB_PATH", str(tmp_path / "panel.sqlite3"))
    monkeypatch.setenv("VIDA_PANEL_SECRET", "test-secret-value")
    monkeypatch.setenv("VIDA_PANEL_DEV_OUTBOX", "true")
    monkeypatch.setenv("VIDA_PANEL_OUTBOX_DIR", str(tmp_path / "outbox"))
    monkeypatch.setenv("VIDA_ENVIRONMENT", "development")
    monkeypatch.delenv("RENDER", raising=False)
    monkeypatch.delenv("VIDA_PANEL_PAYMENT_MODE", raising=False)
    monkeypatch.delenv("VIDA_PANEL_ADMIN_EMAILS", raising=False)
    monkeypatch.delenv("VIDA_ZARINPAL_MERCHANT_ID", raising=False)
    monkeypatch.delenv("VIDA_PANEL_GOOGLE_CLIENT_ID", raising=False)
    reset_ready_cache()
    return tmp_path


@pytest.fixture()
def client(env):
    return TestClient(app)


def _headers(csrf: str | None = None) -> dict:
    headers = dict(HEADER)
    if csrf:
        headers["X-CSRF-Token"] = csrf
    return headers


def _code(env: Path, email: str) -> str:
    return (env / "outbox" / f"{email}.txt").read_text(encoding="utf-8").strip()


def login(client: TestClient, env: Path, email: str = "user@example.com") -> str:
    requested = client.post("/panel/api/auth/email/request", json={"email": email}, headers=HEADER)
    assert requested.status_code == 202
    assert "code" not in requested.json()
    verified = client.post(
        "/panel/api/auth/email/verify",
        json={"email": email, "code": _code(env, email)},
        headers=HEADER,
    )
    assert verified.status_code == 200
    return verified.json()["csrf_token"]


def grant(admin: TestClient, csrf: str, user_id: str, plan: str = "monthly") -> str:
    response = admin.post(
        "/panel/api/admin/subscriptions/grant",
        json={"user_id": user_id, "plan": plan},
        headers=_headers(csrf),
    )
    assert response.status_code == 200
    return response.json()["subscription_id"]


def test_public_domain_opens_the_panel_without_taking_over_other_hosts(client):
    site = TestClient(app, base_url="https://vida-ai.solarsanj.ir")
    opened = site.get("/", follow_redirects=False)
    assert opened.status_code == 200
    assert "VIDA AI" in opened.text
    assert site.get("/health").status_code == 200
    # Dedicated domain serves corrected pricing UI; other hosts keep commerce /pricing.
    pricing = site.get("/pricing", follow_redirects=False)
    assert pricing.status_code == 200
    assert "VIDA AI" in pricing.text
    other = client.get("/", follow_redirects=False)
    assert other.status_code != 200 or "custom-wordmark" not in (other.text or "")
    commerce = client.get("/pricing")
    assert commerce.status_code == 200
    assert "ارزیابی تکی پروژه" in commerce.text


def test_panel_accepts_https_origin_behind_the_proxy(client, env):
    from starlette.requests import Request

    from app.panel.errors import PanelError
    from app.panel.security import origin_allowed

    def make(origin: str, host: str = "vida-ai.solarsanj.ir") -> Request:
        scope = {
            "type": "http",
            "http_version": "1.1",
            "method": "POST",
            "scheme": "http",
            "path": "/panel/api/auth/email/request",
            "raw_path": b"/panel/api/auth/email/request",
            "query_string": b"",
            "headers": [(b"host", host.encode()), (b"origin", origin.encode())],
            "client": ("127.0.0.1", 1234),
            "server": (host, 80),
        }
        return Request(scope)

    origin_allowed(make("https://vida-ai.solarsanj.ir"))
    with pytest.raises(PanelError) as denied:
        origin_allowed(make("https://evil.example"))
    assert denied.value.code == "ORIGIN_REJECTED"


def test_health_and_existing_surfaces_remain(client):
    assert client.get("/health").status_code == 200
    assert client.get("/pricing").status_code == 200
    mounts = [route for route in app.routes if isinstance(route, Mount)]
    assert mounts and mounts[-1].path == ""
    assert isinstance(mounts[-1].app, MCPHTTPAuthorizationMiddleware)


def test_email_signup_login_logout_and_limits(client, env, monkeypatch):
    csrf = login(client, env)
    session = client.get("/panel/api/session", headers=HEADER)
    assert session.status_code == 200
    assert session.json()["user"]["email"] == "user@example.com"
    assert session.json()["user"]["role"] == "user"
    rejected = client.patch(
        "/panel/api/account",
        json={"display_name": "کاربر", "role": "admin"},
        headers=_headers(csrf),
    )
    assert rejected.status_code == 422

    logged_out = client.post("/panel/api/auth/logout", json={}, headers=_headers(csrf))
    assert logged_out.status_code == 200
    assert client.get("/panel/api/dashboard").status_code == 401

    fresh = client.post("/panel/api/auth/email/request", json={"email": "user@example.com"}, headers=HEADER)
    assert fresh.status_code == 202
    for _ in range(5):
        wrong = client.post(
            "/panel/api/auth/email/verify",
            json={"email": "user@example.com", "code": "000000"},
            headers=HEADER,
        )
        assert wrong.status_code == 401
        assert wrong.json()["code"] == "CODE_REJECTED"
    locked = client.post(
        "/panel/api/auth/email/verify",
        json={"email": "user@example.com", "code": _code(env, "user@example.com")},
        headers=HEADER,
    )
    assert locked.status_code == 429
    assert locked.json()["code"] == "CODE_LOCKED"

    monkeypatch.setenv("VIDA_PANEL_OTP_EMAIL_LIMIT", "1")
    first = client.post("/panel/api/auth/email/request", json={"email": "other@example.com"}, headers=HEADER)
    assert first.status_code == 202
    second = client.post("/panel/api/auth/email/request", json={"email": "other@example.com"}, headers=HEADER)
    assert second.status_code == 429


def test_expired_code_and_production_email_stays_disabled(client, env, monkeypatch):
    client.post("/panel/api/auth/email/request", json={"email": "expire@example.com"}, headers=HEADER)
    from app.panel.db import transaction

    with transaction() as connection:
        connection.execute("UPDATE email_codes SET expires_at = '2000-01-01T00:00:00+00:00'")
    expired = client.post(
        "/panel/api/auth/email/verify",
        json={"email": "expire@example.com", "code": _code(env, "expire@example.com")},
        headers=HEADER,
    )
    assert expired.status_code == 401
    assert expired.json()["code"] == "CODE_EXPIRED"

    monkeypatch.setenv("VIDA_ENVIRONMENT", "production")
    disabled = client.post("/panel/api/auth/email/request", json={"email": "prod@example.com"}, headers=HEADER)
    assert disabled.status_code == 503
    assert disabled.json()["code"] == "EMAIL_DELIVERY_NOT_CONFIGURED"


def test_google_login_does_not_link_by_email_alone(env, monkeypatch):
    monkeypatch.setenv("VIDA_PANEL_GOOGLE_CLIENT_ID", "client")
    monkeypatch.setenv("VIDA_PANEL_GOOGLE_CLIENT_SECRET", "secret")
    monkeypatch.setenv("VIDA_PANEL_GOOGLE_REDIRECT_URI", "http://127.0.0.1:8080/panel/api/auth/google/callback")
    claims = {"sub": "google-subject-1", "email": "user@example.com", "email_verified": True, "name": "گوگل"}

    def exchange(code: str):
        assert code == "auth-code"
        return claims

    monkeypatch.setattr("app.panel.auth_service.exchange_google_code", exchange)
    owner, google = TestClient(app), TestClient(app)
    try:
        login(owner, env, "user@example.com")
        start = google.get("/panel/api/auth/google/start", follow_redirects=False)
        state = parse_qs(urlparse(start.headers["location"]).query)["state"][0]
        refused = google.get(
            "/panel/api/auth/google/callback",
            params={"code": "auth-code", "state": state},
            follow_redirects=False,
        )
        assert refused.status_code == 302
        assert refused.headers["location"] == "/login?notice=GOOGLE_LINK_REFUSED"
        from app.panel.db import read

        with read() as connection:
            row = connection.execute("SELECT google_sub FROM users WHERE email = ?", ("user@example.com",)).fetchone()
        assert row["google_sub"] is None

        claims["email"] = "fresh@example.com"
        start = google.get("/panel/api/auth/google/start", follow_redirects=False)
        state = parse_qs(urlparse(start.headers["location"]).query)["state"][0]
        created = google.get(
            "/panel/api/auth/google/callback",
            params={"code": "auth-code", "state": state},
            follow_redirects=False,
        )
        assert created.status_code == 302
        session = google.get("/panel/api/session", headers=HEADER)
        assert session.status_code == 200
        assert session.json()["user"]["google_connected"] is True
        google.post("/panel/api/auth/logout", json={}, headers=_headers(session.json()["csrf_token"]))
        assert google.get("/panel/api/dashboard").status_code == 401
    finally:
        owner.close()
        google.close()


def test_projects_are_private_and_saved(client, env):
    csrf = login(client, env, "owner@example.com")
    created = client.post(
        "/panel/api/projects",
        json={"name": "نیروگاه پشت‌بام", "description": "نمونه", "location_note": "تهران"},
        headers=_headers(csrf),
    )
    assert created.status_code == 200
    project_id = created.json()["id"]
    renamed = client.patch(
        f"/panel/api/projects/{project_id}",
        json={"name": "نیروگاه ویرایش‌شده"},
        headers=_headers(csrf),
    )
    assert renamed.json()["name"] == "نیروگاه ویرایش‌شده"
    other = TestClient(app)
    other_csrf = login(other, env, "other@example.com")
    missing = other.get(f"/panel/api/projects/{project_id}", headers=HEADER)
    assert missing.status_code == 404
    blocked = other.patch(
        f"/panel/api/projects/{project_id}",
        json={"name": "ربوده"},
        headers=_headers(other_csrf),
    )
    assert blocked.status_code == 404
    other.close()


def _admin_and_user(env):
    admin = TestClient(app)
    user = TestClient(app)
    admin_csrf = login(admin, env, "admin@example.com")
    user_csrf = login(user, env, "member@example.com")
    return admin, admin_csrf, user, user_csrf


def test_subscription_expiry_lifetime_and_paid_tool_gate(env, monkeypatch):
    monkeypatch.setenv("VIDA_PANEL_ADMIN_EMAILS", "admin@example.com")
    admin, admin_csrf, user, user_csrf = _admin_and_user(env)
    try:
        assert admin.get("/panel/api/admin/overview", headers=HEADER).status_code == 200
        assert user.get("/panel/api/admin/overview", headers=HEADER).status_code == 403
        user_id = user.get("/panel/api/session", headers=HEADER).json()["user"]["id"]
        denied = user.post(
            "/panel/api/engineering/run",
            json={"tool": "system_sizing", "inputs": {"peak_load_kw": 5, "module_power_w": 500, "target_dc_ac_ratio": 1.2}},
            headers=_headers(user_csrf),
        )
        assert denied.status_code == 403
        assert denied.json()["code"] == "SUBSCRIPTION_REQUIRED"

        monthly = grant(admin, admin_csrf, user_id, "monthly")
        from app.panel.db import read, transaction

        with transaction() as connection:
            connection.execute(
                "UPDATE subscriptions SET expires_at = '2000-01-01T00:00:00+00:00' WHERE id = ?",
                (monthly,),
            )
        expired = user.post(
            "/panel/api/engineering/run",
            json={"tool": "system_sizing", "inputs": {"peak_load_kw": 5, "module_power_w": 500, "target_dc_ac_ratio": 1.2}},
            headers=_headers(user_csrf),
        )
        assert expired.status_code == 403
        with read() as connection:
            status = connection.execute("SELECT status FROM subscriptions WHERE id = ?", (monthly,)).fetchone()["status"]
        assert status == "expired"

        lifetime = grant(admin, admin_csrf, user_id, "lifetime")
        with read() as connection:
            row = connection.execute("SELECT expires_at, status FROM subscriptions WHERE id = ?", (lifetime,)).fetchone()
        assert row["expires_at"] is None and row["status"] == "active"
        priced = admin.put(
            "/panel/api/admin/plans/lifetime",
            json={"quota_limit": 1, "price_irr": 150000000},
            headers=_headers(admin_csrf),
        )
        assert priced.status_code == 200
        ran = user.post(
            "/panel/api/engineering/run",
            json={"tool": "system_sizing", "inputs": {"peak_load_kw": 5, "module_power_w": 500, "target_dc_ac_ratio": 1.2}},
            headers=_headers(user_csrf),
        )
        assert ran.status_code == 200
        assert ran.json()["result"]["result"]["module_count"] == 12
        blocked = user.post(
            "/panel/api/engineering/run",
            json={"tool": "system_sizing", "inputs": {"peak_load_kw": 5, "module_power_w": 500, "target_dc_ac_ratio": 1.2}},
            headers=_headers(user_csrf),
        )
        assert blocked.status_code == 403
        assert blocked.json()["code"] == "QUOTA_EXHAUSTED"
        admin.put("/panel/api/admin/plans/lifetime", json={"quota_limit": 5}, headers=_headers(admin_csrf))
        again = user.post(
            "/panel/api/engineering/run",
            json={
                "tool": "financial_model",
                "inputs": {
                    "capex": 1000,
                    "annual_opex": 10,
                    "annual_generation_kwh": 1000,
                    "electricity_value_per_kwh": 0.2,
                    "currency": "EUR",
                    "revenue_escalation_fraction": 0,
                    "opex_escalation_fraction": 0,
                    "degradation_fraction": 0.005,
                    "discount_rate": 0.05,
                    "project_life_years": 5,
                },
            },
            headers=_headers(user_csrf),
        )
        assert again.status_code == 200
        assert len(again.json()["chart"]["points"]) == 6
        report = user.get(f"/panel/api/analyses/{ran.json()['id']}/report", headers=HEADER)
        assert report.status_code == 200
        assert "12" in report.text
        stranger = TestClient(app)
        try:
            login(stranger, env, "stranger@example.com")
            assert stranger.get(f"/panel/api/analyses/{ran.json()['id']}", headers=HEADER).status_code == 404
        finally:
            stranger.close()
        extend = admin.post(
            f"/panel/api/admin/subscriptions/{lifetime}/extend",
            json={"days": 30},
            headers=_headers(admin_csrf),
        )
        assert extend.status_code == 409
    finally:
        admin.close()
        user.close()


def _pending(user_id: str, authority: str, amount: int = 999) -> None:
    from app.panel.db import iso, transaction
    from app.panel.security import new_token

    now = iso()
    with transaction() as connection:
        connection.execute(
            """
            INSERT INTO transactions (
                id, user_id, plan_key, gateway, amount_minor, currency, status,
                settlement_mode, authority, idempotency_key, created_at, updated_at
            ) VALUES (?, ?, 'monthly', 'zarinpal', ?, 'IRR', 'pending', 'live', ?, ?, ?, ?)
            """,
            (new_token(), user_id, amount, authority, "key-" + authority, now, now),
        )


def test_payments_do_not_activate_without_live_verification(client, env, monkeypatch):
    login(client, env, "payer@example.com")
    user_id = client.get("/panel/api/session", headers=HEADER).json()["user"]["id"]
    checkout = client.post(
        "/panel/api/payments/checkout",
        json={"plan": "monthly", "gateway": "zarinpal", "idempotency_key": "idem-1234567890abcd"},
        headers=_headers(client.get("/panel/api/session", headers=HEADER).json()["csrf_token"]),
    )
    assert checkout.status_code == 503
    callback = client.get(
        "/panel/api/payments/zarinpal/callback",
        params={"Authority": "AUTH-FAKE", "Status": "OK"},
        follow_redirects=False,
    )
    assert callback.status_code == 302
    assert "PAYMENTS_DISABLED" in callback.headers["location"]

    _pending(user_id, "AUTH-SANDBOX")
    sandbox = apply_verification(
        gateway="zarinpal",
        authority="AUTH-SANDBOX",
        verification=Verification(ok=True, gateway_ref="sandbox-ref", paid_amount_minor=999),
        mode="live",
    )
    assert sandbox["status"] == "verified_sandbox"
    assert sandbox["settlement_mode"] == "sandbox"
    assert sandbox["subscription_id"] is None

    monkeypatch.setenv("VIDA_PANEL_PAYMENT_MODE", "live")
    monkeypatch.setenv("VIDA_ZARINPAL_MERCHANT_ID", "merchant-test")
    _pending(user_id, "AUTH-FAIL", 999)

    def declined(gateway, authority, amount):
        return Verification(ok=False, failure_reason="DECLINED", paid_amount_minor=amount)

    monkeypatch.setattr("app.panel.payments.verify_with_gateway", declined)
    failed = client.get(
        "/panel/api/payments/zarinpal/callback",
        params={"Authority": "AUTH-FAIL", "Status": "OK"},
        follow_redirects=False,
    )
    assert failed.status_code == 302
    from app.panel.db import read

    with read() as connection:
        row = connection.execute("SELECT status, subscription_id FROM transactions WHERE authority = 'AUTH-FAIL'").fetchone()
        subs = connection.execute("SELECT COUNT(*) AS n FROM subscriptions").fetchone()["n"]
    assert row["status"] == "failed" and row["subscription_id"] is None
    assert subs == 0

    _pending(user_id, "AUTH-DUP", 999)
    calls = {"n": 0}

    def verified(gateway, authority, amount):
        calls["n"] += 1
        return Verification(ok=True, already_verified=calls["n"] > 1, gateway_ref="ref-1", paid_amount_minor=amount)

    monkeypatch.setattr("app.panel.payments.verify_with_gateway", verified)
    first = client.get("/panel/api/payments/zarinpal/callback", params={"Authority": "AUTH-DUP", "Status": "OK"}, follow_redirects=False)
    second = client.get("/panel/api/payments/zarinpal/callback", params={"Authority": "AUTH-DUP", "Status": "OK"}, follow_redirects=False)
    assert first.status_code == second.status_code == 302
    with read() as connection:
        count = connection.execute("SELECT COUNT(*) AS n FROM subscriptions WHERE source = 'payment'").fetchone()["n"]
        linked = connection.execute("SELECT subscription_id, status, settlement_mode FROM transactions WHERE authority = 'AUTH-DUP'").fetchone()
    assert count == 1
    assert linked["status"] == "verified_live"
    assert linked["subscription_id"]
    assert "activated" in first.headers["location"]


def test_connector_is_signed_scoped_and_revocable(env, monkeypatch):
    monkeypatch.setenv("VIDA_PANEL_ADMIN_EMAILS", "admin@example.com")
    closed = TestClient(app)
    try:
        missing = closed.post("/panel/api/connectors/solarsanj/requests", content=b"{}", headers={"X-VIDA-Timestamp": "1", "X-VIDA-Signature": "0" * 64})
        assert missing.status_code == 503
    finally:
        closed.close()

    monkeypatch.setenv("VIDA_PANEL_SOLARSANJ_CONNECTOR_SECRET", "connector-secret")
    admin, admin_csrf, user, user_csrf = _admin_and_user(env)
    try:
        body = json.dumps({
            "external_subject": "solarsanj-user",
            "external_project_id": "SS-1",
            "vida_user_email": "member@example.com",
            "engineering": {"site": "کرج", "source": "solarsanj-push"},
        }).encode()
        stamp = str(int(time.time()))
        bad = user.post(
            "/panel/api/connectors/solarsanj/requests",
            content=body,
            headers={"X-VIDA-Timestamp": stamp, "X-VIDA-Signature": "a" * 64},
        )
        assert bad.status_code == 401
        accepted = user.post(
            "/panel/api/connectors/solarsanj/requests",
            content=body,
            headers={"X-VIDA-Timestamp": stamp, "X-VIDA-Signature": sign_payload("connector-secret", stamp, body)},
        )
        assert accepted.status_code == 202
        request_id = accepted.json()["id"]
        project = user.post("/panel/api/projects", json={"name": "پروژه متصل"}, headers=_headers(user_csrf))
        denied = user.post(
            f"/panel/api/connectors/solarsanj/{request_id}/approve",
            json={"project_id": project.json()["id"]},
            headers=_headers(user_csrf),
        )
        assert denied.status_code == 403
        grant(admin, admin_csrf, user.get("/panel/api/session", headers=HEADER).json()["user"]["id"], "annual")
        approved = user.post(
            f"/panel/api/connectors/solarsanj/{request_id}/approve",
            json={"project_id": project.json()["id"]},
            headers=_headers(user_csrf),
        )
        assert approved.status_code == 200
        stored = user.get(f"/panel/api/projects/{project.json()['id']}", headers=HEADER)
        assert stored.json()["external_snapshot"]["site"] == "کرج"
        pull = user.post(
            f"/panel/api/connectors/solarsanj/grants/{approved.json()['grant_id']}/pull",
            json={},
            headers=_headers(user_csrf),
        )
        assert pull.status_code == 503
        assert pull.json()["code"] == "CONNECTOR_READ_NOT_CONFIGURED"
        revoked = user.post(
            f"/panel/api/connectors/solarsanj/grants/{approved.json()['grant_id']}/revoke",
            json={},
            headers=_headers(user_csrf),
        )
        assert revoked.json()["status"] == "revoked"
    finally:
        admin.close()
        user.close()


def test_resend_delivery_without_smtp(env, monkeypatch):
    """Resend HTTPS is sufficient for production email OTP."""
    from app.panel import auth_service
    monkeypatch.setenv("VIDA_ENVIRONMENT", "production")
    monkeypatch.setenv("RESEND_API_KEY", "re_test_placeholder")
    monkeypatch.setenv("VIDA_EMAIL_FROM", "VIDA AI <login@mail.solarsanj.ir>")
    monkeypatch.delenv("VIDA_PANEL_SMTP_HOST", raising=False)
    monkeypatch.delenv("VIDA_PANEL_SMTP_FROM", raising=False)
    sent = []

    class Response:
        def raise_for_status(self):
            pass

    def fake_post(url, **kwargs):
        sent.append((url, kwargs))
        return Response()

    monkeypatch.setattr(auth_service.httpx, "post", fake_post)
    assert auth_service.email_delivery_enabled()
    c = TestClient(app)
    response = c.post(
        "/panel/api/auth/email/request",
        json={"email": "resend-test@example.com"},
        headers=HEADER,
    )
    assert response.status_code == 202
    assert len(sent) == 1
    assert sent[0][0] == "https://api.resend.com/emails"
    assert sent[0][1]["json"]["from"] == "VIDA AI <login@mail.solarsanj.ir>"
    assert sent[0][1]["json"]["to"] == ["resend-test@example.com"]
    assert "re_test_placeholder" not in str(sent[0][1]["json"])
    body = sent[0][1]["json"]["text"]
    assert "\n" in body
    assert "\\n" not in body


def test_resend_failure_does_not_expose_credentials(env, monkeypatch):
    from app.panel import auth_service
    monkeypatch.setenv("RESEND_API_KEY", "re_test_placeholder")
    monkeypatch.setenv("VIDA_EMAIL_FROM", "VIDA AI <login@mail.solarsanj.ir>")
    def failed_post(*args, **kwargs):
        raise auth_service.httpx.ConnectError("connection unavailable")
    monkeypatch.setattr(auth_service.httpx, "post", failed_post)
    c = TestClient(app)
    response = c.post(
        "/panel/api/auth/email/request",
        json={"email": "failure@example.com"},
        headers=HEADER,
    )
    assert response.status_code == 502
    assert "re_test_placeholder" not in response.text


def test_missing_production_secret_is_a_clear_login_error(env, monkeypatch):
    monkeypatch.delenv("VIDA_PANEL_SECRET", raising=False)
    monkeypatch.setenv("VIDA_ENVIRONMENT", "production")
    monkeypatch.setenv("RENDER", "true")
    monkeypatch.setenv("RESEND_API_KEY", "re_test_placeholder")
    monkeypatch.setenv("VIDA_EMAIL_FROM", "login@example.com")
    monkeypatch.setenv("VIDA_PANEL_GOOGLE_CLIENT_ID", "google-client")
    monkeypatch.setenv("VIDA_PANEL_GOOGLE_CLIENT_SECRET", "google-secret")
    monkeypatch.setenv(
        "VIDA_PANEL_GOOGLE_REDIRECT_URI",
        "https://vida-ai.solarsanj.ir/panel/api/auth/google/callback",
    )
    client = TestClient(app)
    email = client.post(
        "/panel/api/auth/email/request",
        json={"email": "secret-check@example.com"},
        headers=HEADER,
    )
    assert email.status_code == 503
    assert email.json()["code"] == "PANEL_SECRET_MISSING"
    assert email.json().get("ok") is not True
    assert "re_test_placeholder" not in email.text
    assert "google-secret" not in email.text
    google = client.get("/panel/api/auth/google/start", follow_redirects=False)
    assert google.status_code == 302
    assert google.headers["location"] == "/login?notice=PANEL_SECRET_MISSING"
    assert "google-secret" not in google.headers["location"]


def test_google_callback_and_start_keep_the_configured_redirect(env, monkeypatch):
    monkeypatch.setenv("VIDA_PANEL_GOOGLE_CLIENT_ID", "google-client")
    monkeypatch.setenv("VIDA_PANEL_GOOGLE_CLIENT_SECRET", "google-secret")
    redirect = "https://vida-ai.solarsanj.ir/panel/api/auth/google/callback"
    monkeypatch.setenv("VIDA_PANEL_GOOGLE_REDIRECT_URI", redirect)
    client = TestClient(app)
    missing = client.get("/panel/api/auth/google/callback", follow_redirects=False)
    assert missing.status_code == 302
    assert missing.headers["location"] == "/login?notice=GOOGLE_CALLBACK_INCOMPLETE"
    start = client.get("/panel/api/auth/google/start", follow_redirects=False)
    assert start.status_code == 302
    parsed = urlparse(start.headers["location"])
    query = parse_qs(parsed.query)
    assert parsed.netloc == "accounts.google.com"
    assert query["redirect_uri"] == [redirect]
    assert query["state"][0]
    assert "google-secret" not in start.headers["location"]


def test_explicit_unwritable_database_is_a_login_failure(tmp_path, monkeypatch):
    blocked = tmp_path / "blocked"
    blocked.mkdir()
    blocked.chmod(0o555)
    monkeypatch.setenv("VIDA_PANEL_DB_PATH", str(blocked / "panel.sqlite3"))
    monkeypatch.setenv("VIDA_PANEL_SECRET", "test-secret-value")
    monkeypatch.setenv("VIDA_ENVIRONMENT", "development")
    monkeypatch.setenv("VIDA_PANEL_DEV_OUTBOX", "true")
    monkeypatch.setenv("VIDA_PANEL_OUTBOX_DIR", str(tmp_path / "outbox"))
    monkeypatch.delenv("RENDER", raising=False)
    monkeypatch.setenv("VIDA_PANEL_GOOGLE_CLIENT_ID", "google-client")
    monkeypatch.setenv("VIDA_PANEL_GOOGLE_CLIENT_SECRET", "google-secret")
    monkeypatch.setenv("VIDA_PANEL_GOOGLE_REDIRECT_URI", "https://vida-ai.solarsanj.ir/panel/api/auth/google/callback")
    reset_ready_cache()
    try:
        client = TestClient(app)
        email = client.post(
            "/panel/api/auth/email/request",
            json={"email": "db-check@example.com"},
            headers=HEADER,
        )
        assert email.status_code == 503
        assert email.json()["code"] == "PANEL_DB_UNAVAILABLE"
        google = client.get("/panel/api/auth/google/start", follow_redirects=False)
        assert google.status_code == 302
        assert google.headers["location"] == "/login?notice=PANEL_DB_UNAVAILABLE"
    finally:
        blocked.chmod(0o755)
        reset_ready_cache()


def test_default_database_falls_back_when_workdir_is_not_writable(tmp_path, monkeypatch):
    blocked = tmp_path / "app"
    home = tmp_path / "home"
    blocked.mkdir()
    home.mkdir()
    blocked.chmod(0o555)
    monkeypatch.chdir(blocked)
    monkeypatch.delenv("VIDA_PANEL_DB_PATH", raising=False)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("VIDA_PANEL_SECRET", "test-secret-value")
    monkeypatch.setenv("VIDA_ENVIRONMENT", "development")
    monkeypatch.setenv("VIDA_PANEL_DEV_OUTBOX", "true")
    monkeypatch.setenv("VIDA_PANEL_OUTBOX_DIR", str(tmp_path / "outbox"))
    monkeypatch.delenv("RENDER", raising=False)
    reset_ready_cache()
    try:
        client = TestClient(app)
        catalog = client.get("/panel/api/plans/public")
        assert catalog.status_code == 200
        assert (home / ".vida" / "vida_panel.sqlite3").is_file()
        csrf = login(client, tmp_path, "fallback@example.com")
        session = client.get("/panel/api/session", headers=HEADER)
        assert session.status_code == 200
        assert session.json()["user"]["email"] == "fallback@example.com"
        logged_out = client.post("/panel/api/auth/logout", json={}, headers=_headers(csrf))
        assert logged_out.status_code == 200
        assert client.get("/panel/api/session", headers=HEADER).status_code == 401
    finally:
        blocked.chmod(0o755)
        reset_ready_cache()


def test_container_image_creates_writable_panel_data_directory():
    text = Path("Dockerfile").read_text(encoding="utf-8")
    assert "mkdir -p /app/data" in text
    assert "chown vida:vida /app/data" in text
    assert text.index("mkdir -p /app/data") < text.index("\nUSER vida")
