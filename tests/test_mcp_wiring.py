import importlib
import json
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app import config

TOOLS = {
    'get_backend_status', 'get_capabilities', 'parse_pvsyst', 'fit_roof_plane',
    'pack_pv_modules', 'export_kml', 'forecast_pv_ridge', 'normalize_telemetry',
    'earth_engine_status', 'earth_engine_initialize', 'google_solar_status',
    'google_solar_building_insights', 'google_solar_data_layers',
}


@pytest.fixture(params=[True, False], ids=['stateless', 'stateful'])
def client(request, monkeypatch):
    settings = replace(config.Settings(), mcp_stateless_http=request.param,
                       mcp_allowed_hosts=('solar.example.com', 'solar.example.com:*'),
                       cors_origins=('https://client.example.com',),
                       mcp_allowed_origins=('https://client.example.com',), api_token='test-secret')
    monkeypatch.setattr(config, 'settings', settings)
    import app.security
    monkeypatch.setattr(app.security, 'settings', settings)
    import app.mcp_server
    import app.main
    importlib.reload(app.mcp_server)
    importlib.reload(app.main)
    with TestClient(app.main.app, base_url='https://solar.example.com') as session:
        yield session, request.param


def rpc(client, method, params=None, request_id=1, headers=None):
    return client.post('/mcp', json={'jsonrpc': '2.0', 'id': request_id,
                                   'method': method, 'params': params or {}},
                       headers={'Accept': 'application/json, text/event-stream', **(headers or {})})


def result(response):
    assert response.status_code == 200, response.text
    if response.headers['content-type'].startswith('text/event-stream'):
        return json.loads(next(line[6:] for line in response.text.splitlines() if line.startswith('data: ')))
    return response.json()


def test_handshake_discovery_and_tool_call(client):
    session, stateless = client
    init = rpc(session, 'initialize', {'protocolVersion': '2025-06-18', 'capabilities': {},
                                     'clientInfo': {'name': 'deployment-test', 'version': '1'}})
    assert result(init)['result']['protocolVersion'] == '2025-06-18'
    session_id = init.headers.get('mcp-session-id')
    assert bool(session_id) is not stateless
    headers = {'MCP-Protocol-Version': '2025-06-18', 'Origin': 'https://client.example.com'}
    if session_id:
        headers['Mcp-Session-Id'] = session_id
    notification = session.post('/mcp', json={'jsonrpc': '2.0', 'method': 'notifications/initialized'},
                                headers={'Accept': 'application/json, text/event-stream', **headers})
    assert notification.status_code == 202
    discovery = rpc(session, 'tools/list', headers=headers)
    assert discovery.headers['access-control-allow-origin'] == 'https://client.example.com'
    assert 'Mcp-Session-Id' in discovery.headers['access-control-expose-headers']
    assert {tool['name'] for tool in result(discovery)['result']['tools']} == TOOLS
    output = result(rpc(session, 'tools/call', {'name': 'get_backend_status', 'arguments': {}}, headers=headers))
    assert not output['result'].get('isError')
    assert json.loads(output['result']['content'][0]['text'])['version'] == '0.2.0'
    if session_id:
        assert session.delete('/mcp', headers=headers).status_code == 200
        assert rpc(session, 'tools/list', headers=headers).status_code == 404


def test_host_origin_and_cors(client):
    session, _ = client
    assert rpc(session, 'initialize', headers={'Host': 'untrusted.example.com'}).status_code == 421
    assert rpc(session, 'initialize', headers={'Origin': 'https://untrusted.example.com'}).status_code == 403
    # Forwarded host must not bypass the SDK's actual Host validation.
    assert rpc(session, 'initialize', headers={'Host': 'untrusted.example.com',
               'X-Forwarded-Host': 'solar.example.com'}).status_code == 421
    for path in ['/mcp', '/v1/roof/fit-plane']:
        response = session.options(path, headers={'Origin': 'https://client.example.com',
            'Access-Control-Request-Method': 'POST',
            'Access-Control-Request-Headers': 'Authorization,Content-Type,Mcp-Session-Id,MCP-Protocol-Version'})
        assert response.status_code == 200
        assert response.headers['access-control-allow-origin'] == 'https://client.example.com'
        assert session.options(path, headers={'Origin': 'https://untrusted.example.com',
            'Access-Control-Request-Method': 'POST'}).status_code == 400
    assert session.post('/v1/roof/fit-plane', json={}).status_code == 401
    assert session.get('/health').json()['version'] == '0.2.0'
    assert session.get('/openapi.json').status_code == 200
    assert session.get('/capabilities').status_code == 200
