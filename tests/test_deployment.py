import pytest

from app.config import Settings
from app import run


def test_environment_settings(monkeypatch):
    monkeypatch.setenv('MCP_ALLOWED_HOSTS', ' solar.example.com, solar.example.com:*, ')
    monkeypatch.setenv('CORS_ORIGINS', ' https://client.example.com, ')
    monkeypatch.delenv('MCP_ALLOWED_ORIGINS', raising=False)
    settings = Settings()
    assert settings.mcp_allowed_hosts == ('solar.example.com', 'solar.example.com:*')
    assert settings.cors_origins == settings.mcp_allowed_origins == ('https://client.example.com',)
    monkeypatch.setenv('MCP_ALLOWED_ORIGINS', 'https://separate.example.com')
    assert Settings().mcp_allowed_origins == ('https://separate.example.com',)
    monkeypatch.setenv('CORS_ORIGINS', '')
    monkeypatch.setenv('MCP_ALLOWED_ORIGINS', '')
    assert Settings().cors_origins == Settings().mcp_allowed_origins == ()
    monkeypatch.setenv('MCP_STATELESS_HTTP', 'false')
    assert Settings().mcp_stateless_http is False
    monkeypatch.setenv('MCP_STATELESS_HTTP', 'typo')
    with pytest.raises(ValueError, match='MCP_STATELESS_HTTP'):
        Settings()


@pytest.mark.parametrize('port,expected', [(None, 8080), ('', 8080), ('9123', 9123)])
def test_startup_port_and_proxy_configuration(monkeypatch, port, expected):
    if port is None:
        monkeypatch.delenv('PORT', raising=False)
    else:
        monkeypatch.setenv('PORT', port)
    monkeypatch.setenv('FORWARDED_ALLOW_IPS', '10.0.0.0/8')
    calls = []
    monkeypatch.setattr(run.uvicorn, 'run', lambda *args, **kwargs: calls.append((args, kwargs)))
    run.main()
    assert calls == [(('app.main:app',), dict(host='0.0.0.0', port=expected,
                                           proxy_headers=True, forwarded_allow_ips='10.0.0.0/8'))]


@pytest.mark.parametrize('port', ['0', '65536', 'invalid'])
def test_invalid_port(monkeypatch, port):
    monkeypatch.setenv('PORT', port)
    with pytest.raises(ValueError):
        run.main()


def test_proxy_headers_only_from_trusted_ingress():
    from starlette.responses import JSONResponse
    from starlette.applications import Starlette
    from starlette.routing import Route
    from starlette.testclient import TestClient
    from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

    async def endpoint(request):
        return JSONResponse({'scheme': request.url.scheme, 'client': request.client.host})

    echo = Starlette(routes=[Route('/', endpoint)])

    headers = {'X-Forwarded-Proto': 'https', 'X-Forwarded-For': '198.51.100.10'}
    with TestClient(ProxyHeadersMiddleware(echo, trusted_hosts='10.0.0.0/8'),
                    client=('10.1.2.3', 123), backend='asyncio') as client:
        response = client.get('/', headers=headers)
        assert response.json() == {'scheme': 'https', 'client': '198.51.100.10'}
    with TestClient(ProxyHeadersMiddleware(echo, trusted_hosts='10.0.0.0/8'),
                    client=('192.0.2.1', 123), backend='asyncio') as client:
        response = client.get('/', headers=headers)
        assert response.json() == {'scheme': 'http', 'client': '192.0.2.1'}
