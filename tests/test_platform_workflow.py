import copy
from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.platform.models import DesignRequirements
from app.platform.workflow import compile_design
from app.platform.package import EngineeringPackage, bom
from app.platform.graph import KnowledgeGraph
from test_engineering_services import MODULE, INVERTER
from test_platform_simulation import BATTERY


def rooftop_requirements():
    return dict(project_id='roof-project', revision=1, project_type='ROOFTOP', intent='TARGET_CAPACITY', target_dc_kwp=19.8,
        modules=[dict(component_id='m1', revision=1, electrical=MODULE, width_m=1, height_m=2, evidence_ids=['module-datasheet'])],
        inverters=[dict(component_id='i1', revision=1, electrical=INVERTER, startup_voltage_v=150, evidence_ids=['inverter-datasheet'])],
        modules_per_string_options=[18], strings_per_mppt_options=[[1, 1]],
        minimum_cell_temperature_c=-10, maximum_cell_temperature_c=70, dc_ac_ratio_min=.9, dc_ac_ratio_max=1.3,
        layout=dict(boundary={'type': 'Polygon', 'coordinates': [[[0, 0], [12, 0], [12, 12], [0, 12], [0, 0]]]},
                    crs='metric', gap_x_m=.02, gap_y_m=.02, setback_m=.5, footprint_rotation_deg=90),
        specific_yield_kwh_per_kwp=1500,
        finance=dict(capex=100000, annual_opex=1000, annual_generation_kwh=9999, electricity_value_per_kwh=10, currency='TOMAN',
            revenue_escalation_fraction=0, opex_escalation_fraction=0, degradation_fraction=.005, discount_rate=.1, project_life_years=5),
        evidence=[dict(evidence_id='module-datasheet', type='USER_INPUT', source='synthetic module'),
                  dict(evidence_id='inverter-datasheet', type='USER_INPUT', source='synthetic inverter')])


def test_rooftop_end_to_end_package_core_consistency_trace_and_safety():
    data = DesignRequirements(**rooftop_requirements())
    out = compile_design(data)
    assert out['candidate_count'] == 1 and out['selected_candidate_id']
    c = out['valid_candidates'][0]
    assert c['constraint_status'] == 'FEASIBLE'
    assert c['metrics']['annual_generation_kwh'] == pytest.approx(29700)
    package = EngineeringPackage.model_validate(out['engineering_package'])
    assert package.sections['18_yield']['annual_energy_kwh'] == c['yield']['result']['annual_energy_kwh']
    assert package.sections['21_financial_analysis']['npv'] == c['finance']['result']['npv']
    assert package.sections['30_bom'] == bom(package.topology)
    assert package.qa == c['qa']
    assert package.construction_ready is False
    assert next(q for q in package.qa if q['category'] == 'structural_approval')['status'] == 'NOT_CHECKED'
    assert package.status == 'PARTIAL'
    text = package.to_json()
    assert EngineeringPackage.from_json(text).to_json() == text
    assert 'evidence:module-datasheet' in package.graph.trace(c['candidate_id'] + ':finance')
    impact = package.graph.impact([c['candidate_id'] + ':module'])
    assert c['candidate_id'] + ':layout' in impact['stale_results']
    assert c['candidate_id'] + ':finance' in impact['stale_results']
    with pytest.raises(ValueError): package.model_copy(update={'graph': KnowledgeGraph.model_validate(impact['graph'])}).to_json()


def test_pv_bess_8760_end_to_end_with_finance_and_soc():
    raw = rooftop_requirements()
    raw.pop('specific_yield_kwh_per_kwp')
    raw['evidence'].append(dict(evidence_id='source', type='USER_INPUT', source='battery fixture'))
    timestamps = [datetime(2025, 1, 1, tzinfo=timezone.utc) + timedelta(hours=i) for i in range(8760)]
    raw['simulation'] = dict(timestamps=timestamps, pv_ac_kw=[10 if 8 <= t.hour < 16 else 0 for t in timestamps],
        load_kw=[1] * 8760, critical_load_kw=[.5] * 8760, grid_connected=False, strategy='OFF_GRID_LOAD_FOLLOWING',
        battery=BATTERY, time_basis='CALENDAR_YEAR', timezone='UTC', input_source='synthetic profile')
    raw['simulation_reference_dc_kwp'] = 19.8
    out = compile_design(DesignRequirements(**raw))
    c = out['valid_candidates'][0]
    assert c['simulation']['interval_count'] == 8760
    assert abs(c['simulation']['annual_balance_residual_kwh']) < 1e-8
    assert c['finance']['result']['currency'] == 'TOMAN'
    assert c['yield']['result']['annual_energy_kwh'] == pytest.approx(c['simulation']['annual']['pv_kwh'] - c['simulation']['annual']['curtailment_kwh'])
    assert c['finance']['normalized_inputs']['annual_generation_kwh'] == c['yield']['result']['annual_energy_kwh']
    assert c['simulation']['reliability']['unserved_energy_kwh'] > 0
    assert '16_energy_flow' in out['engineering_package']['sections']


def test_incompatible_design_pruned_with_no_false_success():
    raw = rooftop_requirements()
    raw['inverters'][0]['electrical'] = {**INVERTER, 'max_dc_voltage_v': 500, 'mppt_max_voltage_v': 450}
    out = compile_design(DesignRequirements(**raw))
    assert out['status'] == 'BLOCKED' and not out['valid_candidates']
    blocker = out['rejected_candidates'][0]['blockers'][0]
    assert blocker['status'] == 'VIOLATED' and blocker['unit'] == 'V'
    assert blocker['actual'] > blocker['limit']
    assert out['rejected_candidates'][0]['pruned_before_simulation']


def test_conflicting_datasheets_block_and_unknown_dimensions_do_not_pass():
    raw = rooftop_requirements()
    raw['evidence'].extend([dict(evidence_id='a', type='MANUFACTURER_DATASHEET', source='a', source_reference='m1.power', value=500, unit='W'),
                            dict(evidence_id='b', type='MANUFACTURER_DATASHEET', source='b', source_reference='m1.power', value=550, unit='W')])
    assert compile_design(DesignRequirements(**raw))['status'] == 'BLOCKED'
    raw = rooftop_requirements()
    raw['modules'][0]['width_m'] = None
    assert not compile_design(DesignRequirements(**raw))['valid_candidates']


def test_design_locks_and_candidate_bounds():
    raw = rooftop_requirements()
    raw['module_lock'] = 'not-in-catalog'
    assert compile_design(DesignRequirements(**raw))['status'] == 'BLOCKED'
    raw = rooftop_requirements()
    raw['modules_per_string_options'] = [17, 18, 19]
    raw['max_candidates'] = 1
    out = compile_design(DesignRequirements(**raw))
    assert out['candidate_count'] == 1 and out['blockers']


def test_missing_evidence_and_package_versions_rejected():
    raw = rooftop_requirements()
    raw['evidence'] = raw['evidence'][:1]
    with pytest.raises(ValidationError): DesignRequirements(**raw)
    package = compile_design(DesignRequirements(**rooftop_requirements()))['engineering_package']
    package['schema_version'] = '9.0'
    with pytest.raises(ValidationError): EngineeringPackage.model_validate(package)


def test_calculation_register_declares_stable_engine_ids():
    raw = rooftop_requirements()
    raw.pop('specific_yield_kwh_per_kwp')
    raw['evidence'].append(dict(evidence_id='source', type='USER_INPUT', source='battery fixture'))
    timestamps = [
        datetime(2025, 1, 1, tzinfo=timezone.utc) + timedelta(hours=i)
        for i in range(24)
    ]
    raw['simulation'] = dict(
        timestamps=timestamps,
        pv_ac_kw=[10 if 8 <= t.hour < 16 else 0 for t in timestamps],
        load_kw=[1] * 24,
        critical_load_kw=[.5] * 24,
        grid_connected=False,
        strategy='OFF_GRID_LOAD_FOLLOWING',
        battery=BATTERY,
        time_basis='PARTIAL',
        timezone='UTC',
        input_source='synthetic provenance test',
    )
    raw['simulation_reference_dc_kwp'] = 19.8

    out = compile_design(DesignRequirements(**raw))
    package = EngineeringPackage.model_validate(out['engineering_package'])

    expected = {
        'electrical': 'vida.electrical',
        'solar_physics': 'vida.solar_physics',
        'yield': 'vida.yield',
        'finance': 'vida.finance',
        'simulation': 'vida.simulation',
    }
    observed = {
        item['domain']: item['engine_id']
        for item in package.calculation_register
    }

    for domain, engine_id in expected.items():
        if domain in observed:
            assert observed[domain] == engine_id

    assert observed['electrical'] == 'vida.electrical'
    assert observed['simulation'] == 'vida.simulation'
    assert all(item.get('engine_id') for item in package.calculation_register)
