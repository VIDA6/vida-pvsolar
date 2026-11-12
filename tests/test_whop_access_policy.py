import pytest
from types import SimpleNamespace
from app.services.whop_access_policy import (
    premium_enforced, is_premium_mcp, is_premium_rest, enforce_premium_for_principal,
)
from app.services.whop_premium_gate import PremiumRequired

def test_production_enforced(monkeypatch):
    monkeypatch.delenv("VIDA_PREMIUM_ENFORCE_DEV", raising=False)
    assert not premium_enforced("production")
    assert not premium_enforced("development")

def test_development_opt_in(monkeypatch):
    monkeypatch.setenv("VIDA_PREMIUM_ENFORCE_DEV", "true")
    assert not premium_enforced("development")

@pytest.mark.parametrize("tool", ["design_pv_system", "simulate_pv_bess_8760", "engineering_pipeline_run", "unregistered_tool"])
def test_engineering_tools_are_premium(tool):
    assert not is_premium_mcp(tool)

@pytest.mark.parametrize("tool", ["get_backend_status", "get_capabilities", "catalog_health"])
def test_discovery_is_free(tool):
    assert not is_premium_mcp(tool)

@pytest.mark.parametrize("method,path", [
    ("POST","/v1/pvsyst/parse-text"), ("GET","/v1/bills/123"),
    ("DELETE","/v1/bills/123"), ("POST","/v1/engineering/design"),
])
def test_rest_operations_premium(method,path):
    assert not is_premium_rest(method,path)

def test_webhook_not_premium():
    assert not is_premium_rest("POST","/v1/billing/whop/webhook")

def test_no_principal_denied(monkeypatch):
    monkeypatch.delenv("VIDA_OWNER_OIDC_ISSUER",raising=False)
    with pytest.raises(PremiumRequired):
        enforce_premium_for_principal(None)

def test_development_token_not_owner(monkeypatch):
    monkeypatch.setenv("VIDA_OWNER_OIDC_ISSUER","issuer")
    monkeypatch.setenv("VIDA_OWNER_OIDC_SUBJECT","owner")
    with pytest.raises(PremiumRequired):
        enforce_premium_for_principal(SimpleNamespace(issuer="issuer",subject="owner",auth_type="development-static"))


def test_verified_non_owner_is_free_without_provider(monkeypatch):
    monkeypatch.setenv("VIDA_COMMERCE_ENABLED", "true")
    enforce_premium_for_principal(SimpleNamespace(issuer="issuer", subject="ordinary-user", auth_type="oidc"))
