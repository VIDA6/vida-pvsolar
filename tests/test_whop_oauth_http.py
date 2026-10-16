"""Whop OAuth HTTP boundary tests with mocked provider exchange."""
from types import SimpleNamespace
from urllib.parse import urlparse, parse_qs
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.whop_oauth_api import router
from app.services.whop_oauth_client import WhopOAuthIdentity

def make_client(principal=None):
    app = FastAPI()
    if principal is not None:
        @app.middleware("http")
        async def inject_principal(request, call_next):
            request.state.principal = principal
            return await call_next(request)
    app.include_router(router)
    return TestClient(app, base_url="https://vida.example")

@pytest.fixture
def configured(tmp_path, monkeypatch):
    monkeypatch.setenv("VIDA_WHOP_OAUTH_STATE_DB_PATH", str(tmp_path / "oauth.db"))
    monkeypatch.setenv("VIDA_WHOP_DB_PATH", str(tmp_path / "links.db"))
    monkeypatch.setenv("VIDA_WHOP_OAUTH_CLIENT_ID", "app_test")
    monkeypatch.setenv("VIDA_WHOP_OAUTH_REDIRECT_URI", "https://vida.example/v1/auth/whop/callback")
    return make_client(SimpleNamespace(auth_type="oidc",issuer="https://issuer",subject="vida-user"))

def test_start_rejects_missing_principal():
    assert make_client().post("/v1/auth/whop/start").status_code == 403

def test_start_rejects_development_identity():
    principal=SimpleNamespace(auth_type="development-static",issuer="dev",subject="u")
    assert make_client(principal).post("/v1/auth/whop/start").status_code == 403

def test_start_requires_configuration():
    principal=SimpleNamespace(auth_type="oidc",issuer="https://issuer",subject="u")
    assert make_client(principal).post("/v1/auth/whop/start").status_code == 503

def test_start_generates_secure_cookie_and_pkce(configured):
    r=configured.post("/v1/auth/whop/start")
    assert r.status_code == 200
    assert "Secure" in r.headers["set-cookie"]
    assert "HttpOnly" in r.headers["set-cookie"]
    assert "SameSite=lax" in r.headers["set-cookie"]
    params=parse_qs(urlparse(r.json()["authorization_url"]).query)
    assert params["code_challenge_method"] == ["S256"]
    assert "state" in params and "nonce" in params
    assert r.json()["premium_granted"] is False

def test_callback_requires_matching_browser_cookie(configured):
    r=configured.post("/v1/auth/whop/start")
    state=parse_qs(urlparse(r.json()["authorization_url"]).query)["state"][0]
    other=make_client()
    assert other.get(f"/v1/auth/whop/callback?state={state}&code=fake").status_code == 400

def test_callback_links_only_verified_provider_identity(configured, monkeypatch):
    async def fake_exchange(**kwargs):
        assert kwargs["code"] == "valid"
        return WhopOAuthIdentity(user_id="user_verified")
    monkeypatch.setattr("app.whop_oauth_api.exchange_code_and_get_identity",fake_exchange)
    r=configured.post("/v1/auth/whop/start")
    state=parse_qs(urlparse(r.json()["authorization_url"]).query)["state"][0]
    callback=f"/v1/auth/whop/callback?state={state}&code=valid"
    done=configured.get(callback)
    assert done.status_code == 200
    assert done.json() == {"linked": True, "premium_granted": False}
    assert configured.get(callback).status_code == 400
