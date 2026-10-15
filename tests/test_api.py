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
    assert release_version == __version__ == '1.1.0-rc2'
    assert client.get('/health').json()['version'] == release_version
    assert client.get('/openapi.json').json()['info']['version'] == release_version


def test_plugin_context_version(monkeypatch):
    from dataclasses import replace
    from app import security

    monkeypatch.setattr(security, 'settings', replace(security.settings, api_token='release-test'))
    response = client.get('/v1/plugin/context', headers={'Authorization': 'Bearer release-test'})
    assert response.status_code == 200
    assert response.json()['backend_version'] == __version__


def test_unexpected_rest_error_is_sanitized(monkeypatch):
    from app.services import roof

    def explode(_points):
        raise RuntimeError('/srv/private/path credential=do-not-leak')

    monkeypatch.setattr(roof, 'fit_plane', explode)
    payload = {'points': [{'x': 0, 'y': 0, 'z': 0}, {'x': 1, 'y': 0, 'z': 0}, {'x': 0, 'y': 1, 'z': 0}]}
    response = client.post('/v1/roof/fit-plane', json=payload)
    assert response.status_code == 400
    assert response.json()['detail'] == 'Request could not be processed'
    assert 'private' not in response.text
    assert 'credential' not in response.text


def test_equipment_read_only_routes(monkeypatch, tmp_path):
    from dataclasses import replace
    from app import main
    from app.platform.equipment import PVModuleCatalogRecord, EquipmentProvenance
    from app.services.equipment_catalog import insert_revision

    db = tmp_path / 'api-equipment.sqlite3'
    monkeypatch.setattr(
        main, 'settings', replace(main.settings, equipment_db_path=str(db))
    )
    insert_revision(db, PVModuleCatalogRecord(
        catalog_id='module.api.demo', revision=1,
        manufacturer='Demo Solar', model='D-500',
        pmax_w=500,
        sources=[EquipmentProvenance(
            source_id='user-fixture', source_type='USER_SUPPLIED',
            source_reference='test fixture',
        )],
    ))

    status = client.get('/v1/equipment/status')
    assert status.status_code == 200
    assert status.json()['record_count'] == 1
    assert 'path' not in status.json()

    search = client.get('/v1/equipment/search', params={'q': 'D-500'})
    assert search.status_code == 200
    assert search.json()['count'] == 1

    resolved = client.get('/v1/equipment/resolve', params={
        'equipment_type': 'PV_MODULE',
        'manufacturer': 'demo solar',
        'model': 'D-500',
    })
    assert resolved.status_code == 200
    assert resolved.json()['pmax_w'] == 500

    missing = client.get('/v1/equipment/resolve', params={
        'equipment_type': 'PV_MODULE',
        'manufacturer': 'Demo Solar',
        'model': 'missing',
    })
    assert missing.status_code == 404
