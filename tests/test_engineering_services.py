import asyncio

import httpx
import pytest

from app.engineering_models import (
    BessSizingInput, DesignValidationInput, FinancialInput, InverterCompatibilityInput,
    ModuleData, PVGISInput, StringSizingInput, SystemSizingInput, YieldInput,
)
from app.services import bess, design_qa, pv_electrical, pv_finance, pv_sizing, pv_yield, pvgis


MODULE = {
    'voc_v': 50.0, 'vmp_v': 42.0, 'isc_a': 14.0, 'imp_a': 13.0,
    'voc_temperature_coefficient': -0.28, 'vmp_temperature_coefficient': -0.35,
    'coefficient_unit': 'percent_per_c', 'reference_temperature_c': 25.0, 'power_w': 550.0,
}
INVERTER = {
    'max_dc_voltage_v': 1100.0, 'mppt_min_voltage_v': 200.0, 'mppt_max_voltage_v': 1000.0,
    'max_input_current_a': 30.0, 'max_short_circuit_current_a': 40.0,
    'current_limit_scope': 'per_mppt', 'mppt_count': 2, 'inputs_per_mppt': 2,
    'input_count': 4, 'ac_nominal_power_kw': 18.0, 'max_dc_power_kw': 25.0,
}


def by_category(report, category):
    return next(c for c in report['checks'] if c['category'] == category)


def test_pv_system_sizing_is_deterministic_and_area_checked():
    data = SystemSizingInput(required_annual_energy_kwh=15000, module_power_w=500,
                             specific_yield_kwh_per_kwp=1500, target_dc_ac_ratio=1.25,
                             module_area_m2=2.0, available_area_m2=50)
    first = pv_sizing.size_system(data)
    second = pv_sizing.size_system(data)
    assert first == second
    assert first['result']['required_dc_kwp'] == 10.0
    assert first['result']['module_count'] == 20
    assert by_category(first, 'area_constraint')['status'] == 'PASS'


def test_pv_system_sizing_missing_yield_is_not_checked():
    out = pv_sizing.size_system(SystemSizingInput(required_annual_energy_kwh=15000, module_power_w=500))
    assert by_category(out, 'energy_sizing')['status'] == 'NOT_CHECKED'
    assert out['result']['required_dc_kwp'] is None


def test_pv_string_sizing_checks_temperature_corrected_window():
    out = pv_electrical.size_strings(StringSizingInput(
        module=MODULE, inverter=INVERTER, minimum_cell_temperature_c=-10,
        maximum_cell_temperature_c=70, modules_per_string=18, parallel_strings=2))
    assert out['result']['valid_string_length_interval'] is not None
    assert by_category(out, 'maximum_voc')['status'] == 'PASS'
    assert by_category(out, 'inverter_input_current')['status'] == 'PASS'


def test_pv_string_sizing_missing_temperature_data_is_not_invented():
    out = pv_electrical.size_strings(StringSizingInput(module={'voc_v': 50, 'vmp_v': 42},
                                                            inverter={'max_dc_voltage_v': 1100}))
    assert by_category(out, 'string_length_interval')['status'] == 'NOT_CHECKED'
    assert by_category(out, 'maximum_voc')['status'] == 'NOT_CHECKED'


def test_inverter_compatibility_checks_mppt_inputs_and_ratio():
    out = pv_electrical.inverter_compatibility(InverterCompatibilityInput(
        module=MODULE, inverter=INVERTER, minimum_cell_temperature_c=-10,
        maximum_cell_temperature_c=70, modules_per_string=18, strings_per_mppt=[1, 1],
        dc_ac_ratio_min=0.9, dc_ac_ratio_max=1.3))
    assert out['result']['total_strings'] == 2
    assert by_category(out, 'mppt_count')['status'] == 'PASS'
    assert by_category(out, 'dc_ac_ratio')['status'] == 'PASS'


def test_bess_sizing_requires_explicit_efficiency_and_connection_limits():
    incomplete = bess.size_bess(BessSizingInput(required_energy_kwh=20, battery_module_energy_kwh=5))
    assert by_category(incomplete, 'battery_energy_sizing')['status'] == 'NOT_CHECKED'
    assert by_category(incomplete, 'bess_voltage_compatibility')['status'] == 'NOT_CHECKED'

    complete = bess.size_bess(BessSizingInput(
        required_energy_kwh=20, peak_power_kw=5, nominal_system_voltage_v=102.4,
        usable_dod=0.8, discharge_efficiency=0.95, battery_module_energy_kwh=5.12,
        battery_module_voltage_v=51.2, module_max_continuous_power_kw=2.5,
        series_connection_supported=True, max_modules_in_series=4,
        max_parallel_strings=10, bms_compatible=True))
    assert by_category(complete, 'battery_energy_sizing')['status'] == 'PASS'
    assert by_category(complete, 'bess_voltage_compatibility')['status'] == 'PASS'


def _provider_payload(peak=10.0, monthly=1250.0):
    return {
        'inputs': {'pv_module': {'peak_power': peak}},
        'meta': {'source': 'mock'},
        'outputs': {
            'monthly': {'fixed': [{'month': i, 'E_m': monthly} for i in range(1, 13)]},
            'totals': {'fixed': {'E_y': monthly * 12}},
        },
    }


def test_pvgis_solar_resource_uses_mocked_http_and_validates(monkeypatch):
    class Response:
        status_code = 200
        def json(self):
            return _provider_payload()

    class Client:
        def __init__(self, *args, **kwargs): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *args): return None
        async def get(self, url, params):
            assert url == pvgis.ENDPOINT
            assert params['peakpower'] == 10.0
            return Response()

    monkeypatch.setattr(pvgis.httpx, 'AsyncClient', Client)
    out = asyncio.run(pvgis.solar_resource(PVGISInput(
        latitude=35.7, longitude=51.4, tilt_deg=30, azimuth_deg=0,
        peak_power_kwp=10, system_loss_percent=14)))
    assert out['status'] == 'PASS'
    assert out['result']['annual_energy_kwh'] == 15000.0
    assert out['result']['response_validated'] is True


def test_pvgis_invalid_provider_payload_fails_closed(monkeypatch):
    class Response:
        status_code = 200
        def json(self):
            payload = _provider_payload()
            payload['outputs']['monthly']['fixed'].pop()
            return payload

    class Client:
        def __init__(self, *args, **kwargs): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *args): return None
        async def get(self, url, params): return Response()

    monkeypatch.setattr(pvgis.httpx, 'AsyncClient', Client)
    with pytest.raises(RuntimeError, match='invalid or unsupported'):
        asyncio.run(pvgis.solar_resource(PVGISInput(
            latitude=35.7, longitude=51.4, tilt_deg=30, azimuth_deg=0,
            peak_power_kwp=10, system_loss_percent=14)))


def test_pv_yield_estimate_does_not_invent_missing_basis():
    missing = pv_yield.estimate_yield(YieldInput(installed_dc_kwp=10))
    assert missing['result']['annual_energy_kwh'] is None
    assert by_category(missing, 'yield_data_availability')['status'] == 'NOT_CHECKED'

    out = pv_yield.estimate_yield(YieldInput(installed_dc_kwp=10,
                                              annual_specific_yield_kwh_per_kwp=1500))
    assert out['result']['annual_energy_kwh'] == 15000
    assert out['status'] == 'PASS'


def test_pv_financial_model_uses_only_supplied_values_and_is_deterministic():
    data = FinancialInput(capex=100000, annual_opex=1000, annual_generation_kwh=15000,
                          electricity_value_per_kwh=10, currency='TEST',
                          revenue_escalation_fraction=0, opex_escalation_fraction=0,
                          degradation_fraction=0.005, discount_rate=0.1, project_life_years=5)
    first = pv_finance.financial_model(data)
    second = pv_finance.financial_model(data)
    assert first == second
    assert first['result']['currency'] == 'TEST'
    assert len(first['result']['cash_flows']) == 6
    assert first['result']['cash_flows'][1]['revenue'] == 150000


def test_validate_pv_design_preserves_missing_as_not_checked_and_failures():
    missing = design_qa.validate_design(DesignValidationInput())
    assert missing['status'] == 'NOT_CHECKED'
    assert missing['result']['construction_ready'] is False
    assert by_category(missing, 'maximum_voc')['status'] == 'NOT_CHECKED'

    supplied_failure = {
        'checks': [{
            'category': 'maximum_voc', 'status': 'FAIL', 'limit': 1000,
            'calculated_value': 1050, 'reason': 'too high', 'source': 'test',
        }]
    }
    out = design_qa.validate_design(DesignValidationInput(string_sizing=supplied_failure,
                                                           module_data=ModuleData(**MODULE)))
    assert by_category(out, 'maximum_voc')['status'] == 'FAIL'
    assert out['status'] == 'FAIL'
