import ast
import concurrent.futures
import inspect
import json
from dataclasses import replace
from pathlib import Path

import pytest

from app import __version__, mcp_server
from app.platform.capabilities import ORIGINAL_TOOLS, ADDED_TOOLS
from app.platform.models import DesignRequirements
from app.platform.workflow import compile_design
from test_mcp_wiring import client, rpc, result, NEW_TOOL_ARGUMENTS
from test_platform_workflow import rooftop_requirements


def initialize(client):
    session, stateless = client
    response = rpc(session, 'initialize', {'protocolVersion': '2025-03-26', 'capabilities': {},
                   'clientInfo': {'name': 'platform-regression', 'version': '1'}})
    assert response.status_code == 200
    headers = {} if stateless else {'Mcp-Session-Id': response.headers['Mcp-Session-Id']}
    return session, headers


def test_exact_tool_contracts_against_baseline_snapshot():
    tree = ast.parse(Path('app/mcp_server.py').read_text(encoding='utf-8'))
    dump_options = {'include_attributes': False}
    if 'show_empty' in inspect.signature(ast.dump).parameters:
        dump_options['show_empty'] = True
    signatures = {n.name: ast.dump(n.args, **dump_options) for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    baseline = json.loads(Path('fixtures/mcp_original_contracts.json').read_text())
    assert len(baseline) == 21
    assert {name: signatures[name] for name in ORIGINAL_TOOLS} == baseline


def test_discovery_capability_consistency_and_new_design_call(client):
    session, headers = initialize(client)
    listed = result(rpc(session, 'tools/list', headers=headers))['result']['tools']
    assert {tool['name'] for tool in listed} == set(ORIGINAL_TOOLS) | set(ADDED_TOOLS)
    assert len(listed) == len(ORIGINAL_TOOLS) + len(ADDED_TOOLS)
    output = result(rpc(session, 'tools/call', {'name': 'design_pv_system', 'arguments': {'data': rooftop_requirements()}}, headers=headers))
    assert output['result'].get('isError') is not True
    body = json.loads(output['result']['content'][0]['text'])
    assert body['selected_candidate_id'] and body['valid_candidate_total'] == 1
    invalid = result(rpc(session, 'tools/call', {'name': 'design_pv_system', 'arguments': {'data': {}}}, headers=headers))
    assert invalid['result']['isError'] is True


@pytest.mark.parametrize('name', ORIGINAL_TOOLS)
def test_every_original_tool_through_mcp(client, monkeypatch, name):
    from app.services import earth_engine, google_solar, pvgis
    from test_engineering_services import _provider_payload
    monkeypatch.setattr(earth_engine, 'initialize', lambda project=None: {'state': 'MOCK_INITIALIZED', 'project': project})
    async def solar_mock(*args): return {'mock': True}
    monkeypatch.setattr(google_solar, 'building_insights', solar_mock)
    monkeypatch.setattr(google_solar, 'data_layers', solar_mock)
    class Response:
        status_code = 200
        def json(self): return _provider_payload()
    class Client:
        def __init__(self, **kwargs): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *args): pass
        async def get(self, *args, **kwargs): return Response()
    monkeypatch.setattr(pvgis.httpx, 'AsyncClient', Client)
    arguments = {
        'get_backend_status': {}, 'get_capabilities': {}, 'parse_pvsyst': {'filename': 'synthetic.PAN', 'content_text': 'PNom=500'},
        'fit_roof_plane': {'points': [{'x': 0, 'y': 0, 'z': 0}, {'x': 1, 'y': 0, 'z': 0}, {'x': 0, 'y': 1, 'z': 1}]},
        'pack_pv_modules': {'boundary': {'type': 'Polygon', 'coordinates': [[[0, 0], [4, 0], [4, 4], [0, 4], [0, 0]]]},
                           'crs': 'metric', 'module_width_m': 1, 'module_height_m': 2},
        'export_kml': {'feature_collection': {'type': 'FeatureCollection', 'features': []}},
        'forecast_pv_ridge': {'train': [{'features': [i], 'target': i * 2} for i in range(3)], 'predict': [{'features': [3]}]},
        'normalize_telemetry': {'payload': {'power': 100}}, 'earth_engine_status': {}, 'earth_engine_initialize': {'project': 'mock'},
        'google_solar_status': {}, 'google_solar_building_insights': {'latitude': 35, 'longitude': 51},
        'google_solar_data_layers': {'latitude': 35, 'longitude': 51}, **NEW_TOOL_ARGUMENTS,
    }
    session, headers = initialize(client)
    response = result(rpc(session, 'tools/call', {'name': name, 'arguments': arguments[name]}, headers=headers))
    assert response['result'].get('isError') is not True, response


@pytest.mark.parametrize('name', ADDED_TOOLS)
def test_every_added_tool_through_transport(client, monkeypatch, tmp_path, name):
    from app.platform.integrations import IncomingRequestPayload
    from app.platform.site_intelligence import SiteIntelligenceRequest
    from app.services import (
        equipment_catalog,
        integration_service,
        load_catalog,
        market_storage,
    )
    from app.services.catalog_population import generic_load_records, official_seed_records
    from test_tsetmc_market import FakeProvider, sample_snapshots

    equipment_db = tmp_path / 'equipment.sqlite3'
    load_db = tmp_path / 'loads.sqlite3'
    integration_db = tmp_path / 'integrations.sqlite3'
    market_db = tmp_path / 'market.sqlite3'
    cfg = replace(
        mcp_server.settings,
        equipment_db_path=str(equipment_db),
        load_db_path=str(load_db),
        integration_db_path=str(integration_db),
        market_db_path=str(market_db),
    )
    monkeypatch.setattr(mcp_server, 'settings', cfg)

    official = official_seed_records()
    equipment_catalog.insert_revisions_bulk(equipment_db, official)
    generic = generic_load_records()[0]
    load_catalog.insert_revision(load_db, generic)

    jinko = next(x for x in official if x.manufacturer == 'JinkoSolar')
    req = rooftop_requirements()
    package = compile_design(DesignRequirements(**req))['engineering_package']
    graph = package['graph']
    cid = package['calculation_register'][0]['calculation_id']

    incoming = IncomingRequestPayload.model_validate({
        'source_request_id': 'mcp-transport-intake',
        'correlation_id': 'mcp-transport-correlation',
        'customer': {'full_name': 'MCP transport fixture'},
        'site': {
            'latitude_deg': 35.7,
            'longitude_deg': 51.4,
            'site_type': 'GROUND',
        },
        'loads': [{
            'name': 'Fixture load',
            'count': 1,
            'typical_power_w': 1500,
        }],
        'bill': None,
        'requirements': {'project_type': 'GROUND'},
        'equipment_preferences': [],
        'attachments': [],
    })
    receipt = integration_service.receive_request(
        integration_db,
        source='SOLARSANJ',
        payload=incoming,
        raw_body=b'fixture',
    )
    integration_service.convert_to_project_draft(
        integration_db,
        equipment_db,
        load_db,
        receipt.request.request_id,
    )

    market_row = sample_snapshots()[0]
    market_storage.insert_snapshot(market_db, market_row)
    monkeypatch.setattr(mcp_server, '_tsetmc_provider', lambda: FakeProvider())

    polygon = {
        'type': 'Polygon',
        'coordinates': [[
            [51.4000, 35.7000],
            [51.4010, 35.7000],
            [51.4010, 35.7010],
            [51.4000, 35.7010],
            [51.4000, 35.7000],
        ]],
    }
    site_request = SiteIntelligenceRequest.model_validate({
        'site_id': 'site.mcp.transport',
        'project_id': 'project.mcp.transport',
        'latitude_deg': 35.7,
        'longitude_deg': 51.4,
        'site_type': 'GROUND',
        'source_type': 'USER_INPUT',
        'source': 'pytest transport fixture',
        'confidence': 0.9,
        'geometry': polygon,
        'crs': 'EPSG:4326',
        'observations': [{
            'metric': 'SLOPE_DEG',
            'value': 4.0,
            'unit': 'deg',
            'source_type': 'USER_INPUT',
            'source': 'pytest transport fixture',
            'confidence': 0.9,
            'quality': 'VERIFIED',
        }],
    })
    site_result = mcp_server.site_intelligence_build(site_request)

    pan_text = '\n'.join([
        'Manufacturer=Vida Transport',
        'Model=PAN-620',
        'PNom=620',
        'Voc=50',
        'Vmp=42',
        'Isc=15',
        'Imp=14',
        'Width=1.13',
        'Height=2.28',
        'VMaxIEC=1500',
    ])

    arguments = {
        'design_pv_system': {'data': req},
        'generate_engineering_report': {'data': req, 'section': '18_yield'},
        'simulate_pv_bess_8760': {'data': {
            'timestamps': ['2025-01-01T00:00:00Z'],
            'pv_ac_kw': [1],
            'load_kw': [2],
            'grid_connected': False,
            'strategy': 'OFF_GRID_LOAD_FOLLOWING',
            'time_basis': 'PARTIAL',
            'timezone': 'UTC',
            'input_source': 'fixture',
        }},
        'optimize_pv_system': {'data': {
            'candidates': [{'candidate_id': 'a', 'feasible': True, 'metrics': {'npv': 10}}],
            'objectives': [{'metric': 'npv', 'direction': 'MAX'}],
        }},
        'analyze_design_change': {'graph': graph, 'changed_node_ids': ['requirements']},
        'review_pv_performance': {'data': {
            'actual_energy_kwh': [8],
            'expected_energy_kwh': [10],
            'absolute_tolerance_kwh': 1,
            'source': 'meter',
        }},
        'explain_design_decision': {'package': package, 'calculation_id': cid},
        'catalog_health': {},
        'catalog_search_modules': {'data': {'query': 'JinkoSolar', 'limit': 5}},
        'catalog_search_inverters': {'data': {'query': 'Sungrow', 'limit': 5}},
        'catalog_search_batteries': {'data': {'query': 'BYD', 'limit': 5}},
        'catalog_search_loads': {'data': {'limit': 5}},
        'catalog_load_taxonomy': {},
        'catalog_pin_selection': {'data': {
            'kind': 'PV_MODULE',
            'catalog_id': jinko.catalog_id,
            'revision': jinko.revision,
        }},
        'gis_validate_geometry': {'data': {'geometry': polygon, 'crs': 'EPSG:4326'}},
        'gis_geometry_metrics': {'data': {'geometry': polygon, 'crs': 'EPSG:4326'}},
        'gis_usable_area': {'data': {
            'site_geometry': polygon,
            'site_crs': 'EPSG:4326',
            'exclusions': [],
            'boundary_setback_m': 0,
        }},
        'site_intelligence_build': {'data': site_request.model_dump(mode='json')},
        'site_suitability_evaluate': {'data': {
            'site': site_result,
            'criteria': [{
                'criterion_id': 'slope',
                'metric': 'SLOPE_DEG',
                'criterion_type': 'SOFT_CRITERION',
                'mode': 'MINIMIZE',
                'weight': 1,
                'score_min': 0,
                'score_max': 20,
            }],
            'suitable_score_min': 0.7,
            'conditional_score_min': 0.4,
        }},
        'integration_inbox': {},
        'integration_request_detail': {'request_id': receipt.request.request_id},
        'integration_project_draft': {'request_id': receipt.request.request_id},
        'market_store_status': {},
        'market_latest': {'instrument': market_row.instrument, 'limit': 10},
        'market_history': {
            'instrument': market_row.instrument,
            'requested_date': market_row.trading_date.isoformat(),
            'limit': 10,
        },
        'market_report_latest': {},
        'tsetmc_fetch_daily_snapshots': {},
        'pvsyst_prepare_catalog_record': {
            'filename': 'transport.PAN',
            'content_text': pan_text,
            'revision': 1,
        },
        'layout_project_3d': {'data': {
            'feature_collection': {
                'type': 'FeatureCollection',
                'features': [{
                    'type': 'Feature',
                    'properties': {'panel_id': 'm1'},
                    'geometry': {
                        'type': 'Polygon',
                        'coordinates': [[[0, 0], [1, 0], [1, 2], [0, 2], [0, 0]]],
                    },
                }],
            },
            'plane': {'a': 0.0, 'b': 0.1, 'c': 1.0},
            'input_crs': 'metric',
            'sample_mode': 'CENTROID',
        }},
        'shading_obstacle_scene_3d': {'data': {
            'scene': {
                'scene_id': 'mcp.phase-h.scene',
                'obstacles': [{
                    'obstacle_id': 'wall',
                    'footprint_geojson': {
                        'type': 'Polygon',
                        'coordinates': [[[-1, -3], [1, -3], [1, -2], [-1, -2], [-1, -3]]],
                    },
                    'crs': 'metric',
                    'height_m': 3.0,
                    'base_elevation_m': 0.0,
                    'source': 'pytest transport fixture',
                }],
            },
            'samples': [{
                'sample_id': 'm1.center',
                'surface_id': 'm1',
                'point': {'x_m': 0.0, 'y_m': 0.0, 'z_m': 1.0},
            }],
            'solar_azimuth_deg': 180.0,
            'solar_elevation_deg': 30.0,
        }},
        'tracker_singleaxis': {'data': {
            'apparent_zenith_deg': 50.0,
            'solar_azimuth_deg': 135.0,
            'axis_tilt_deg': 0.0,
            'axis_azimuth_deg': 180.0,
            'max_angle_deg': 60.0,
            'backtrack': True,
            'gcr': 0.35,
            'cross_axis_tilt_deg': 0.0,
        }},
        'bifacial_infinite_sheds': {'data': {
            'surface_tilt_deg': 25.0,
            'surface_azimuth_deg': 180.0,
            'solar_zenith_deg': 35.0,
            'solar_azimuth_deg': 180.0,
            'gcr': 0.35,
            'row_center_height_m': 1.5,
            'pitch_m': 5.0,
            'ghi_w_m2': 850.0,
            'dhi_w_m2': 150.0,
            'dni_w_m2': 760.0,
            'albedo': 0.2,
            'albedo_source': 'pytest transport fixture',
            'bifaciality': 0.8,
        }},
    }
    # Phase 16 added mature GIS/document/diagram/pipeline tools. Reuse the
    # canonical transport payloads from the dedicated MCP wiring tests so this
    # legacy exhaustive transport fixture stays in exact registry parity.
    from test_mcp_wiring import _phase16_tool_arguments
    arguments.update(_phase16_tool_arguments())
    from app.services import commercial_imagery
    monkeypatch.setenv("VIDA_VANTOR_API_KEY", "transport-test-key")
    monkeypatch.setattr(commercial_imagery, "_request_json", lambda *a, **k: {
        "features": [{"id": "transport-scene", "collection": "wv03-vnir",
                      "properties": {"gsd": 0.3, "datetime": "2026-10-01T00:00:00Z"}}]
    })
    arguments.update({
        "satellite_imagery_providers": {},
        "satellite_imagery_search": {"data": {
            "provider": "VANTOR", "bbox": [51.4, 35.7, 51.401, 35.701], "limit": 1,
        }},
    })
    arguments["export_layout_obj"] = {"feature_collection": {
        "type": "FeatureCollection",
        "features": [{"type": "Feature", "geometry": {
            "type": "Polygon", "coordinates": [[
                [0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0], [0, 0, 0]
            ]]
        }}],
    }}
    arguments["run_cloud_3d_pipeline"] = {"data": {
        "layout": {
            "feature_collection": {"type": "FeatureCollection", "features": [{
                "type": "Feature", "properties": {"panel_id": "pv-1"},
                "geometry": {"type": "Polygon", "coordinates": [[
                    [0, 0], [1.3, 0], [1.3, 2.4], [0, 2.4], [0, 0]
                ]]},
            }]},
            "plane": {"a": 0, "b": 0, "c": 0},
        },
        "scene": {"scene_id": "transport", "crs": "LOCAL_METRIC",
                  "source": "synthetic test", "triangles": []},
        "solar_azimuth_deg": 180,
        "solar_elevation_deg": 45,
    }}
    assert set(arguments) == set(ADDED_TOOLS)
    session, headers = initialize(client)
    response = result(rpc(
        session,
        'tools/call',
        {'name': name, 'arguments': arguments[name]},
        headers=headers,
    ))
    assert response['result'].get('isError') is not True, response


def test_request_local_compiler_concurrency_and_report_values():
    raw = rooftop_requirements()
    def run(i):
        data = {**raw, 'project_id': f'project-{i}'}
        return compile_design(DesignRequirements(**data))
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
        outputs = list(executor.map(run, range(8)))
    assert len({out['project_id'] for out in outputs}) == 8
    assert all(out['valid_candidates'][0]['metrics']['annual_generation_kwh'] == pytest.approx(29700) for out in outputs)
