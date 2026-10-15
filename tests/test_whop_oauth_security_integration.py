"""Integration regression: Whop callback bypasses bearer auth, never premium auth."""
from types import SimpleNamespace
from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from app.security import bearer_guard
from app.whop_oauth_api import router


def make_app():
    app = FastAPI()
    app.middleware("http")(bearer_guard)
    app.include_router(router)
    return app


def test_anonymous_callback_reaches_route_without_bearer():
    # Callback rejects invalid browser state, rather than being blocked by bearer guard.
    response = TestClient(make_app()).get("/v1/auth/whop/callback?code=fake&state=fake")
    assert response.status_code in (400, 503)
    assert response.status_code != 200
    assert "WWW-Authenticate" not in response.headers


def test_anonymous_start_never_issues_authorization_url():
    response = TestClient(make_app()).post("/v1/auth/whop/start")
    assert response.status_code in (401, 403)
    assert "authorization_url" not in response.text


def test_callback_does_not_create_premium_entitlement():
    response = TestClient(make_app()).get("/v1/auth/whop/callback")
    assert response.status_code == 400
    assert "premium_granted" not in response.text
