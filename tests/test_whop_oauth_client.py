import asyncio
from urllib.parse import parse_qs, urlparse
import httpx
import pytest
from app.services.whop_oauth_client import (
    WhopOAuthError, authorization_url, exchange_code_and_get_identity,
    generate_pkce_verifier, pkce_challenge,
)

def test_authorization_url_pkce():
    verifier = generate_pkce_verifier()
    url = authorization_url(client_id="app_test",redirect_uri="https://vida.example/callback",state="random",nonce="nonce",code_verifier=verifier)
    query = parse_qs(urlparse(url).query)
    assert query["code_challenge"] == [pkce_challenge(verifier)]
    assert query["code_challenge_method"] == ["S256"]
    assert query["scope"] == ["openid profile"]
    assert query["state"] == ["random"]

def make_transport(*, token_status=200, user_status=200, user_id="user_123", token_type="Bearer"):
    def handler(request):
        if request.url.path == "/oauth/token":
            assert request.method == "POST"
            payload = __import__("json").loads(request.content)
            assert payload["code_verifier"] == "v"*64
            assert "client_secret" not in payload
            return httpx.Response(token_status,json={"access_token":"secret-access-token","token_type":token_type})
        if request.url.path == "/oauth/userinfo":
            assert request.headers["authorization"] == "Bearer secret-access-token"
            return httpx.Response(user_status,json={"sub":user_id})
        return httpx.Response(404)
    return httpx.MockTransport(handler)

def run(transport):
    return asyncio.run(exchange_code_and_get_identity(
        client_id="app_test",redirect_uri="https://vida.example/callback",
        code="code123",code_verifier="v"*64,transport=transport))

def test_valid_whop_userinfo_identity():
    assert run(make_transport()).user_id == "user_123"

@pytest.mark.parametrize("kwargs",[
    {"token_status":401}, {"user_status":403}, {"user_id":"attacker"},
    {"user_id":""}, {"token_type":"Basic"},
])
def test_fail_closed(kwargs):
    with pytest.raises(WhopOAuthError):
        run(make_transport(**kwargs))

def test_invalid_verifier_rejected():
    with pytest.raises(WhopOAuthError):
        pkce_challenge("short")
