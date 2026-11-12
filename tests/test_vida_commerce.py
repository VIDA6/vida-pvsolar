"""Commerce policy and HTTP boundary tests; never charge real payment methods."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.services import vida_commerce as c
from app.services.whop_access_policy import enforce_premium_for_principal
from app.services.whop_premium_gate import PremiumRequired
from app.commerce_api import router


def variant(key):
    p = c.plans()[key]
    return dict(id=p.id, account={"id": "biz_test"}, product={"id": "prod_test"}, currency="usd",
        plan_type="one_time" if key == "one_time" else "renewal", billing_period=p.period,
        initial_price=str(p.price) if key == "one_time" else 0,
        renewal_price=0 if key == "one_time" else str(p.price), trial_period_days=p.trial,
        adaptive_pricing_enabled=False, release_method="buy_now", split_pay_required_payments=None)


def membership(key="monthly", **overrides):
    now = datetime.now(timezone.utc)
    return dict(id="mem_test", company={"id": "biz_test"}, product={"id": "prod_test"},
        plan={"id": c.plans()[key].id}, user={"id": "user_test"}, metadata={"vida_order": "order_test"},
        checkout_configuration_id="ch_test", renewal_period_start=(now-timedelta(days=1)).isoformat(),
        renewal_period_end=(now+timedelta(days=6)).isoformat(), status="active", cancel_at_period_end=False, **overrides)


def access(data, key="monthly"):
    return c.membership_access(data, c.plans()[key], company="biz_test", user="user_test", checkout="ch_test", product="prod_test")


@pytest.mark.parametrize("key", ["one_time", "monthly", "annual"])
def test_exact_three_live_plan_contracts(key):
    assert c.verify_plan(c.plans()[key], variant(key), "biz_test") == "prod_test"


@pytest.mark.parametrize("field,value", [("initial_price", 1),("renewal_price", 10),("currency", "eur"),
    ("trial_period_days", 0),("billing_period", 365),("adaptive_pricing_enabled", True),
    ("account", {"id":"biz_impostor"}),("plan_type", "one_time"),("split_pay_required_payments", 3)])
def test_any_monthly_plan_drift_blocks_checkout(field, value):
    data = variant("monthly"); data[field] = value
    with pytest.raises(c.CommerceError): c.verify_plan(c.plans()["monthly"], data, "biz_test")


@pytest.mark.parametrize("key", ["monthly", "annual"])
@pytest.mark.parametrize("state", ["active", "trialing"])
def test_active_monthly_annual_and_trial(key,state):
    data = membership(key); data["status"] = state
    assert access(data, key)


@pytest.mark.parametrize("state", ["canceled", "expired", "past_due", "unpaid", "paused", "drafted"])
def test_inactive_memberships_never_grant(state):
    data = membership(); data["status"] = state
    assert not access(data)


def test_cancellation_preserves_only_current_paid_period():
    data = membership(); data["cancel_at_period_end"] = True
    assert access(data)
    data["renewal_period_end"] = (datetime.now(timezone.utc)-timedelta(seconds=1)).isoformat()
    assert not access(data)


@pytest.mark.parametrize("field,value", [("user", {"id":"user_other"}), ("company", {"id":"biz_other"}),
    ("checkout_configuration_id", "ch_other"), ("product", {"id":"prod_other"}), ("plan", {"id":"plan_other"})])
def test_membership_must_match_server_owned_order(field,value):
    data = membership(); data[field] = value
    with pytest.raises(c.CommerceError): access(data)


def test_single_never_grants_subscription():
    with pytest.raises(c.CommerceError): access(membership("one_time"), "one_time")


def test_owner_bypass_does_not_call_whop_or_database(monkeypatch):
    monkeypatch.setenv("VIDA_COMMERCE_ENABLED", "true")
    monkeypatch.setenv("VIDA_OWNER_OIDC_ISSUER", "https://issuer/")
    monkeypatch.setenv("VIDA_OWNER_OIDC_SUBJECT", "auth0|owner")
    monkeypatch.setattr("app.services.vida_commerce_store.has_subscription", lambda *a: pytest.fail("owner must bypass payment"))
    enforce_premium_for_principal(SimpleNamespace(issuer="https://issuer/",subject="auth0|owner",auth_type="oidc"))
    with pytest.raises(PremiumRequired):
        enforce_premium_for_principal(SimpleNamespace(issuer="https://issuer/",subject="auth0|owner",auth_type="api_token"))


def test_non_owner_requires_authoritative_server_check(monkeypatch):
    monkeypatch.setenv("VIDA_COMMERCE_ENABLED", "true")
    monkeypatch.delenv("VIDA_PREMIUM_ALLOWLIST_SUBJECTS",raising=False)
    principal=SimpleNamespace(issuer="https://issuer/",subject="auth0|buyer",auth_type="oidc")
    monkeypatch.setattr("app.services.vida_commerce_store.has_subscription",lambda *a: False)
    enforce_premium_for_principal(principal)
    monkeypatch.setattr("app.services.vida_commerce_store.has_subscription",lambda *a: True)
    enforce_premium_for_principal(principal)


def test_public_pricing_never_trusts_return_url_or_plan_parameters(monkeypatch):
    monkeypatch.delenv("VIDA_COMMERCE_ENABLED",raising=False)
    app=FastAPI();app.include_router(router); client=TestClient(app)
    response=client.get('/pricing?paid=true&plan=annual&owner=true')
    assert response.status_code==200
    assert 'frame-ancestors' in response.headers['content-security-policy']
    assert client.get('/billing/catalog').json()['enabled'] is False
    assert client.post('/v1/commerce/checkout',json={'plan':'annual'}).status_code==410


def test_forged_identity_and_cross_origin_cookie_cannot_checkout(monkeypatch):
    monkeypatch.setenv("VIDA_COMMERCE_ENABLED", "true")
    app=FastAPI();app.include_router(router);client=TestClient(app)
    assert client.post('/v1/commerce/checkout',json={'plan':'annual'},headers={'Origin':'https://evil.example'}).status_code==410
    assert client.post('/v1/commerce/checkout',json={'plan':'annual','subject':'auth0|owner'}).status_code==422
    assert client.post('/v1/commerce/checkout',json={'plan':'annual'},headers={'Origin':'https://vida-pvsolar.onrender.com'}).status_code==410


def test_purchase_guidance_never_resurrects_whop_connect(monkeypatch):
    monkeypatch.delenv("VIDA_COMMERCE_ENABLED",raising=False)
    monkeypatch.setenv("VIDA_WHOP_OAUTH_CLIENT_ID","app_old")
    from app.services.subscription_response import subscription_tool_result
    result=subscription_tool_result(SimpleNamespace(issuer='iss',subject='sub',auth_type='oidc'))
    assert 'purchase_url' not in result['structuredContent']
    assert result['structuredContent']['code'] == 'FREE_ACCESS'
    assert 'account_link_url' not in result['structuredContent']
    assert '/v1/auth/whop/' not in str(result)


@pytest.mark.parametrize('value',['NaN','Infinity','-1',None,True])
def test_invalid_provider_money_fails_closed(value):
    with pytest.raises(c.CommerceError): c.money(value)


@pytest.mark.parametrize('url',['https://evil.example/checkout/123','http://whop.com/checkout/123','https://whop.com.evil/checkout/123','https://user@whop.com/checkout/123'])
def test_external_checkout_redirects_rejected(url):
    with pytest.raises(c.CommerceError): c.whop_url(url,'/checkout/')
