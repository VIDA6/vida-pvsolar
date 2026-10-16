"""Authoritative bounded Design Compiler.

This module orchestrates deterministic services.  Engineering equations live in
service/core modules; the compiler only validates design space, calls them,
propagates results, builds lineage and assembles the canonical package.
"""
from __future__ import annotations

import itertools
import math

from ..engineering_models import InverterCompatibilityInput, YieldInput
from ..services import pv_electrical, pv_yield, pv_finance, roof
from .models import DesignRequirements
from .constraints import Constraint, evaluate_constraints
from .evidence import input_hash, evidence_conflicts
from .graph import Node, Edge, KnowledgeGraph
from .optimization import OptimizationInput, CandidateMetric, Objective, optimize
from .package import assemble, UNVERIFIED_DOMAINS
from .simulation import simulate
from .solar_physics import simulate_pv_profile
from .yield_engine import simulation_yield, physics_yield


def _stage(stage: str, status: str, reason_code: str | None = None, reason: str | None = None, **details) -> dict:
    out = {'stage': stage, 'status': status}
    if reason_code is not None:
        out['reason_code'] = reason_code
    if reason is not None:
        out['reason'] = reason
    if details:
        out['details'] = details
    return out


def _summary_physics(result: dict | None) -> dict | None:
    if result is None:
        return None
    return {k: v for k, v in result.items() if k != 'rows'}


def compile_design(req: DesignRequirements) -> dict:
    digest = input_hash(req)
    conflicts = evidence_conflicts(req.evidence)
    if conflicts:
        return {
            'project_id': req.project_id, 'revision': req.revision, 'input_hash': digest,
            'status': 'BLOCKED', 'candidate_count': 0, 'design_space_count': 0,
            'valid_candidates': [], 'incomplete_candidates': [], 'rejected_candidates': [],
            'selected_candidate_id': None, 'optimization': None, 'blockers': conflicts,
            'stages': [_stage('INPUT_VALIDATION', 'BLOCKED', 'EVIDENCE_CONFLICT', 'Conflicting evidence must be resolved before compilation')],
            'engineering_package': None,
        }

    modules = [m for m in req.modules if req.module_lock is None or m.component_id == req.module_lock]
    inverters = [v for v in req.inverters if req.inverter_lock is None or v.component_id == req.inverter_lock]
    combinations = len(modules) * len(inverters) * len(req.modules_per_string_options) * len(req.strings_per_mppt_options)
    space = itertools.product(modules, inverters, sorted(set(req.modules_per_string_options)), req.strings_per_mppt_options)
    candidates: list[dict] = []
    rejected: list[dict] = []
    calculations: list[dict] = []
    nodes = [Node(node_id='requirements', type='PROJECT', revision=req.revision, input_hash=digest)]
    edges: list[Edge] = []
    for evidence in req.evidence:
        nodes.append(Node(node_id=f'evidence:{evidence.evidence_id}', type='SOURCE', revision=evidence.revision))
        edges.append(Edge(source='requirements', target=f'evidence:{evidence.evidence_id}', relation='SOURCED_FROM'))

    layout_cache: dict[tuple, dict] = {}
    considered = 0
    for m, v, n, assignment in itertools.islice(space, req.max_candidates):
        considered += 1
        cid = 'candidate:' + input_hash({'module': m.model_dump(mode='json'), 'inverter': v.model_dump(mode='json'),
                                         'modules_per_string': n, 'strings_per_mppt': assignment})[:16]
        if any(c['candidate_id'] == cid for c in candidates + rejected):
            continue
        count = n * sum(assignment)
        electrical = pv_electrical.inverter_compatibility(InverterCompatibilityInput(
            module=m.electrical, inverter=v.electrical,
            minimum_cell_temperature_c=req.minimum_cell_temperature_c,
            maximum_cell_temperature_c=req.maximum_cell_temperature_c,
            modules_per_string=n, strings_per_mppt=assignment,
            dc_ac_ratio_min=req.dc_ac_ratio_min, dc_ac_ratio_max=req.dc_ac_ratio_max,
        ))
        result = electrical['result']
        power = result['pv_dc_nominal_power_kw']
        specifications = [
            ('cold_voc', result['string_max_voc_v'], '<', v.electrical.max_dc_voltage_v, 'V'),
            ('hot_vmp', result['string_operating_voltage_min_v'], '>=', v.electrical.mppt_min_voltage_v, 'V'),
            ('cold_vmp', result['string_operating_voltage_max_v'], '<=', v.electrical.mppt_max_voltage_v, 'V'),
            ('startup_voltage', result['string_operating_voltage_min_v'], '>=', v.startup_voltage_v, 'V'),
            ('capacity_limit', power, '<=', req.max_dc_kwp, 'kW'),
        ]
        constraints = [
            Constraint(constraint_id=f'{cid}:{name}', domain='electrical', description=name,
                       hard_or_soft='HARD', severity='ERROR', actual=actual, operator=op, limit=limit,
                       unit=unit, source='caller-supplied component/project specification',
                       affected_component=v.component_id,
                       applicable=name != 'capacity_limit' or req.max_dc_kwp is not None,
                       correction_categories=['string configuration', 'component selection', 'project requirement'])
            for name, actual, op, limit, unit in specifications
        ]
        for check in electrical['checks']:
            if check['category'] in {'maximum_voc', 'mppt_minimum_voltage', 'mppt_maximum_voltage'}:
                continue
            constraints.append(Constraint(
                constraint_id=f'{cid}:{check["category"]}', domain='electrical', description=check['reason'],
                hard_or_soft='SOFT' if check['category'] in {'dc_ac_ratio', 'mppt_input_utilization', 'coefficient_sign'} else 'HARD',
                severity='ERROR', actual=None if check['status'] == 'NOT_CHECKED' else 0 if check['status'] in {'FAIL', 'WARNING'} else 1,
                operator='==', limit=1, unit='predicate', source=check['source'], affected_component=v.component_id,
            ))
        constraints.append(Constraint(constraint_id=f'{cid}:nameplate_power', domain='electrical',
                                      description='Module power available', hard_or_soft='HARD', severity='ERROR',
                                      actual=power, operator='>', limit=0, unit='kW', source=m.component_id))
        if req.solar_physics is not None:
            physics_inputs_known = all(x is not None for x in (
                m.electrical.power_w, m.noct_c, m.power_temperature_coefficient_fraction_per_c,
                v.electrical.ac_nominal_power_kw, v.efficiency,
            ))
            constraints.append(Constraint(constraint_id=f'{cid}:solar_physics_inputs', domain='solar_physics',
                                          description='Local solar-physics component inputs available',
                                          hard_or_soft='HARD', severity='ERROR',
                                          actual=1 if physics_inputs_known else None, operator='==', limit=1,
                                          unit='predicate', source='component catalog evidence',
                                          affected_component=f'{m.component_id}/{v.component_id}'))
        evaluated = evaluate_constraints(constraints)
        if evaluated['blockers']:
            rejected.append({'candidate_id': cid, 'blockers': evaluated['blockers'], 'pruned_before_simulation': True})
            continue

        candidate_status = evaluated['status']
        layout = None
        layout_issue = None
        if req.layout is not None:
            if m.width_m is None or m.height_m is None:
                layout_issue = {'status': 'NOT_CHECKED', 'reason': 'Module dimensions required for requested layout'}
                candidate_status = 'NOT_CHECKED'
            elif count > 5000:
                layout_issue = {'status': 'NOT_CHECKED', 'reason': 'Layout candidate exceeds bounded 5000-panel compiler limit'}
                candidate_status = 'NOT_CHECKED'
            else:
                layout_key = (m.width_m, m.height_m, count)
                if layout_key not in layout_cache:
                    l = req.layout
                    layout_cache[layout_key] = roof.pack_modules(
                        l.boundary, l.exclusions, l.crs, m.width_m, m.height_m,
                        l.gap_x_m, l.gap_y_m, l.footprint_rotation_deg, l.setback_m, max(1, count),
                    )
                layout = layout_cache[layout_key]
                if layout['summary']['panel_count'] < count:
                    rejected.append({'candidate_id': cid, 'blockers': [{
                        'status': 'VIOLATED', 'reason': 'Geometry cannot contain required modules',
                        'actual': layout['summary']['panel_count'], 'limit': count, 'unit': 'modules',
                    }], 'pruned_before_simulation': True})
                    continue

        yield_out = finance_out = simulation_out = physics_out = None
        physics_issue = None
        if req.solar_physics is not None and candidate_status != 'NOT_CHECKED':
            try:
                physics_out = simulate_pv_profile(req.solar_physics, m, v, count, n, req.loss_factors)
                yield_out = physics_yield(physics_out)
            except ValueError as exc:
                physics_issue = {'status': 'NOT_CHECKED', 'reason': str(exc)}
                candidate_status = 'NOT_CHECKED'
        elif power is not None and req.specific_yield_kwh_per_kwp is not None:
            yield_out = pv_yield.estimate_yield(YieldInput(
                installed_dc_kwp=power,
                annual_specific_yield_kwh_per_kwp=req.specific_yield_kwh_per_kwp,
            ))

        if req.simulation is not None and candidate_status != 'NOT_CHECKED':
            if power is None or v.electrical.ac_nominal_power_kw is None:
                candidate_status = 'NOT_CHECKED'
                physics_issue = {'status': 'NOT_CHECKED', 'reason': 'Simulation requires known candidate DC and AC capacity'}
            else:
                if physics_out is not None:
                    sim_input = req.simulation.model_copy(update={
                        'pv_ac_kw': [row['net_ac_power_kw'] for row in physics_out['rows']],
                    })
                    simulation_out = simulate(sim_input)
                    simulation_out['pv_profile_provenance'] = {
                        'method': physics_out['method'], 'source': physics_out['source'],
                        'input_hash': input_hash(req.solar_physics),
                    }
                else:
                    scale = power / req.simulation_reference_dc_kwp
                    scaled = [min(x * scale, v.electrical.ac_nominal_power_kw) for x in req.simulation.pv_ac_kw]
                    simulation_out = simulate(req.simulation.model_copy(update={'pv_ac_kw': scaled}))
                    simulation_out['profile_scaling'] = {
                        'reference_dc_kwp': req.simulation_reference_dc_kwp,
                        'candidate_dc_kwp': power,
                        'method': 'Explicit linear scaling of supplied net AC profile, capped at supplied inverter AC rating',
                        'additional_clipping_kwh': math.fsum(
                            max(0, x * scale - v.electrical.ac_nominal_power_kw) * req.simulation.timestep_hours
                            for x in req.simulation.pv_ac_kw
                        ),
                    }
                simulation_rows = simulation_out.pop('rows')
                simulation_out['row_count'] = len(simulation_rows)
                if req.simulation.time_basis == 'CALENDAR_YEAR':
                    yield_out = simulation_yield(power, simulation_out)

        if req.finance is not None and yield_out is not None:
            finance_out = pv_finance.financial_model(req.finance.model_copy(update={
                'annual_generation_kwh': yield_out['result']['annual_energy_kwh'],
            }))

        self_consumption = None
        if simulation_out and simulation_out['annual']['pv_kwh'] > 0:
            annual = simulation_out['annual']
            self_consumption = (annual['pv_kwh'] - annual['grid_export_kwh'] - annual['curtailment_kwh']) / annual['pv_kwh']
        metrics = {
            'dc_capacity_kwp': power,
            'ac_capacity_kw': v.electrical.ac_nominal_power_kw,
            'dc_ac_ratio': result['dc_ac_ratio'],
            'module_count': count,
            'inverter_count': 1,
            'annual_generation_kwh': yield_out['result']['annual_energy_kwh'] if yield_out else None,
            'specific_yield_kwh_per_kwp': yield_out['result']['specific_yield_kwh_per_kwp'] if yield_out else None,
            'performance_ratio': yield_out['result'].get('performance_ratio') if yield_out else None,
            'npv': finance_out['result']['npv'] if finance_out else None,
            'irr': finance_out['result']['irr'] if finance_out else None,
            'lcoe_per_kwh': finance_out['result']['lcoe_per_kwh'] if finance_out else None,
            'currency': req.finance.currency if finance_out else None,
            'capex': req.finance.capex if finance_out else None,
            'target_capacity_error_kwp': abs(power - req.target_dc_kwp) if power is not None and req.target_dc_kwp is not None else None,
            'unserved_energy_kwh': simulation_out['reliability']['unserved_energy_kwh'] if simulation_out else None,
            'lpsp_energy_fraction': simulation_out['reliability']['lpsp_energy_fraction'] if simulation_out else None,
            'self_consumption_ratio': self_consumption,
        }
        qa = [
            {'category': c['constraint_id'],
             'status': 'FAIL' if c['status'] == 'VIOLATED' and c['hard_or_soft'] == 'HARD' else
                       'WARNING' if c['status'] == 'VIOLATED' else
                       'NOT_CHECKED' if c['status'] == 'NOT_EVALUATED' else 'PASS',
             'reason': c['reason']}
            for c in evaluated['constraints']
        ]
        if layout_issue:
            qa.append({'category': 'layout', **layout_issue})
        if physics_issue:
            qa.append({'category': 'solar_physics', **physics_issue})
        qa += [{'category': domain, 'status': 'NOT_CHECKED', 'reason': 'No qualified study/approval evidence supplied'} for domain in UNVERIFIED_DOMAINS]
        qa += [
            {'category': 'yield', 'status': yield_out['status'] if yield_out else 'NOT_CHECKED'},
            {'category': 'finance', 'status': finance_out['status'] if finance_out else 'NOT_CHECKED'},
            {'category': 'simulation', 'status': 'PASS' if simulation_out else 'NOT_CHECKED'},
        ]

        components = [
            {'instance_id': 'modules', 'kind': 'MODULE', 'catalog_id': m.component_id, 'catalog_revision': m.revision, 'quantity': count},
            {'instance_id': 'inverter', 'kind': 'INVERTER', 'catalog_id': v.component_id, 'catalog_revision': v.revision,
             'quantity': 1, 'power_kw': v.electrical.ac_nominal_power_kw},
        ]
        connections = []
        schedule = []
        for mppt_index, strings in enumerate(assignment, start=1):
            for string_index in range(1, strings + 1):
                sid = f'mppt{mppt_index}.string{string_index}'
                components.append({'instance_id': sid, 'kind': 'STRING', 'quantity': 1})
                connections.append({'from_id': sid, 'to_id': 'inverter', 'circuit': 'DC'})
                schedule.append({
                    'array': 'array1', 'inverter': 'inverter', 'mppt': mppt_index, 'string': sid,
                    'module_count': n, 'voc_cold_v': result['string_max_voc_v'],
                    'vmp_hot_v': result['string_operating_voltage_min_v'],
                    'operating_current_a': m.electrical.imp_a, 'status': candidate_status,
                })
        candidate = {
            'candidate_id': cid,
            'module': m.model_dump(mode='json'),
            'inverter': v.model_dump(mode='json'),
            'strings_per_mppt': assignment,
            'metrics': metrics,
            'constraint_status': candidate_status,
            'constraints': evaluated,
            'electrical': electrical,
            'layout': layout,
            'solar_physics': _summary_physics(physics_out),
            'yield': yield_out,
            'finance': finance_out,
            'simulation': simulation_out,
            'qa': qa,
            'string_schedule': schedule,
            'topology': {'components': components, 'connections': connections},
        }
        candidates.append(candidate)

        base_nodes = [('module', 'MODULE'), ('inverter', 'INVERTER'), ('electrical', 'CALCULATION'),
                      ('layout', 'CALCULATION'), ('yield', 'CALCULATION'), ('simulation', 'SIMULATION'),
                      ('finance', 'FINANCIAL_MODEL'), ('qa', 'QA_CHECK')]
        if physics_out:
            base_nodes += [('resource', 'RESOURCE_DATASET'), ('poa', 'CALCULATION'), ('dc', 'CALCULATION'), ('ac', 'CALCULATION')]
        for suffix, kind in base_nodes:
            nodes.append(Node(node_id=f'{cid}:{suffix}', type=kind, revision=req.revision))
        for suffix in ('module', 'inverter'):
            spec = m if suffix == 'module' else v
            for eid in spec.evidence_ids:
                edges.append(Edge(source=f'{cid}:{suffix}', target=f'evidence:{eid}', relation='SOURCED_FROM'))
        base_dependencies = [
            ('electrical', 'module'), ('electrical', 'inverter'), ('layout', 'module'),
            ('simulation', 'electrical'), ('simulation', 'layout'),
            ('yield', 'electrical'), ('yield', 'layout'), ('finance', 'yield'), ('qa', 'finance'),
        ]
        if physics_out:
            base_dependencies += [('poa', 'resource'), ('dc', 'poa'), ('dc', 'module'), ('ac', 'dc'), ('ac', 'inverter'),
                                  ('yield', 'ac'), ('simulation', 'ac')]
        for downstream, upstream in base_dependencies:
            edges.append(Edge(source=f'{cid}:{downstream}', target=f'{cid}:{upstream}', relation='DEPENDS_ON'))
        if simulation_out:
            edges.append(Edge(source=f'{cid}:yield', target=f'{cid}:simulation', relation='DEPENDS_ON'))
        for suffix in ('electrical', 'layout', 'resource', 'poa', 'dc', 'ac', 'yield', 'simulation', 'finance', 'qa'):
            if any(n.node_id == f'{cid}:{suffix}' for n in nodes):
                edges.append(Edge(source=f'{cid}:{suffix}', target='requirements', relation='DEPENDS_ON'))

        calc_pairs = [('electrical', electrical), ('solar_physics', _summary_physics(physics_out)),
                      ('yield', yield_out), ('finance', finance_out), ('simulation', simulation_out)]
        defaults = {'electrical': 'temperature_voltage_mppt_v1', 'yield': 'yield_adapter_v1',
                    'finance': 'end_year_unlevered_cashflow_v1', 'solar_physics': 'noaa_isotropic_noct_linear_pv_v1'}
        engine_ids = {
            'electrical': 'vida.electrical',
            'solar_physics': 'vida.solar_physics',
            'yield': 'vida.yield',
            'finance': 'vida.finance',
            'simulation': 'vida.simulation',
        }
        for name, calculation in calc_pairs:
            if calculation is None:
                continue
            calculations.append({
                'calculation_id': f'{cid}:{name}', 'domain': name,
                'engine_id': engine_ids[name],
                'method': calculation.get('method', defaults.get(name)),
                'method_version': calculation.get('method_version', '1.0'),
                'input_hash': digest,
                'input_references': ['requirements', f'{cid}:module', f'{cid}:inverter'],
                'result': calculation.get('result', calculation),
                'status': calculation.get('status', 'PASS'),
                'normalized_inputs': calculation.get('normalized_inputs'),
                'equations': calculation.get('equations', []),
                'assumptions': calculation.get('assumptions', []),
                'checks': calculation.get('checks', []),
                'warnings': calculation.get('warnings', []),
                'limitations': calculation.get('limitations', []),
            })

    objective_map = {
        'TARGET_CAPACITY': ('target_capacity_error_kwp', 'MIN'),
        'MAXIMIZE_NPV': ('npv', 'MAX'),
        'MINIMIZE_LCOE': ('lcoe_per_kwh', 'MIN'),
        'MINIMIZE_CAPEX': ('capex', 'MIN'),
        'MAXIMIZE_SELF_CONSUMPTION': ('self_consumption_ratio', 'MAX'),
        'MAXIMIZE_RELIABILITY': ('lpsp_energy_fraction', 'MIN'),
        'MINIMIZE_UNSERVED_ENERGY': ('unserved_energy_kwh', 'MIN'),
    }
    optimization = None
    if candidates and req.intent in objective_map:
        metric, direction = objective_map[req.intent]
        opt_candidates = []
        for c in candidates:
            value = c['metrics'].get(metric)
            opt_candidates.append(CandidateMetric(candidate_id=c['candidate_id'],
                                                  feasible=c['constraint_status'] == 'FEASIBLE' and value is not None,
                                                  metrics={metric: value} if value is not None else {}))
        optimization = optimize(OptimizationInput(candidates=opt_candidates, objectives=[Objective(metric=metric, direction=direction)]))

    selected_id = optimization['selected_candidate_id'] if optimization else None
    selected = next((c for c in candidates if c['candidate_id'] == selected_id), None)
    if selected is None and optimization is None and len(candidates) == 1 and candidates[0]['constraint_status'] == 'FEASIBLE':
        selected = candidates[0]
    blockers = []
    if not candidates:
        blockers.append({'reason_code': 'NO_SURVIVING_CANDIDATE', 'reason': 'No candidate survived hard constraints/layout'})
    if combinations > req.max_candidates:
        blockers.append({'reason_code': 'DESIGN_SPACE_TRUNCATED', 'reason': 'Design space truncated; optimum not established',
                         'combinations': combinations, 'limit': req.max_candidates})
    if candidates and selected is None:
        blockers.append({'reason_code': 'NO_UNIQUE_SELECTION', 'reason': 'No unique feasible selection; objective metric may be missing, constraints incomplete, or candidates tied'})

    graph = KnowledgeGraph(nodes=nodes, edges=edges)
    package = assemble(req, selected, candidates, rejected, graph, calculations, blockers)
    any_feasible = any(c['constraint_status'] == 'FEASIBLE' for c in candidates)
    any_layout = any(c.get('layout') for c in candidates)
    any_physics = any(c.get('solar_physics') for c in candidates)
    any_sim = any(c.get('simulation') for c in candidates)
    any_yield = any(c.get('yield') for c in candidates)
    any_finance = any(c.get('finance') for c in candidates)
    any_bess = req.simulation is not None and req.simulation.battery is not None
    any_qa_fail = selected is not None and any(q.get('status') == 'FAIL' for q in selected['qa'])
    any_qa_unknown = selected is not None and any(q.get('status') == 'NOT_CHECKED' for q in selected['qa'])

    stages = [
        _stage('INPUT_VALIDATION', 'SUCCESS'),
        _stage('SITE_GEOMETRY', 'SUCCESS' if req.layout is not None and any_layout else 'PARTIAL' if req.layout is not None else 'SKIPPED',
               None if req.layout is not None and any_layout else 'LAYOUT_INCOMPLETE' if req.layout is not None else 'NOT_APPLICABLE',
               None if req.layout is not None and any_layout else 'Requested layout could not be fully evaluated' if req.layout is not None else 'No layout/site geometry requested'),
        _stage('SOLAR_RESOURCE', 'SUCCESS' if req.solar_physics is not None and any_physics else
               'PARTIAL' if req.specific_yield_kwh_per_kwp is not None or (req.simulation is not None and req.solar_physics is None) else 'SKIPPED',
               None if req.solar_physics is not None and any_physics else
               'NET_YIELD_OR_AC_PROFILE_BASIS' if req.specific_yield_kwh_per_kwp is not None or req.simulation is not None else 'MISSING_RESOURCE',
               None if req.solar_physics is not None and any_physics else
               'Resource represented by net yield/AC profile rather than local weather physics' if req.specific_yield_kwh_per_kwp is not None or req.simulation is not None else 'No resource/yield basis supplied'),
        _stage('DESIGN_SPACE', 'PARTIAL' if combinations > req.max_candidates else 'SUCCESS',
               'BOUNDED_TRUNCATION' if combinations > req.max_candidates else None,
               'Configured candidate bound truncated the Cartesian space' if combinations > req.max_candidates else None,
               total_combinations=combinations, evaluated=min(combinations, req.max_candidates)),
        _stage('CANDIDATE_GENERATION', 'PARTIAL' if combinations > req.max_candidates else 'SUCCESS',
               'BOUNDED_TRUNCATION' if combinations > req.max_candidates else None,
               'Candidate generation stopped at max_candidates' if combinations > req.max_candidates else None),
        _stage('LAYOUT', 'SUCCESS' if req.layout is not None and any_layout else 'PARTIAL' if req.layout is not None else 'SKIPPED',
               None if req.layout is not None and any_layout else 'MISSING_GEOMETRY_INPUT' if req.layout is not None else 'NOT_APPLICABLE',
               None if req.layout is not None and any_layout else 'Layout requested but not fully calculable' if req.layout is not None else 'No layout requested'),
        _stage('PV_SIZING', 'SUCCESS' if considered else 'BLOCKED', None if considered else 'EMPTY_DESIGN_SPACE', None if considered else 'No candidate combinations available'),
        _stage('STRING_DESIGN', 'SUCCESS' if candidates or rejected else 'BLOCKED', None if candidates or rejected else 'NO_ELECTRICAL_RESULT', None if candidates or rejected else 'No string design evaluated'),
        _stage('MPPT_ASSIGNMENT', 'SUCCESS' if candidates or rejected else 'BLOCKED', None if candidates or rejected else 'NO_MPPT_RESULT', None if candidates or rejected else 'No MPPT assignment evaluated'),
        _stage('INVERTER_COMPATIBILITY', 'SUCCESS' if any_feasible else 'PARTIAL' if candidates else 'BLOCKED',
               None if any_feasible else 'INCOMPLETE_OR_INFEASIBLE' if candidates else 'NO_COMPATIBLE_CANDIDATE',
               None if any_feasible else 'No fully feasible electrical candidate' if candidates else 'All candidates rejected'),
        _stage('ELECTRICAL_DESIGN', 'SUCCESS' if any_feasible else 'PARTIAL' if candidates else 'BLOCKED',
               None if any_feasible else 'INCOMPLETE_HARD_CHECKS' if candidates else 'HARD_CONSTRAINT_FAILURE',
               None if any_feasible else 'Electrical checks remain incomplete' if candidates else 'No candidate passed hard electrical constraints'),
        _stage('BESS_DESIGN', 'SUCCESS' if any_bess and any_sim else 'PARTIAL' if any_bess else 'SKIPPED',
               None if any_bess and any_sim else 'BESS_NOT_SIMULATED' if any_bess else 'NOT_APPLICABLE',
               None if any_bess and any_sim else 'BESS present but simulation unavailable' if any_bess else 'No BESS requested'),
        _stage('SIMULATION', 'SUCCESS' if any_sim else 'SKIPPED', None if any_sim else 'MISSING_LOAD_OR_SIMULATION_INPUT', None if any_sim else 'No dispatch simulation requested/completed'),
        _stage('YIELD', 'SUCCESS' if any_yield else 'SKIPPED', None if any_yield else 'MISSING_YIELD_BASIS', None if any_yield else 'No complete yield basis available'),
        _stage('RELIABILITY', 'SUCCESS' if any_sim else 'SKIPPED', None if any_sim else 'SIMULATION_REQUIRED', None if any_sim else 'Reliability metrics require dispatch simulation'),
        _stage('FINANCE', 'SUCCESS' if any_finance else 'SKIPPED', None if any_finance else 'MISSING_FINANCIAL_OR_YIELD_INPUT', None if any_finance else 'No finance result available'),
        _stage('OPTIMIZATION', 'SUCCESS' if optimization is not None else 'SKIPPED', None if optimization is not None else 'NO_RANKING_OBJECTIVE', None if optimization is not None else 'No explicit rankable objective/result metric required'),
        _stage('QA', 'BLOCKED' if any_qa_fail else 'PARTIAL' if any_qa_unknown or selected is None else 'SUCCESS',
               'QA_FAIL' if any_qa_fail else 'NOT_CHECKED_DOMAINS' if any_qa_unknown else 'NO_SELECTED_DESIGN' if selected is None else None,
               'Selected design contains failed QA checks' if any_qa_fail else 'Professional/unsupported domains remain NOT_CHECKED' if any_qa_unknown else 'No selected design to aggregate' if selected is None else None),
        _stage('ENGINEERING_PACKAGE', 'BLOCKED' if package.status == 'BLOCKED' else 'PARTIAL' if package.status == 'PARTIAL' else 'SUCCESS',
               'PACKAGE_BLOCKED' if package.status == 'BLOCKED' else 'PACKAGE_LIMITATIONS' if package.status == 'PARTIAL' else None,
               'Canonical package reflects unresolved blockers/NOT_CHECKED domains' if package.status != 'SUCCESS' else None),
        _stage('REPORTING', 'SUCCESS' if package is not None else 'BLOCKED', None if package is not None else 'NO_PACKAGE',
               None if package is not None else 'Reporting requires canonical EngineeringPackage'),
    ]

    return {
        'project_id': req.project_id,
        'revision': req.revision,
        'input_hash': digest,
        'status': package.status,
        'input_completeness': {
            'electrical_complete_candidates': sum(c['constraint_status'] == 'FEASIBLE' for c in candidates),
            'not_checked_domains': UNVERIFIED_DOMAINS,
        },
        'candidate_count': considered,
        'design_space_count': combinations,
        'valid_candidates': [c for c in candidates if c['constraint_status'] == 'FEASIBLE'],
        'incomplete_candidates': [c for c in candidates if c['constraint_status'] != 'FEASIBLE'],
        'rejected_candidates': rejected,
        'selected_candidate_id': selected['candidate_id'] if selected else None,
        'optimization': optimization,
        'blockers': blockers,
        'stages': stages,
        'engineering_package': package.model_dump(mode='json'),
    }
