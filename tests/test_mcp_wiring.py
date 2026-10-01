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
    assert {tool['name'] for tool in result(discovery)['result']['tools']} == TOOLS
    output = result(rpc(session, 'tools/call', {'name': 'get_backend_status', 'arguments': {}}, headers=headers))
    assert not output['result'].get('isError')
    assert json.loads(output['result']['content'][0]['text'])['version'] == '0.3.0'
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
    assert session.get('/health').json()['version'] == '0.3.0'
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
