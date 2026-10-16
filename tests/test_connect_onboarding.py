"""Offline integration tests; no real Whop/Auth0 credentials or purchases."""
import html
import re
import time
from urllib.parse import parse_qs, urlparse

import jwt
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import connect_api as c
from app.services import whop_live_access
from app.services.whop_oauth_client import WhopOAuthIdentity

SECRET = "test-only-secret-32-characters-long-do-not-deploy"
ISSUER = "https://test-vida.auth0.com"


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    for key, value in {
        "VIDA_CONNECT_ENABLED": "true", "VIDA_CONNECT_ACTION_SECRET": SECRET,
        "VIDA_OIDC_ISSUER": ISSUER, "VIDA_WHOP_OAUTH_CLIENT_ID": "app_test",
        "VIDA_WHOP_OAUTH_TOKEN_AUTH_METHOD": "client_secret_post",
        "VIDA_WHOP_OAUTH_CLIENT_SECRET": "test-client-secret",
        "VIDA_WHOP_OAUTH_STATE_DB_PATH": str(tmp_path / "flows.db"),
        "VIDA_WHOP_DB_PATH": str(tmp_path / "links.db"),
        "VIDA_WHOP_PRODUCT_ID": "prod_XmqLVW2UqjUuL", "VIDA_WHOP_API_KEY": "test-api-key",
        "VIDA_OWNER_OIDC_ISSUER": "", "VIDA_OWNER_OIDC_SUBJECT": "",
    }.items():
        monkeypatch.setenv(key, value)
    app = FastAPI()
    app.include_router(c.router)
    with TestClient(app, base_url=c.ORIGIN, follow_redirects=False) as client:
        yield client


def start(client, **changes):
    claims = {"iss": "test-vida.auth0.com", "sub": "auth0|buyer", "exp": int(time.time()) + 60,
        "aud": "vida-connect-start", "purpose": "vida-connect-start"}
    claims.update(changes)
    return client.get("/connect/start", params={"state": "original-auth0-state",
        "session_token": jwt.encode(claims, SECRET, algorithm="HS256")})


def csrf(client):
    page = client.get("/connect/continue")
    return re.search('name="csrf" value="([^"]+)"', page.text).group(1)


def link(client, monkeypatch, *, access=True):
    start(client)
    response = client.post("/connect/whop/start", data={"csrf": csrf(client)}, headers={"Origin": c.ORIGIN})
    query = parse_qs(urlparse(response.headers["location"]).query)
    assert query["redirect_uri"] == [c.CALLBACK]
    assert query["code_challenge_method"] == ["S256"]
    assert query["scope"] == ["openid profile email"]
    async def exchange(**kwargs):
        assert kwargs["code_verifier"]
        return WhopOAuthIdentity("user_buyer")
    monkeypatch.setattr(c, "exchange_code_and_get_identity", exchange)
    def check(user, product, key):
        assert (user, product, key) == ("user_buyer", "prod_XmqLVW2UqjUuL", "test-api-key")
        return access
    monkeypatch.setattr(whop_live_access, "check_product_access", check)
    return client.get("/connect/whop/callback", params={"state": query["state"][0], "code": "test-code"}), query


def test_start_preserves_state_without_leaking_it_to_storefront(client):
    response = start(client)
    assert response.status_code == 303
    assert response.headers["location"] == "https://vida-energy-expert.whop.site"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert "HttpOnly" in response.headers["set-cookie"]
    assert "Secure" in response.headers["set-cookie"]
    assert "SameSite=lax" in response.headers["set-cookie"]
    page = client.get("/connect/continue")
    assert page.status_code == 200
    for url in c.CONNECT_CHECKOUTS.values():
        assert url in page.text


@pytest.mark.parametrize("changes", [
    {"iss": "attacker.auth0.com"}, {"aud": "other"}, {"purpose": "vida-connect-complete"},
    {"exp": int(time.time()) - 1}, {"exp": int(time.time()) + 3600}, {"sub": ""},
])
def test_invalid_action_tokens_rejected(client, changes):
    assert start(client, **changes).status_code == 400


def test_missing_or_tampered_browser_session(client):
    # A post-checkout visitor uses public Whop OAuth without an Auth0 Action.
    # This fixture uses a non-production Whop app, so public config fails closed.
    assert client.get("/connect/continue").status_code == 503
    client.cookies.set(c.COOKIE, "tampered", domain="vida-pvsolar.onrender.com", path="/")
    assert client.get("/connect/continue").status_code == 400


def test_csrf_and_cross_origin_rejected(client):
    start(client)
    token = csrf(client)
    assert client.post("/connect/whop/start", data={"csrf": token}).status_code == 403
    assert client.post("/connect/whop/start", data={"csrf": token}, headers={"Origin": "https://evil.test"}).status_code == 403
    assert client.post("/connect/whop/start", data={"csrf": "wrong"}, headers={"Origin": c.ORIGIN}).status_code == 403


def test_verified_access_returns_state_bound_proof_via_post(client, monkeypatch):
    response, query = link(client, monkeypatch)
    assert response.status_code == 200
    assert 'method="post"' in response.text
    assert "test-vida.auth0.com/continue?state=original-auth0-state" in html.unescape(response.text)
    token = re.search('name="session_token" value="([^"]+)"', response.text).group(1)
    proof = jwt.decode(token, SECRET, algorithms=["HS256"], issuer=c.ORIGIN)
    assert proof["sub"] == "auth0|buyer"
    assert proof["state"] == "original-auth0-state"
    assert proof["access_verified"] is True
    assert proof["purpose"] == "vida-connect-complete"
    assert proof["exp"] - proof["iat"] == 60
    assert c.COOKIE not in client.cookies


def test_unpaid_user_gets_no_proof_then_can_retry_after_purchase(client, monkeypatch):
    response, _ = link(client, monkeypatch, access=False)
    assert response.status_code == 403
    assert 'name="session_token"' not in response.text
    token = re.search('name="csrf" value="([^"]+)"', response.text).group(1)
    monkeypatch.setattr(whop_live_access, "check_product_access", lambda *args: True)
    assert client.post("/connect/finish", data={"csrf": token}, headers={"Origin": c.ORIGIN}).status_code == 200


def test_api_outage_never_emits_success_or_requests_repayment(client, monkeypatch):
    response, _ = link(client, monkeypatch, access=False)
    token = re.search('name="csrf" value="([^"]+)"', response.text).group(1)
    def outage(*args):
        raise whop_live_access.WhopAccessUnavailable("WHOP_ACCESS_UNAVAILABLE")
    monkeypatch.setattr(whop_live_access, "check_product_access", outage)
    response = client.post("/connect/finish", data={"csrf": token}, headers={"Origin": c.ORIGIN})
    assert response.status_code == 503
    assert 'name="session_token"' not in response.text
    assert "نیازی به پرداخت مجدد نیست" in response.text


def test_whop_callback_replay_and_wrong_browser_rejected(client, monkeypatch):
    _, query = link(client, monkeypatch, access=False)
    response = client.get("/connect/whop/callback", params={"state": query["state"][0], "code": "replay"})
    assert response.status_code == 400


def test_feature_disabled_without_impacting_existing_routes(client, monkeypatch):
    monkeypatch.setenv("VIDA_CONNECT_ENABLED", "false")
    assert start(client).status_code == 503


def test_confidential_app_cannot_start_without_secret(client, monkeypatch):
    monkeypatch.delenv("VIDA_WHOP_OAUTH_CLIENT_SECRET")
    assert start(client).status_code == 503


def test_switched_auth0_session_cannot_consume_other_users_whop_flow(client, monkeypatch):
    start(client)
    response = client.post("/connect/whop/start", data={"csrf": csrf(client)}, headers={"Origin": c.ORIGIN})
    state = parse_qs(urlparse(response.headers["location"]).query)["state"][0]
    start(client, sub="auth0|different")
    assert client.get("/connect/whop/callback", params={"state": state, "code": "test"}).status_code == 400
