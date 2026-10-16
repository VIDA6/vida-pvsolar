import asyncio
import json

import httpx
import pytest

from app.services.whop_oauth_client import exchange_code_and_get_identity, WhopOAuthError


@pytest.mark.parametrize('method', ['none', 'client_secret_basic', 'client_secret_post'])
def test_token_client_auth_methods(monkeypatch, method):
    monkeypatch.setenv('VIDA_WHOP_OAUTH_TOKEN_AUTH_METHOD', method)
    monkeypatch.setenv('VIDA_WHOP_OAUTH_CLIENT_SECRET', 'test-secret')
    def handle(request):
        if request.url.path.endswith('/token'):
            body = json.loads(request.content)
            assert body['code_verifier'] == 'x' * 64
            assert ('authorization' in request.headers) is (method == 'client_secret_basic')
            assert ('client_secret' in body) is (method == 'client_secret_post')
            return httpx.Response(200, json={'token_type': 'Bearer', 'access_token': 'test-token'})
        assert request.headers['authorization'] == 'Bearer test-token'
        return httpx.Response(200, json={'sub': 'user_buyer'})
    identity = asyncio.run(exchange_code_and_get_identity(client_id='app_test',
        redirect_uri='https://vida-pvsolar.onrender.com/connect/whop/callback',
        code='test-code', code_verifier='x' * 64, transport=httpx.MockTransport(handle)))
    assert identity.user_id == 'user_buyer'


def test_confidential_client_missing_secret_is_denied(monkeypatch):
    monkeypatch.setenv('VIDA_WHOP_OAUTH_TOKEN_AUTH_METHOD', 'client_secret_basic')
    monkeypatch.delenv('VIDA_WHOP_OAUTH_CLIENT_SECRET', raising=False)
    with pytest.raises(WhopOAuthError):
        asyncio.run(exchange_code_and_get_identity(client_id='app_test',
            redirect_uri='https://vida-pvsolar.onrender.com/connect/whop/callback',
            code='test-code', code_verifier='x' * 64,
            transport=httpx.MockTransport(lambda _: pytest.fail('must not call provider without secret'))))
