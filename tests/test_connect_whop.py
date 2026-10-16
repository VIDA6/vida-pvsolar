from urllib.parse import urlsplit, parse_qs
from types import SimpleNamespace
import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from app import connect_whop as connect
from app.services import whop_oauth_client as oauth
from app.services.whop_connect_events import expert_event_state

@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.delenv('DATABASE_URL', raising=False)
    monkeypatch.setenv('VIDA_WHOP_OAUTH_STATE_DB_PATH', str(tmp_path / 'flows.db'))
    monkeypatch.setenv('VIDA_WHOP_OAUTH_CLIENT_ID', 'app_YjVVYWVL4e8pW0')
    monkeypatch.setenv('VIDA_WHOP_OAUTH_TOKEN_AUTH_METHOD', 'client_secret_post')
    monkeypatch.setenv('VIDA_WHOP_OAUTH_CLIENT_SECRET', 'test-secret')
    app = FastAPI()
    app.include_router(connect.router)
    with TestClient(app, base_url='https://testserver', follow_redirects=False) as c:
        yield c


def begin(client):
    response = client.get('/connect/continue?payment=paid&status=success')
    assert response.status_code == 302
    url = urlsplit(response.headers['location'])
    assert url.netloc == 'api.whop.com'
    params = parse_qs(url.query)
    assert params['redirect_uri'] == [connect.CONNECT_REDIRECT_URI]
    assert params['scope'] == ['openid profile email']
    assert params['code_challenge_method'] == ['S256']
    assert 'company_id' not in params
    return params['state'][0]


def test_public_redirect_and_openapi(client):
    begin(client)
    assert {'/connect/continue', '/connect/whop/callback'} <= client.get('/openapi.json').json()['paths'].keys()
    assert client.get('/connect/whop/callback').status_code == 400


def test_error_escaped(client):
    result = client.get('/connect/whop/callback?error=%3Cscript%3E')
    assert result.status_code == 400
    assert '<script>' not in result.text


def test_denial_and_one_use(client, monkeypatch):
    state = begin(client)
    async def identity(**kwargs):
        assert kwargs['redirect_uri'] == connect.CONNECT_REDIRECT_URI
        return SimpleNamespace(user_id='user_test')
    monkeypatch.setattr(connect, 'exchange_code_and_get_identity', identity)
    monkeypatch.setattr(connect, 'check_product_access', lambda *args: False)
    response = client.get('/connect/whop/callback', params={'state': state, 'code': 'test'})
    assert response.status_code == 200
    assert 'location' not in response.headers
    for url in connect.CONNECT_CHECKOUTS.values():
        assert url in response.text
    assert client.get('/connect/whop/callback', params={'state': state, 'code': 'test'}).status_code == 400


def test_purchase_does_not_invent_chatgpt_identity(client, monkeypatch):
    state = begin(client)
    async def identity(**kwargs):
        return SimpleNamespace(user_id='user_test')
    monkeypatch.setattr(connect, 'exchange_code_and_get_identity', identity)
    monkeypatch.setattr(connect, 'check_product_access', lambda *args: True)
    response = client.get('/connect/whop/callback', params={'state': state, 'code': 'test'})
    assert response.status_code == 200
    assert 'location' not in response.headers
    assert 'همان گفت‌وگو' in response.text


def test_connect_token_json_secret_post(monkeypatch):
    import asyncio
    import json
    monkeypatch.setenv('VIDA_WHOP_OAUTH_CLIENT_SECRET', 'test-secret')
    monkeypatch.setenv('VIDA_WHOP_OAUTH_TOKEN_AUTH_METHOD', 'client_secret_post')
    def handler(request):
        if request.url.path == '/oauth/token':
            payload = json.loads(request.content)
            assert payload['client_secret'] == 'test-secret'
            assert payload['redirect_uri'] == connect.CONNECT_REDIRECT_URI
            assert request.headers['content-type'] == 'application/json'
            return httpx.Response(200, json={'token_type': 'Bearer', 'access_token': 'test-token'})
        assert request.headers['authorization'] == 'Bearer test-token'
        return httpx.Response(200, json={'sub': 'user_test'})
    identity = asyncio.run(oauth.exchange_code_and_get_identity(client_id='app_test',
        redirect_uri=connect.CONNECT_REDIRECT_URI, code='code', code_verifier='a'*64,
        transport=httpx.MockTransport(handler)))
    assert identity.user_id == 'user_test'


@pytest.mark.parametrize('kind,status,expected', [
    ('membership.activated','active','expert_active'),
    ('membership.updated','trialing','expert_active'),
    ('membership.updated','expired','expert_inactive'),
    ('membership.deactivated','active','expert_inactive'),
    ('payment.refunded','active','expert_inactive'),
])
def test_expert_events(kind,status,expected):
    event = {'type':kind, 'data': {'product':{'id':connect.EXPERT_PRODUCT_ID},
             'user':{'id':'user_test'}, 'status':status}}
    assert expert_event_state(event) == (expected,'user_test')
    event['data']['product']['id'] = 'prod_JamwU1ru9xz4i'
    assert expert_event_state(event) == ('ignored_other_product',None)


def test_cross_browser_state_denied(client, monkeypatch):
    state = begin(client)
    client.cookies.clear()
    assert client.get('/connect/whop/callback', params={'state':state,'code':'test'}).status_code == 400


def test_secret_required_before_network(monkeypatch):
    import asyncio
    monkeypatch.delenv('VIDA_WHOP_OAUTH_CLIENT_SECRET', raising=False)
    monkeypatch.setenv('VIDA_WHOP_OAUTH_TOKEN_AUTH_METHOD', 'client_secret_post')
    with pytest.raises(oauth.WhopOAuthError):
        asyncio.run(oauth.exchange_code_and_get_identity(client_id='app_test',
            redirect_uri=connect.CONNECT_REDIRECT_URI, code='code', code_verifier='a'*64,
            ))


def test_public_flow_through_deployed_router_without_auth0_action(client, monkeypatch):
    from app.connect_api import router
    monkeypatch.setenv('VIDA_CONNECT_ENABLED', 'false')
    app = FastAPI()
    app.include_router(router)
    with TestClient(app, base_url='https://testserver', follow_redirects=False) as actual:
        state = begin(actual)
        async def identity(**kwargs):
            return SimpleNamespace(user_id='user_test')
        monkeypatch.setattr(connect, 'exchange_code_and_get_identity', identity)
        monkeypatch.setattr(connect, 'check_product_access', lambda *args: True)
        response = actual.get('/connect/whop/callback', params={'state': state, 'code': 'test'})
        assert response.status_code == 200
        assert 'همان گفت‌وگو' in response.text
        assert actual.get('/connect/whop/callback', params={'state': state, 'code': 'test'}).status_code == 400


def test_signed_expert_revocation_blocks_even_if_access_api_lags(monkeypatch, tmp_path):
    from app.services import whop_premium_gate as gate, whop_live_access, whop_connect_events
    monkeypatch.setenv('DATABASE_URL', 'postgresql://test.invalid/example')
    monkeypatch.setattr(gate, 'get_linked_whop_user', lambda *args: 'user_test')
    monkeypatch.setattr(whop_live_access, 'check_product_access', lambda *args: True)
    config = gate.PremiumGateConfig(tmp_path / 'unused.db', '', '', '', enabled=True,
        product_id=connect.EXPERT_PRODUCT_ID, api_key='test-key')
    monkeypatch.setattr(whop_connect_events, 'expert_revoked', lambda user: True)
    with pytest.raises(gate.PremiumRequired, match='ACTIVE_WHOP_SUBSCRIPTION_REQUIRED'):
        gate.require_premium('https://issuer.test', 'buyer', True, config)
    monkeypatch.setattr(whop_connect_events, 'expert_revoked', lambda user: False)
    gate.require_premium('https://issuer.test', 'buyer', True, config)
    monkeypatch.setattr(whop_live_access, 'check_product_access', lambda *args: False)
    with pytest.raises(gate.PremiumRequired):
        gate.require_premium('https://issuer.test', 'buyer', True, config)


@pytest.mark.parametrize('recorded,updates', [('recorded', 1), ('duplicate', 0)])
def test_signed_event_state_persisted_once(monkeypatch, recorded, updates):
    from app.services import whop_connect_events as events
    from contextlib import contextmanager
    executed = []
    class Cursor:
        def execute(self, sql, values):
            executed.append((sql, values))
    @contextmanager
    def make_cursor():
        yield Cursor()
    class Connection:
        cursor = staticmethod(make_cursor)
    @contextmanager
    def connection():
        yield Connection()
    monkeypatch.setattr(events, '_connect', connection)
    monkeypatch.setattr(events, '_record', lambda *args, **kwargs: recorded)
    event = {'type': 'membership.activated', 'data': {
        'product': {'id': connect.EXPERT_PRODUCT_ID}, 'user': {'id': 'user_test'}, 'status': 'active'}}
    assert events.process_expert_delivery(event=event, event_id='evt_test', raw_body=b'{}') == 'expert_active'
    assert len(executed) == updates
    if executed:
        assert executed[0][1] == ('expert_active', 'evt_test')

