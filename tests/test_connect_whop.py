"""Retired Whop browser flow cannot redirect to payment."""
from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.connect_whop import router

def test_retired_connect_returns_gone_without_checkout_links():
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as client:
        for path in ("/connect/continue", "/connect/whop/callback"):
            response = client.get(path)
            assert response.status_code == 410
            assert "whop.com" not in response.text.lower()
            assert "checkout" not in response.text.lower()
