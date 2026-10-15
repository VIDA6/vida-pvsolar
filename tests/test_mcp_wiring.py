import base64
import importlib
import json
from dataclasses import replace

import pytest
from app.platform.capabilities import ADDED_TOOLS
from app import __version__
from fastapi.testclient import TestClient

from app import config

TOOLS = {
    'get_backend_status', 'get_capabilities', 'parse_pvsyst', 'fit_roof_plane',
    'pack_pv_modules', 'export_kml', 'forecast_pv_ridge', 'normalize_telemetry',
    'earth_engine_status', 'earth_engine_initialize', 'google_solar_status',
    'google_solar_building_insights', 'google_solar_data_layers',
    'pv_system_sizing', 'pv_string_sizing', 'inverter_compatibility', 'bess_sizing',
    'pvgis_solar_resource', 'pv_yield_estimate', 'pv_financial_model', 'validate_pv_design',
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
    # Additive platform tools are intentional; the original 21 names stay exact.
    discovered = {tool['name'] for tool in result(discovery)['result']['tools']}
    assert discovered == TOOLS | set(ADDED_TOOLS)
    assert TOOLS <= discovered
    output = result(rpc(session, 'tools/call', {'name': 'get_backend_status', 'arguments': {}}, headers=headers))
    assert not output['result'].get('isError')
    assert json.loads(output['result']['content'][0]['text'])['version'] == __version__

    capability_output = result(
        rpc(
            session,
            'tools/call',
            {'name': 'get_capabilities', 'arguments': {}},
            headers=headers,
        )
    )
    assert not capability_output['result'].get('isError')
    mcp_capabilities = json.loads(capability_output['result']['content'][0]['text'])
    rest_capabilities = session.get('/capabilities').json()
    for key in (
        'capability_status_vocabulary',
        'feature_registry',
        'platform_operational_features',
    ):
        assert mcp_capabilities[key] == rest_capabilities[key]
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
    assert session.get('/health').json()['version'] == __version__
    assert session.get('/openapi.json').status_code == 200
    assert session.get('/capabilities').status_code == 200


NEW_TOOL_ARGUMENTS = {
    'pv_system_sizing': {'data': {
        'required_annual_energy_kwh': 15000,
        'module_power_w': 500,
        'specific_yield_kwh_per_kwp': 1500,
        'target_dc_ac_ratio': 1.25,
        'available_area_m2': 60,
        'module_area_m2': 2.2,
    }},
    'pv_string_sizing': {'data': {
        'module': {
            'voc_v': 50.0, 'vmp_v': 42.0, 'isc_a': 14.0, 'imp_a': 13.0,
            'voc_temperature_coefficient': -0.28, 'vmp_temperature_coefficient': -0.35,
            'coefficient_unit': 'percent_per_c', 'reference_temperature_c': 25.0,
            'power_w': 550.0,
        },
        'inverter': {
            'max_dc_voltage_v': 1100.0, 'mppt_min_voltage_v': 200.0,
            'mppt_max_voltage_v': 1000.0, 'max_input_current_a': 30.0,
            'max_short_circuit_current_a': 40.0, 'current_limit_scope': 'per_mppt',
        },
        'minimum_cell_temperature_c': -10.0, 'maximum_cell_temperature_c': 70.0,
        'modules_per_string': 18, 'parallel_strings': 2,
    }},
    'inverter_compatibility': {'data': {
        'module': {
            'voc_v': 50.0, 'vmp_v': 42.0, 'isc_a': 14.0, 'imp_a': 13.0,
            'voc_temperature_coefficient': -0.28, 'vmp_temperature_coefficient': -0.35,
            'coefficient_unit': 'percent_per_c', 'reference_temperature_c': 25.0,
            'power_w': 550.0,
        },
        'inverter': {
            'max_dc_voltage_v': 1100.0, 'mppt_min_voltage_v': 200.0,
            'mppt_max_voltage_v': 1000.0, 'max_input_current_a': 30.0,
            'max_short_circuit_current_a': 40.0, 'current_limit_scope': 'per_mppt',
            'mppt_count': 2, 'inputs_per_mppt': 2, 'input_count': 4,
            'ac_nominal_power_kw': 18.0, 'max_dc_power_kw': 25.0,
        },
        'minimum_cell_temperature_c': -10.0, 'maximum_cell_temperature_c': 70.0,
        'modules_per_string': 18, 'strings_per_mppt': [1, 1],
        'dc_ac_ratio_min': 0.9, 'dc_ac_ratio_max': 1.3,
    }},
    'bess_sizing': {'data': {
        'required_energy_kwh': 20.0, 'peak_power_kw': 5.0,
        'nominal_system_voltage_v': 102.4, 'usable_dod': 0.8,
        'discharge_efficiency': 0.95, 'battery_module_energy_kwh': 5.12,
        'battery_module_voltage_v': 51.2, 'module_max_continuous_power_kw': 2.5,
        'series_connection_supported': True, 'max_modules_in_series': 4,
        'max_parallel_strings': 10, 'bms_compatible': True,
    }},
    'pvgis_solar_resource': {'data': {
        'latitude': 35.7, 'longitude': 51.4, 'tilt_deg': 30.0,
        'azimuth_deg': 0.0, 'peak_power_kwp': 10.0, 'system_loss_percent': 14.0,
    }},
    'pv_yield_estimate': {'data': {
        'installed_dc_kwp': 10.0, 'annual_specific_yield_kwh_per_kwp': 1500.0,
    }},
    'pv_financial_model': {'data': {
        'capex': 100000.0, 'annual_opex': 1000.0, 'annual_generation_kwh': 15000.0,
        'electricity_value_per_kwh': 10.0, 'currency': 'TEST',
        'revenue_escalation_fraction': 0.0, 'opex_escalation_fraction': 0.0,
        'degradation_fraction': 0.005, 'discount_rate': 0.1, 'project_life_years': 5,
    }},
    'validate_pv_design': {'data': {}},
}


def _mock_pvgis_result(data):
    return {
        'inputs': data.model_dump(exclude_unset=True),
        'normalized_inputs': data.model_dump(),
        'result': {
            'source': 'PVGIS', 'production_type': 'SIMULATED',
            'annual_energy_kwh': 15000.0, 'monthly_energy_kwh': [1250.0] * 12,
            'response_validated': True,
        },
        'status': 'PASS',
        'checks': [{
            'category': 'yield_data_availability', 'status': 'PASS', 'limit': None,
            'calculated_value': 15000.0, 'reason': 'mocked PVGIS response', 'source': 'PVGIS',
        }],
        'assumptions': [], 'equations': [], 'warnings': [], 'limitations': [],
    }


@pytest.mark.parametrize('tool_name', list(NEW_TOOL_ARGUMENTS))
def test_each_new_engineering_tool_through_mcp_transport(client, monkeypatch, tool_name):
    session, _ = client
    import app.mcp_server

    async def fake_solar_resource(data):
        return _mock_pvgis_result(data)

    monkeypatch.setattr(app.mcp_server.pvgis, 'solar_resource', fake_solar_resource)

    init = rpc(session, 'initialize', {'protocolVersion': '2025-06-18', 'capabilities': {},
                                      'clientInfo': {'name': 'engineering-test', 'version': '1'}})
    init_body = result(init)
    assert init_body['result']['protocolVersion'] == '2025-06-18'
    headers = {'MCP-Protocol-Version': '2025-06-18', 'Origin': 'https://client.example.com'}
    session_id = init.headers.get('mcp-session-id')
    if session_id:
        headers['Mcp-Session-Id'] = session_id
    notification = session.post('/mcp', json={'jsonrpc': '2.0', 'method': 'notifications/initialized'},
                                headers={'Accept': 'application/json, text/event-stream', **headers})
    assert notification.status_code == 202

    output = result(rpc(session, 'tools/call', {
        'name': tool_name,
        'arguments': NEW_TOOL_ARGUMENTS[tool_name],
    }, headers=headers))
    assert not output['result'].get('isError'), output
    payload = json.loads(output['result']['content'][0]['text'])
    assert 'status' in payload
    assert 'checks' in payload
    if tool_name == 'pvgis_solar_resource':
        assert payload['result']['source'] == 'PVGIS'
    if tool_name == 'validate_pv_design':
        assert payload['status'] == 'NOT_CHECKED'


def test_get_capabilities_reports_all_new_engineering_tools(client):
    session, _ = client
    init = rpc(session, 'initialize', {'protocolVersion': '2025-06-18', 'capabilities': {},
                                      'clientInfo': {'name': 'capabilities-test', 'version': '1'}})
    result(init)
    headers = {'MCP-Protocol-Version': '2025-06-18', 'Origin': 'https://client.example.com'}
    session_id = init.headers.get('mcp-session-id')
    if session_id:
        headers['Mcp-Session-Id'] = session_id
    session.post('/mcp', json={'jsonrpc': '2.0', 'method': 'notifications/initialized'},
                 headers={'Accept': 'application/json, text/event-stream', **headers})
    output = result(rpc(session, 'tools/call', {'name': 'get_capabilities', 'arguments': {}}, headers=headers))
    payload = json.loads(output['result']['content'][0]['text'])
    assert set(payload['engineering_tools']) == set(NEW_TOOL_ARGUMENTS)
    assert payload['engineering_result_statuses'] == ['PASS', 'WARNING', 'FAIL', 'NOT_CHECKED']


def _phase16_tool_arguments():
    from test_document_intelligence_v2 import text_pdf

    roof = {
        "type": "Polygon",
        "coordinates": [[
            [500000.0, 3900000.0],
            [500010.0, 3900000.0],
            [500010.0, 3900010.0],
            [500000.0, 3900010.0],
            [500000.0, 3900000.0],
        ]],
    }
    source = {
        "source_type": "USER_DRAWN",
        "source": "phase16-test",
        "confidence": 0.95,
    }
    grid = {
        "network_id": "grid.phase16",
        "buses": [{"bus_id": "b1", "nominal_voltage_kv": 20.0}],
        "lines": [],
        "transformers": [],
        "loads": [],
        "generators": [],
        "storage": [],
        "external_grids": [{"external_grid_id": "utility", "bus_id": "b1"}],
        "source": "phase16-test",
    }
    pdf = text_pdf(
        "Demo Solar D-620 Maximum Power at STC 620 W Open Circuit Voltage 50.2 V "
        "Maximum Power Voltage 42.1 V Short Circuit Current 15.4 A "
        "Maximum Power Current 14.73 A Module Efficiency 22.4 percent "
        "Maximum System Voltage 1500 V"
    )
    return {
        "get_map_bbox": {
            "data": {"latitude": 35.7, "longitude": 51.4, "radius_m": 100.0}
        },
        "roof_polygon_from_points": {
            "data": {
                "points": [
                    {"x": 500000.0, "y": 3900000.0},
                    {"x": 500010.0, "y": 3900000.0},
                    {"x": 500010.0, "y": 3900010.0},
                    {"x": 500000.0, "y": 3900010.0},
                ],
                "crs": "EPSG:32639",
                "source": source,
            }
        },
        "measure_polygon": {
            "data": {"geometry": roof, "crs": "EPSG:32639"}
        },
        "measure_distance": {
            "data": {
                "left": {"type": "Point", "coordinates": [500000.0, 3900000.0]},
                "right": {"type": "Point", "coordinates": [500003.0, 3900004.0]},
                "crs": "EPSG:32639",
            }
        },
        "coordinate_to_local_xy": {
            "data": {
                "coordinate": {"x": 500003.0, "y": 3900004.0},
                "origin": {"x": 500000.0, "y": 3900000.0},
                "crs": "EPSG:32639",
            }
        },
        "true_scale_layout": {
            "data": {
                "boundary": roof,
                "crs": "EPSG:32639",
                "module_width_m": 1.0,
                "module_height_m": 2.0,
                "orientation_deg": 0.0,
                "max_module_count": 100,
            }
        },
        "analyze_rooftop": {
            "data": {
                "rooftop_study_id": "roof.phase16",
                "roof_geometry": roof,
                "roof_crs": "EPSG:32639",
                "roof_source": source,
                "edge_setback_m": 0.0,
                "explicit_module": {
                    "width_m": 1.0,
                    "height_m": 2.0,
                    "pmax_w": 500.0,
                    "source": source,
                    "confidence": "MEDIUM",
                },
                "layout_reference_deg": 0.0,
            }
        },
        "document_analyze": {
            "data": {
                "filename": "demo.pdf",
                "mime_type": "application/pdf",
                "content_base64": base64.b64encode(pdf).decode("ascii"),
                "manufacturer_candidates": ["Demo Solar"],
                "model_candidates": ["D-620"],
            }
        },
        "datasheet_extract": {
            "data": {
                "document": {
                    "document_id": "doc.phase16",
                    "equipment_type": "PV_MODULE",
                    "manufacturer": "Demo Solar",
                    "model": "D-620",
                    "source_type": "MANUFACTURER_DATASHEET",
                    "source_reference": "https://manufacturer.example/demo.pdf",
                    "sha256": "a" * 64,
                    "downloaded_at": "2026-10-05T00:00:00Z",
                    "page_count": 1,
                    "pages": ["placeholder"],
                },
                "text": {
                    "pages": [
                        "Maximum Power at STC: 620 W Open Circuit Voltage: 50.2 V "
                        "Maximum Power Voltage: 42.1 V Short Circuit Current: 15.4 A "
                        "Maximum Power Current: 14.73 A"
                    ],
                    "tables": [],
                    "native_text_used": True,
                    "table_parser_used": False,
                    "ocr_used": False,
                    "text_method": "NATIVE_TEXT",
                },
                "parser_version": "phase16-regex-v2",
            }
        },
        "diagram_generate": {
            "data": {
                "diagram_type": "SLD",
                "output_format": "BOTH",
                "grid_network": grid,
            }
        },
        "engineering_pipeline_run": {
            "data": {
                "study_id": "study.phase16",
                "project_id": "project.phase16",
                "site_reference": "site:phase16",
                "grid_network": grid,
            }
        },
    }


@pytest.mark.parametrize("tool_name", [
    "get_map_bbox",
    "roof_polygon_from_points",
    "measure_polygon",
    "measure_distance",
    "coordinate_to_local_xy",
    "true_scale_layout",
    "analyze_rooftop",
    "document_analyze",
    "datasheet_extract",
    "diagram_generate",
    "engineering_pipeline_run",
])
def test_phase16_mature_tools_through_mcp_transport(client, tool_name):
    session, _ = client
    init = rpc(
        session,
        "initialize",
        {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "phase16-test", "version": "1"},
        },
    )
    result(init)
    headers = {
        "MCP-Protocol-Version": "2025-06-18",
        "Origin": "https://client.example.com",
    }
    session_id = init.headers.get("mcp-session-id")
    if session_id:
        headers["Mcp-Session-Id"] = session_id
    session.post(
        "/mcp",
        json={"jsonrpc": "2.0", "method": "notifications/initialized"},
        headers={"Accept": "application/json, text/event-stream", **headers},
    )

    args = _phase16_tool_arguments()[tool_name]
    output = result(
        rpc(
            session,
            "tools/call",
            {"name": tool_name, "arguments": args},
            headers=headers,
        )
    )
    assert not output["result"].get("isError"), output


@pytest.mark.parametrize(
    ("path", "tool_name"),
    [
        ("/v1/rooftop/analyze", "analyze_rooftop"),
        ("/v1/documents/analyze", "document_analyze"),
        ("/v1/datasheets/extract", "datasheet_extract"),
        ("/v1/diagrams/generate", "diagram_generate"),
        ("/v1/engineering/pipeline/run", "engineering_pipeline_run"),
    ],
)
def test_phase16_rest_surfaces_use_same_typed_payloads(client, path, tool_name):
    session, _ = client
    response = session.post(
        path,
        json=_phase16_tool_arguments()[tool_name]["data"],
        headers={"Authorization": "Bearer test-secret"},
    )
    assert response.status_code == 200, response.text


def test_phase16_does_not_expose_foundation_only_geocoding_as_mcp_tool():
    assert "geocode" not in ADDED_TOOLS
    assert "reverse_geocode" not in ADDED_TOOLS


def _phase16_tool_arguments():
    from test_document_intelligence_v2 import text_pdf

    roof = {
        "type": "Polygon",
        "coordinates": [[
            [500000.0, 3900000.0],
            [500010.0, 3900000.0],
            [500010.0, 3900010.0],
            [500000.0, 3900010.0],
            [500000.0, 3900000.0],
        ]],
    }
    source = {
        "source_type": "USER_DRAWN",
        "source": "phase16-test",
        "confidence": 0.95,
    }
    grid = {
        "network_id": "grid.phase16",
        "buses": [{"bus_id": "b1", "nominal_voltage_kv": 20.0}],
        "lines": [],
        "transformers": [],
        "loads": [],
        "generators": [],
        "storage": [],
        "external_grids": [{"external_grid_id": "utility", "bus_id": "b1"}],
        "source": "phase16-test",
    }
    pdf = text_pdf(
        "Demo Solar D-620 Maximum Power at STC 620 W Open Circuit Voltage 50.2 V "
        "Maximum Power Voltage 42.1 V Short Circuit Current 15.4 A "
        "Maximum Power Current 14.73 A Module Efficiency 22.4 percent "
        "Maximum System Voltage 1500 V"
    )
    return {
        "get_map_bbox": {
            "data": {"latitude": 35.7, "longitude": 51.4, "radius_m": 100.0}
        },
        "roof_polygon_from_points": {
            "data": {
                "points": [
                    {"x": 500000.0, "y": 3900000.0},
                    {"x": 500010.0, "y": 3900000.0},
                    {"x": 500010.0, "y": 3900010.0},
                    {"x": 500000.0, "y": 3900010.0},
                ],
                "crs": "EPSG:32639",
                "source": source,
            }
        },
        "measure_polygon": {
            "data": {"geometry": roof, "crs": "EPSG:32639"}
        },
        "measure_distance": {
            "data": {
                "left": {"type": "Point", "coordinates": [500000.0, 3900000.0]},
                "right": {"type": "Point", "coordinates": [500003.0, 3900004.0]},
                "crs": "EPSG:32639",
            }
        },
        "coordinate_to_local_xy": {
            "data": {
                "coordinate": {"x": 500003.0, "y": 3900004.0},
                "origin": {"x": 500000.0, "y": 3900000.0},
                "crs": "EPSG:32639",
            }
        },
        "true_scale_layout": {
            "data": {
                "boundary": roof,
                "crs": "EPSG:32639",
                "module_width_m": 1.0,
                "module_height_m": 2.0,
                "orientation_deg": 0.0,
                "max_module_count": 100,
            }
        },
        "analyze_rooftop": {
            "data": {
                "rooftop_study_id": "roof.phase16",
                "roof_geometry": roof,
                "roof_crs": "EPSG:32639",
                "roof_source": source,
                "edge_setback_m": 0.0,
                "explicit_module": {
                    "width_m": 1.0,
                    "height_m": 2.0,
                    "pmax_w": 500.0,
                    "source": source,
                    "confidence": "MEDIUM",
                },
                "layout_reference_deg": 0.0,
            }
        },
        "document_analyze": {
            "data": {
                "filename": "demo.pdf",
                "mime_type": "application/pdf",
                "content_base64": base64.b64encode(pdf).decode("ascii"),
                "manufacturer_candidates": ["Demo Solar"],
                "model_candidates": ["D-620"],
            }
        },
        "datasheet_extract": {
            "data": {
                "document": {
                    "document_id": "doc.phase16",
                    "equipment_type": "PV_MODULE",
                    "manufacturer": "Demo Solar",
                    "model": "D-620",
                    "source_type": "MANUFACTURER_DATASHEET",
                    "source_reference": "https://manufacturer.example/demo.pdf",
                    "sha256": "a" * 64,
                    "downloaded_at": "2026-10-05T00:00:00Z",
                    "page_count": 1,
                    "pages": ["placeholder"],
                },
                "text": {
                    "pages": [
                        "Maximum Power at STC: 620 W Open Circuit Voltage: 50.2 V "
                        "Maximum Power Voltage: 42.1 V Short Circuit Current: 15.4 A "
                        "Maximum Power Current: 14.73 A"
                    ],
                    "tables": [],
                    "native_text_used": True,
                    "table_parser_used": False,
                    "ocr_used": False,
                    "text_method": "NATIVE_TEXT",
                },
                "parser_version": "phase16-regex-v2",
            }
        },
        "diagram_generate": {
            "data": {
                "diagram_type": "SLD",
                "output_format": "BOTH",
                "grid_network": grid,
            }
        },
        "engineering_pipeline_run": {
            "data": {
                "study_id": "study.phase16",
                "project_id": "project.phase16",
                "site_reference": "site:phase16",
                "grid_network": grid,
            }
        },
    }


@pytest.mark.parametrize("tool_name", [
    "get_map_bbox",
    "roof_polygon_from_points",
    "measure_polygon",
    "measure_distance",
    "coordinate_to_local_xy",
    "true_scale_layout",
    "analyze_rooftop",
    "document_analyze",
    "datasheet_extract",
    "diagram_generate",
    "engineering_pipeline_run",
])
def test_phase16_mature_tools_through_mcp_transport(client, tool_name):
    session, _ = client
    init = rpc(
        session,
        "initialize",
        {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "phase16-test", "version": "1"},
        },
    )
    result(init)
    headers = {
        "MCP-Protocol-Version": "2025-06-18",
        "Origin": "https://client.example.com",
    }
    session_id = init.headers.get("mcp-session-id")
    if session_id:
        headers["Mcp-Session-Id"] = session_id
    session.post(
        "/mcp",
        json={"jsonrpc": "2.0", "method": "notifications/initialized"},
        headers={"Accept": "application/json, text/event-stream", **headers},
    )

    args = _phase16_tool_arguments()[tool_name]
    output = result(
        rpc(
            session,
            "tools/call",
            {"name": tool_name, "arguments": args},
            headers=headers,
        )
    )
    assert not output["result"].get("isError"), output


@pytest.mark.parametrize(
    ("path", "tool_name"),
    [
        ("/v1/rooftop/analyze", "analyze_rooftop"),
        ("/v1/documents/analyze", "document_analyze"),
        ("/v1/datasheets/extract", "datasheet_extract"),
        ("/v1/diagrams/generate", "diagram_generate"),
        ("/v1/engineering/pipeline/run", "engineering_pipeline_run"),
    ],
)
def test_phase16_rest_surfaces_use_same_typed_payloads(client, path, tool_name):
    session, _ = client
    response = session.post(
        path,
        json=_phase16_tool_arguments()[tool_name]["data"],
        headers={"Authorization": "Bearer test-secret"},
    )
    assert response.status_code == 200, response.text


def test_phase16_does_not_expose_foundation_only_geocoding_as_mcp_tool():
    assert "geocode" not in ADDED_TOOLS
    assert "reverse_geocode" not in ADDED_TOOLS
