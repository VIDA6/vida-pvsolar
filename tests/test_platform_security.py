import asyncio
from dataclasses import replace

import httpx
import pytest

from app.services import pvsyst, google_solar, earth_engine, roof, forecast
from app.platform.evidence import canonical_json


@pytest.mark.parametrize('filename', ['../bad.PAN', 'C:\\bad.PAN', '/bad.PAN', '..', 'a\x00.PAN'])
def test_parser_safe_basename(filename):
    with pytest.raises(ValueError): pvsyst.parse(filename, 'PNom=500')


def test_parser_size_encoding_nonfinite_and_conflict_safety():
    with pytest.raises(ValueError): pvsyst.decode_request('x' * (2 * 1024 * 1024 + 1), None)
    with pytest.raises(ValueError): pvsyst.decode_request(None, '!!!badbase64')
    out = pvsyst.parse('a.PAN', 'PNom=nan\nVoc=50\nVoc=60\nNCelS=2.5')
    assert out['normalized']['module']['p_nom_w'] is None
    assert out['normalized']['module']['cells_series'] is None
    assert any('Conflicting' in w for w in out['warnings'])


def test_google_provider_errors_cannot_echo_api_key(monkeypatch):
    monkeypatch.setattr(google_solar, 'settings', replace(google_solar.settings, google_solar_api_key='SENSITIVE'))
    class Response:
        status_code = 403
        def json(self): return {'message': 'SENSITIVE'}
    class Client:
        def __init__(self, **kwargs): assert kwargs['follow_redirects'] is False
        async def __aenter__(self): return self
        async def __aexit__(self, *args): pass
        async def get(self, *args, **kwargs): return Response()
    monkeypatch.setattr(google_solar.httpx, 'AsyncClient', Client)
    with pytest.raises(RuntimeError) as error: asyncio.run(google_solar.building_insights(35, 51, 'BASE'))
    assert 'SENSITIVE' not in str(error.value)
    assert google_solar.status()['state'] == 'GOOGLE_SOLAR_READY_NOT_LIVE'


def test_provider_configuration_is_not_live(monkeypatch):
    monkeypatch.setattr(google_solar, 'settings', replace(google_solar.settings, google_solar_api_key=''))
    assert google_solar.status()['configured'] is False
    with pytest.raises(RuntimeError): asyncio.run(google_solar.building_insights(35, 51, 'BASE'))
    assert earth_engine.status()['state'] != 'EARTH_ENGINE_LIVE'


def test_geometry_invalid_crs_degenerate_plane_and_search_bound():
    with pytest.raises(ValueError): roof.fit_plane([dict(x=0, y=0, z=0)] * 3)
    with pytest.raises(ValueError): roof.fit_plane([dict(x=float('nan'), y=0, z=0)] * 3)
    boundary = {'type': 'Polygon', 'coordinates': [[[0, 0], [10000, 0], [10000, 10000], [0, 10000], [0, 0]]]}
    with pytest.raises(ValueError): roof.pack_modules(boundary, [], 'EPSG:3857', 1, 1, 0, 0, 0, 0, 10)
    with pytest.raises(ValueError): roof.pack_modules(boundary, [], 'metric', 1, 1, 0, 0, 0, 0, 10)


def test_secret_and_deep_package_fields_are_rejected():
    with pytest.raises(ValueError): canonical_json({'inputs': {'api_key': 'never-export'}})
    value = None
    for _ in range(50): value = {'nested': value}
    with pytest.raises(ValueError, match='depth'): canonical_json(value)


def test_forecast_singular_zero_regularization_and_nonfinite():
    train = [dict(features=[1], target=i) for i in (1, 2, 3)]
    assert forecast.ridge_forecast(train, [dict(features=[1])], 0)['predictions'] == pytest.approx([2])
    with pytest.raises(ValueError): forecast.ridge_forecast(train, [dict(features=[float('inf')])], 1)
