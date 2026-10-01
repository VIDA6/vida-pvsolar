from pathlib import Path

from fastapi.testclient import TestClient
from app import __version__
from app.main import app

client = TestClient(app)

def test_health():
    r = client.get('/health')
    assert r.status_code == 200
    assert r.json()['ok'] is True


def test_release_version_consistency():
    release_version = (Path(__file__).resolve().parents[1] / 'VERSION').read_text().strip()
    assert release_version == __version__ == '0.3.0'
    assert client.get('/health').json()['version'] == release_version
    assert client.get('/openapi.json').json()['info']['version'] == release_version


def test_plugin_context_version(monkeypatch):
    from dataclasses import replace
    from app import security

    monkeypatch.setattr(security, 'settings', replace(security.settings, api_token='release-test'))
    response = client.get('/v1/plugin/context', headers={'Authorization': 'Bearer release-test'})
    assert response.status_code == 200
    assert response.json()['backend_version'] == '0.3.0'
