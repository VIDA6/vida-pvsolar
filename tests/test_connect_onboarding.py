"""Whop onboarding must not be registered in the live VIDA API."""
from app.main import app

def test_whop_onboarding_routes_not_registered():
    paths = {route.path for route in app.routes}
    assert "/connect/start" not in paths
    assert "/connect/whop/start" not in paths
    assert "/v1/auth/whop/start" not in paths
    assert "/v1/auth/whop/callback" not in paths
