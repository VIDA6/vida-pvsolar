import json

import pytest
from pydantic import ValidationError

from app.platform.analytics import (LossInput, loss_tree, UncertaintyInput, energy_percentiles,
                                    MonteCarloInput, monte_carlo, PerformanceInput, performance)
from app.platform.bos import cable_calculation
from app.platform.constraints import Constraint, evaluate_constraints
from app.platform.evidence import evidence_conflicts, freeze_revision, revision_diff, input_hash
from app.platform.foundations import Topology, TwinModel, StudyRequest, StudyResult, StructuralInput
from app.platform.graph import KnowledgeGraph
from app.platform.models import CableInput, Evidence, LossFactor
from app.platform.losses import resolve_boundary
from app.platform.optimization import OptimizationInput, optimize
from app.platform.package import tabular_csv, bom, EngineeringPackage
from app.engineering_models import FinancialInput, StringSizingInput
from app.services import pv_finance, pv_electrical, roof


def test_cable_golden_temperature_and_ampacity_unknown():
    out = cable_calculation(CableInput(cable_id='c1', one_way_length_m=50, section_mm2=10,
        resistivity_ohm_mm2_per_m=.0175, resistance_temperature_coefficient_per_c=.004,
        conductor_temperature_c=70, reference_temperature_c=20, current_a=10, voltage_v=500,
        circuit='DC_TWO_WIRE', operating_hours=1000, source='test'))
    assert out['resistance_per_conductor_ohm'] == pytest.approx(.105)
    assert out['voltage_drop_v'] == pytest.approx(2.1)
    assert out['power_loss_w'] == pytest.approx(21)
    assert out['energy_loss_kwh'] == pytest.approx(21)
    assert out['derated_ampacity_a'] is None
    assert out['checks'][1]['status'] == 'NOT_CHECKED'


def test_loss_order_and_double_counting():
    raw = dict(gross_energy_kwh=100, basis='GROSS_BEFORE_LISTED_LOSSES',
               ordered_factors=[dict(category='soiling', fraction=.1, source='assumed'),
                                dict(category='wiring', fraction=.1, source='assumed')])
    out = loss_tree(LossInput(**raw))
    assert out['net_energy_kwh'] == 81
    assert out['total_loss_kwh'] == 19
    raw['ordered_factors'][1]['category'] = 'soiling'
    with pytest.raises(ValueError): loss_tree(LossInput(**raw))
    raw['basis'] = 'NET_PVGIS'
    with pytest.raises(ValidationError): LossInput(**raw)


def test_percentiles_and_seeded_monte_carlo():
    result = energy_percentiles(UncertaintyInput(p50_energy_kwh=1000, independent=True, distribution='NORMAL_ENERGY',
        contributors=[dict(name='resource', standard_deviation_fraction=.1, source='explicit')]))
    assert result['p90_energy_kwh'] == pytest.approx(871.844843, abs=1e-5)
    assert result['p75_energy_kwh'] == pytest.approx(932.551025, abs=1e-5)
    data = MonteCarloInput(base_energy_kwh=100, multiplier_min=.8, multiplier_max=1.2,
                          distribution='UNIFORM_MULTIPLIER', seed=42, samples=1000, source='explicit')
    assert monte_carlo(data) == monte_carlo(data)
    assert 80 <= monte_carlo(data)['p90_energy_kwh'] <= 120


def test_constraint_unknown_hard_soft_and_exact_boundary():
    raw = dict(constraint_id='c', domain='electrical', description='DC voltage', hard_or_soft='HARD',
               severity='ERROR', actual=1000, operator='<', limit=1000, unit='V', source='datasheet')
    assert evaluate_constraints([Constraint(**raw)])['status'] == 'INFEASIBLE'
    assert evaluate_constraints([Constraint(**{**raw, 'actual': None})])['status'] == 'NOT_CHECKED'
    result = evaluate_constraints([Constraint(**{**raw, 'hard_or_soft': 'SOFT'})])
    assert result['status'] == 'FEASIBLE' and result['warnings']


def test_graph_change_impact_transitive_trace_and_cycle_rejection():
    graph = KnowledgeGraph(nodes=[dict(node_id=n, type=t, revision=1) for n, t in
       [('module', 'MODULE'), ('string', 'STRING'), ('yield', 'CALCULATION'), ('finance', 'FINANCIAL_MODEL'), ('source', 'SOURCE')]],
       edges=[dict(source=a, target=b, relation=r) for a, b, r in [('string', 'module', 'DEPENDS_ON'),
          ('yield', 'string', 'DEPENDS_ON'), ('finance', 'yield', 'DEPENDS_ON'), ('module', 'source', 'SOURCED_FROM')]])
    impact = graph.impact(['module'])
    assert impact['direct_dependencies'] == ['string']
    assert impact['stale_results'] == ['finance', 'string', 'yield']
    assert not any(n.stale for n in graph.nodes)
    assert 'source' in graph.trace('finance')
    with pytest.raises(ValidationError): KnowledgeGraph(nodes=graph.nodes, edges=graph.edges + [dict(source='module', target='finance', relation='DEPENDS_ON')])


def test_evidence_conflicts_and_frozen_asbuilt_diff():
    records = [Evidence(evidence_id='a', type='MANUFACTURER_DATASHEET', source='A', source_reference='m1.power', value=500, unit='W'),
               Evidence(evidence_id='b', type='MANUFACTURER_DATASHEET', source='B', source_reference='m1.power', value=550, unit='W')]
    assert evidence_conflicts(records)[0]['status'] == 'UNRESOLVED'
    first = freeze_revision('r1', 1, {'module': {'power_w': 500}})
    second = freeze_revision('r2', 2, {'module': {'power_w': 550}}, 'AS_BUILT')
    assert revision_diff(first, second)[0]['path'] == '/module/power_w'
    with pytest.raises(ValidationError): first.payload_json = '{}'
    assert input_hash({'a': 1, 'b': 2}) == input_hash({'b': 2, 'a': 1})
    with pytest.raises(ValueError): freeze_revision('r3', 3, {'private_key': 'secret'})


def test_pareto_known_front_and_no_arbitrary_tie_break():
    raw = dict(candidates=[dict(candidate_id=i, feasible=True, metrics={'cost': c, 'energy': e})
                          for i, c, e in [('a', 10, 100), ('b', 20, 200), ('c', 30, 90)]],
               objectives=[dict(metric='cost', direction='MIN'), dict(metric='energy', direction='MAX')])
    out = optimize(OptimizationInput(**raw))
    assert out['pareto_candidate_ids'] == ['a', 'b']
    assert out['selected_candidate_id'] is None


def test_finance_golden_discount_timing_irr_payback_lcoe():
    out = pv_finance.financial_model(FinancialInput(capex=1000, annual_opex=0, annual_generation_kwh=100,
        electricity_value_per_kwh=6, currency='USD', revenue_escalation_fraction=0, opex_escalation_fraction=0,
        degradation_fraction=0, discount_rate=.1, project_life_years=2))['result']
    assert out['npv'] == pytest.approx(41.3223140496)
    assert out['irr'] == pytest.approx(.1306623863)
    assert out['simple_payback_years'] == pytest.approx(1 + 400 / 600)
    assert out['discounted_payback_years'] == pytest.approx(1 + (1000 - 600 / 1.1) / (600 / 1.1 ** 2))
    assert out['lcoe_per_kwh'] == pytest.approx(1000 / (100 / 1.1 + 100 / 1.1 ** 2))


def test_original_string_equality_contract_remains_and_absolute_coefficients():
    out = pv_electrical.size_strings(StringSizingInput(module=dict(voc_v=50, vmp_v=40,
        voc_temperature_coefficient=-.1, vmp_temperature_coefficient=-.1,
        coefficient_unit='volt_per_c', reference_temperature_c=25),
        inverter=dict(max_dc_voltage_v=1000, mppt_min_voltage_v=100, mppt_max_voltage_v=1000),
        minimum_cell_temperature_c=25, maximum_cell_temperature_c=25, modules_per_string=20))
    assert next(c for c in out['checks'] if c['category'] == 'maximum_voc')['status'] == 'PASS'
    assert pv_electrical.corrected(50, -.1, 'volt_per_c', 25, -10) == 53.5


def test_geometry_exclusions_containment_golden():
    from shapely.geometry import shape
    boundary = {'type': 'Polygon', 'coordinates': [[[0, 0], [4, 0], [4, 4], [0, 4], [0, 0]]]}
    exclusion = {'type': 'Polygon', 'coordinates': [[[0, 0], [2, 0], [2, 2], [0, 2], [0, 0]]]}
    out = roof.pack_modules(boundary, [exclusion], 'metric', 1, 1, 0, 0, 90, 0, 100)
    assert out['summary']['panel_count'] == 12
    assert all(shape(boundary).covers(shape(f['geometry'])) and shape(exclusion).intersection(shape(f['geometry'])).area == 0 for f in out['features'])


def test_csv_formula_safety_bom_and_typed_foundation_boundaries():
    text = tabular_csv([{'model': '=cmd()', 'source': ' @evil', 'value': 12}])
    assert "'=cmd()" in text and "' @evil" in text
    assert StudyResult(study_id='s1', reason='No solver').status == 'NOT_CHECKED'
    assert StructuralInput().module_weight_kg is None
    with pytest.raises(ValidationError): StudyResult(study_id='s1', status='PASS', reason='pretend')
    with pytest.raises(ValidationError): TwinModel(project_id='p', maturity='VALIDATED', raw_evidence_ids=[], model_version='1')
    with pytest.raises(ValidationError): Topology(components=[], connections=[dict(from_id='a', to_id='b', circuit='DC')])


def test_performance_residuals_preserve_evidence():
    out = performance(PerformanceInput(actual_energy_kwh=[8, 10], expected_energy_kwh=[10, 10],
        absolute_tolerance_kwh=1, source='meter1', installed_dc_kwp=2, poa_irradiation_kwh_m2=10))
    assert out['mae_kwh'] == 1
    assert out['rmse_kwh'] == pytest.approx(2 ** .5)
    assert out['bias_kwh'] == -1
    assert out['performance_ratio'] == .9
    assert out['anomalies'][0]['evidence'] == 'meter1'


def test_loss_boundary_requires_evidence_instead_of_guessing_unknown_category():
    with pytest.raises(ValueError, match='Unknown loss category'):
        resolve_boundary(LossFactor(category='custom_loss', fraction=.03, source='study'))
    explicit = LossFactor(
        category='custom_loss', fraction=.03, source='study',
        boundary='POST_INVERTER_AC',
    )
    assert resolve_boundary(explicit) == 'POST_INVERTER_AC'
    with pytest.raises(ValueError, match='already modeled'):
        resolve_boundary(LossFactor(category='clipping', fraction=.03, source='study'))
