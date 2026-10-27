from types import SimpleNamespace
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.services.whop_access_policy import enforce_premium_for_principal
from app.services.whop_premium_gate import PremiumRequired
from app.connect_whop import router


def test_allowlisted_owner_can_use_premium(monkeypatch):
    monkeypatch.setenv("VIDA_PREMIUM_ALLOWLIST_SUBJECTS", "https://issuer/|auth0|owner")
    enforce_premium_for_principal(SimpleNamespace(issuer="https://issuer/", subject="auth0|owner", auth_type="oidc"))


def test_other_users_denied_even_with_whop_credentials(monkeypatch):
    monkeypatch.setenv("VIDA_PREMIUM_ALLOWLIST_SUBJECTS", "https://issuer/|auth0|owner")
    monkeypatch.setenv("VIDA_WHOP_API_KEY", "unused")
    monkeypatch.setenv("VIDA_WHOP_PRODUCT_ID", "unused")
    with pytest.raises(PremiumRequired):
        enforce_premium_for_principal(SimpleNamespace(issuer="https://issuer/", subject="auth0|other", auth_type="oidc"))


def test_whop_connect_retired():
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as client:
        for path in ("/connect/continue", "/connect/whop/callback"):
            response = client.get(path)
            assert response.status_code == 410
            assert "whop.com" not in response.text.lower()
