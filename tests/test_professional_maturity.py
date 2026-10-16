from datetime import date, datetime, timezone
import math
import pytest
from pydantic import ValidationError

from app.platform.professional import (
    AuthorityRecord, DesignBasis, revise_design_basis, RequirementRecord, compliance_summary,
    InterfaceRecord, TechnicalQuery, NCRRecord, TechnicalDecision, InspectionTestItem,
    MonitoringPoint, SCADAArchitecture, MeterBoundary, MeterHierarchy, CybersecurityRequirement,
    UncertaintyContributor, EnergyUncertaintyBudget, probabilistic_energy_exceedance,
    PerformanceState, performance_state_labels, ProjectActivity, ProjectControls, progress_summary,
    LifecycleReplacement, LifecycleCostInput, lifecycle_cost, FailureModeRecord,
    ConfigurationItem, ConfigurationLink, configuration_impact, BaselineRecord,
    BenchmarkMetric, portfolio_benchmark, independent_numeric_verification,
    verify_energy_aggregation, verify_cashflow_identity, CalculationValidation, ModelValidationRegistry,
    EnergyReconciliationInput, reconcile_energy, ReleaseReadinessInput, release_readiness,
    MissingInformation, HoldPoint,
)
from app.platform.foundations import StudyRequest, StudyResult


def test_authority_matrix_does_not_promote_assumption_to_detailed():
    with pytest.raises(ValidationError):
        AuthorityRecord(output_id='roof.check', description='roof adequacy', basis='ASSUMED', maturity='DETAILED')
    row = AuthorityRecord(output_id='string.voc', description='cold string Voc', basis='CALCULATED',
                          method='temperature_voltage_v1', maturity='PRELIMINARY')
    assert row.basis == 'CALCULATED'


def test_design_basis_freeze_requires_controlled_revision():
    basis = DesignBasis(basis_id='db1', revision=2, state='APPROVED_FOR_ANALYSIS', project_classes=['PV_BESS'],
                        lifecycle_stage='BASIC_ENGINEERING', approved_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
                        objectives=['self consumption'])
    change = revise_design_basis(basis, {'objectives': ['self consumption', 'backup']}, evidence_id='decision.1')
    assert change['new_basis']['revision'] == 3
    assert change['new_basis']['state'] == 'REVISED'
    assert change['impact_analysis_required'] is True


def test_requirements_compliance_never_inferred_without_evidence():
    with pytest.raises(ValidationError):
        RequirementRecord(requirement_id='r1', source='utility', requirement='PF >= 0.95', discipline='GRID',
                          status='COMPLIANT')
    rows = [
        RequirementRecord(requirement_id='r1', source='utility', requirement='PF', discipline='GRID', priority='CRITICAL'),
        RequirementRecord(requirement_id='r2', source='client', requirement='labeling', discipline='CONSTRUCTION',
                          status='COMPLIANT', evidence_ids=['inspection.1']),
    ]
    result = compliance_summary(rows)
    assert result['release_blocked'] is True
    assert result['critical_blockers'] == ['r1']


def test_project_controls_validate_dependencies_and_do_not_claim_cpm():
    controls = ProjectControls(activities=[
        ProjectActivity(activity_id='eng', wbs_code='1', name='Engineering', progress_fraction=1),
        ProjectActivity(activity_id='proc', wbs_code='2', name='Procurement', predecessor_ids=['eng'], progress_fraction=.5),
    ])
    summary = progress_summary(controls)
    assert math.isclose(summary['mean_progress_fraction'], .75)
    assert 'no CPM' in summary['limitations'][0]
    with pytest.raises(ValidationError):
        ProjectControls(activities=[
            ProjectActivity(activity_id='a', wbs_code='1', name='A', predecessor_ids=['b']),
            ProjectActivity(activity_id='b', wbs_code='2', name='B', predecessor_ids=['a']),
        ])


def test_monitoring_register_requires_oem_evidence_and_scada_is_not_live_driver():
    with pytest.raises(ValidationError):
        MonitoringPoint(point_id='p1', asset_id='inv1', tag='P', measurement='active_power', unit='kW',
                        protocol='MODBUS_TCP', address_or_register='40001', sampling_interval_seconds=10)
    point = MonitoringPoint(point_id='p1', asset_id='inv1', tag='P', measurement='active_power', unit='kW',
                            protocol='MODBUS_TCP', address_or_register='40001', sampling_interval_seconds=10,
                            manufacturer_map_evidence_id='oem.map.1')
    arch = SCADAArchitecture(architecture_id='scada1', asset_chain=['INVERTER', 'DATA_LOGGER', 'GATEWAY', 'SCADA'],
                             points=[point], timezone='UTC')
    assert arch.live_protocol_driver is False


def test_meter_hierarchy_rejects_cycles():
    meters = [MeterBoundary(boundary_id='plant', quantity='PLANT_AC', source='meter', quality='MEASURED'),
              MeterBoundary(boundary_id='grid', quantity='GRID_EXPORT', source='meter', quality='MEASURED')]
    MeterHierarchy(meters=meters, parent_by_child={'plant': 'grid'})
    with pytest.raises(ValidationError):
        MeterHierarchy(meters=meters, parent_by_child={'plant': 'grid', 'grid': 'plant'})


def test_cybersecurity_verified_status_requires_evidence():
    with pytest.raises(ValidationError):
        CybersecurityRequirement(requirement_id='cy1', domain='CREDENTIALS', requirement='unique credentials', status='VERIFIED')


def test_correlated_uncertainty_produces_defensible_exceedance_order():
    contributors = [
        UncertaintyContributor(contributor_id='resource', category='SOLAR_RESOURCE', standard_deviation_fraction=.04,
                               distribution='NORMAL', source='assessment'),
        UncertaintyContributor(contributor_id='model', category='MODULE_MODEL', standard_deviation_fraction=.02,
                               distribution='NORMAL', source='validation'),
    ]
    budget = EnergyUncertaintyBudget(expected_energy_kwh=1000, contributors=contributors,
                                     correlation_matrix=[[1, .25], [.25, 1]])
    result = probabilistic_energy_exceedance(budget)
    assert result['p90_energy_kwh'] < result['p75_energy_kwh'] < result['p50_energy_kwh']
    assert result['p50_energy_kwh'] == pytest.approx(1000)
    with pytest.raises(ValidationError):
        EnergyUncertaintyBudget(expected_energy_kwh=1000, contributors=contributors)


def test_uncertainty_rejects_non_psd_correlation():
    contributors = [UncertaintyContributor(contributor_id=f'c{i}', category='OTHER', standard_deviation_fraction=.01,
                                           distribution='NORMAL', source='s') for i in range(3)]
    with pytest.raises(ValidationError):
        EnergyUncertaintyBudget(expected_energy_kwh=1000, contributors=contributors,
                                correlation_matrix=[[1, 1, 1], [1, 1, -1], [1, -1, 1]])


def test_guarantee_prediction_measured_labels_are_not_interchanged():
    out = performance_state_labels(PerformanceState(simulated_energy_kwh=100, expected_energy_kwh=95,
                                                     contract_guaranteed_energy_kwh=90, measured_energy_kwh=92))
    assert out == {'SIMULATED_ENERGY': 100, 'EXPECTED_ENERGY': 95, 'CONTRACT_GUARANTEE': 90, 'MEASURED_ENERGY': 92}


def test_lifecycle_cost_uses_only_supplied_costs_and_timing():
    data = LifecycleCostInput(currency='USD', project_life_years=3, discount_rate=.1, initial_capex=100,
                              annual_opex=10, replacements=[LifecycleReplacement(year=2, cost=20, description='inv', source='quote')],
                              decommissioning_cost=5, salvage_value=2, source='estimate')
    result = lifecycle_cost(data)
    assert result['undiscounted_tco'] == pytest.approx(153)
    assert result['discounted_lifecycle_cost'] < 153
    with pytest.raises(ValueError):
        lifecycle_cost(data.model_copy(update={'replacements': [LifecycleReplacement(year=4, cost=20, description='x', source='q')]}))


def test_failure_rate_requires_source():
    with pytest.raises(ValidationError):
        FailureModeRecord(failure_mode_id='fm1', asset_id='inv1', failure_mode='trip', effect='loss', criticality='HIGH',
                          failure_rate_per_year=.2)


def test_configuration_management_transitive_staleness():
    items = [ConfigurationItem(item_id=x, item_type=t, revision='1', content_hash=x*8) for x, t in [
        ('data', 'DATASHEET'), ('calc', 'CALCULATION'), ('bom', 'BOM'), ('report', 'REPORT')]]
    links = [ConfigurationLink(upstream_id='data', downstream_id='calc'),
             ConfigurationLink(upstream_id='calc', downstream_id='bom'),
             ConfigurationLink(upstream_id='bom', downstream_id='report')]
    impact = configuration_impact(items, links, ['data'])
    assert impact['stale_downstream_ids'] == ['bom', 'calc', 'report']


def test_baselines_are_explicit_and_timezone_aware():
    BaselineRecord(baseline_id='asbuilt1', type='AS_BUILT', revision=1,
                   effective_at=datetime(2026, 1, 1, tzinfo=timezone.utc), source_item_ids=['drawing.1'])
    with pytest.raises(ValidationError):
        BaselineRecord(baseline_id='bad', type='OPERATIONAL', revision=1,
                       effective_at=datetime(2026, 1, 1), source_item_ids=['meter.1'])


def test_portfolio_benchmark_uses_only_registered_real_metrics():
    result = portfolio_benchmark([
        BenchmarkMetric(project_id='p1', metric='KWH_PER_KWP', value=1500, unit='kWh/kWp', quality='VERIFIED', period='2025', source='package'),
        BenchmarkMetric(project_id='p2', metric='KWH_PER_KWP', value=1600, unit='kWh/kWp', quality='MEASURED', period='2025', source='meter'),
    ])
    assert result['metrics']['KWH_PER_KWP']['median'] == 1550
    assert result['metrics']['KWH_PER_KWP']['project_count'] == 2


def test_independent_verification_blocks_failed_critical_check():
    good = independent_numeric_verification('x', 10, 10.001, .01)
    bad = independent_numeric_verification('y', 10, 11, .01)
    assert good.status == 'VERIFIED'
    assert bad.status == 'VERIFICATION_FAILED'
    readiness = release_readiness(ReleaseReadinessInput(verifications=[good, bad]))
    assert readiness['status'] == 'BLOCKED'
    assert 'verification:verify:y' in readiness['blockers']


def test_independent_energy_and_cashflow_identities():
    assert verify_energy_aggregation([1, 2, 3], 6).status == 'VERIFIED'
    assert verify_cashflow_identity([-100, 60, 50], 10).status == 'VERIFIED'


def test_model_validation_registry_exposes_unvalidated_critical_methods():
    registry = ModelValidationRegistry(records=[CalculationValidation(
        calculation_id='solar', discipline='PV', method='m', implementation='app.x', reference='ref',
        validation_case='golden', expected_result='1', tolerance='1e-6', test_id='t1',
        validation_status='VALIDATED', version='1')])
    assert registry.critical_unvalidated(['solar', 'finance']) == ['finance']


def test_energy_reconciliation_preserves_missing_boundary_as_not_checked():
    partial = reconcile_energy(EnergyReconciliationInput(plant_ac_kwh=10, source_ids=['m1']))
    assert partial['status'] == 'NOT_CHECKED'
    complete = reconcile_energy(EnergyReconciliationInput(plant_ac_kwh=10, grid_import_kwh=2, grid_export_kwh=3,
                                                            load_kwh=8, bess_charge_kwh=2, bess_discharge_kwh=1,
                                                            source_ids=['m1', 'm2']))
    assert complete['residual_kwh'] == pytest.approx(0)


def test_release_readiness_blocks_open_critical_workflows():
    data = ReleaseReadinessInput(
        requirements=[RequirementRecord(requirement_id='r', source='client', requirement='x', discipline='PV', priority='CRITICAL')],
        interfaces=[InterfaceRecord(interface_id='i', system_a='PV', system_b='GRID', required_information='PCC',
                                    due_stage='DETAILED_ENGINEERING', critical=True)],
        queries=[TechnicalQuery(query_id='q', question='?', discipline='GRID', originator='eng', reason='missing',
                                raised_at=datetime(2026, 1, 1, tzinfo=timezone.utc), critical=True)],
        missing_information=[MissingInformation(item_id='m', description='SLD', discipline='ELECTRICAL', severity='CRITICAL')],
        hold_points=[HoldPoint(hold_id='h', stage='DETAILED_ENGINEERING', description='IFC review', release_criteria=['approval'])],
    )
    out = release_readiness(data)
    assert out['status'] == 'BLOCKED'
    assert len(out['blockers']) == 5


def test_ncr_concession_is_external_approval_boundary():
    with pytest.raises(ValidationError):
        NCRRecord(ncr_id='n1', requirement='torque', observed_condition='low', location_or_asset='array',
                  evidence_ids=['photo'], severity='HIGH', disposition='USE_AS_IS_PENDING_APPROVAL', status='CLOSED')


def test_technical_decision_selected_option_must_exist():
    with pytest.raises(ValidationError):
        TechnicalDecision(decision_id='d1', problem='layout', alternatives=['A', 'B'], selected_alternative='C',
                          engineering_basis='x', evidence_ids=['e'], decided_at=datetime(2026, 1, 1, tzinfo=timezone.utc), revision=1)


def test_inspection_model_has_real_hold_witness_review_semantics():
    item = InspectionTestItem(item_id='itp1', phase='ITP', activity='torque', acceptance_criteria='per approved method',
                              point_type='HOLD')
    assert item.status == 'NOT_STARTED'


def test_grid_study_domains_are_architecture_only_without_solver():
    for domain in ['POWER_FLOW', 'VOLTAGE_RISE', 'SHORT_CIRCUIT', 'PROTECTION', 'HARMONICS',
                   'REACTIVE_POWER', 'POWER_FACTOR', 'GRID_CODE_COMPLIANCE']:
        req = StudyRequest(study_id=f's-{domain.lower()}', domain=domain)
        result = StudyResult(study_id=req.study_id, reason='Validated external solver not configured')
        assert result.status == 'NOT_CHECKED'

from app.platform.professional import (
    DeliverableRecord, DeliverableSchedule, deliverable_schedule_summary, QualityControlPlan,
    ConstructionQARecord, transition_baseline, ProjectKPIRecord, kpi_dataset,
    ModelVersionRecord, ModelMigrationRecord, AssetCriticalityRecord, RAMBoundary,
    SecurityZone, AccessRole, OTCybersecurityArchitecture, StringVoltageBoundaryInput,
    verify_string_voltage_boundary,
)


def test_deliverable_schedule_dependency_graph_and_issue_evidence():
    schedule = DeliverableSchedule(deliverables=[
        DeliverableRecord(deliverable_id='db', discipline='PV', title='Design basis', revision='1',
                          status='ISSUED', actual_issue_date=date(2026, 1, 1), evidence_ids=['doc.db.1']),
        DeliverableRecord(deliverable_id='sld', discipline='ELECTRICAL', title='SLD', revision='A',
                          predecessor_ids=['db']),
    ])
    out = deliverable_schedule_summary(schedule)
    assert out['dependency_edges'] == 1
    assert out['open_deliverables'] == ['sld']
    with pytest.raises(ValidationError):
        DeliverableRecord(deliverable_id='bad', discipline='PV', title='x', revision='1', status='ISSUED')


def test_quality_control_plan_blocks_open_hold_and_evidenceless_pass():
    plan = QualityControlPlan(plan_id='qcp1', revision=1, items=[
        InspectionTestItem(item_id='h1', phase='ITP', activity='foundation release',
                           acceptance_criteria='approved survey', point_type='HOLD'),
        InspectionTestItem(item_id='w1', phase='INSTALLATION', activity='torque',
                           acceptance_criteria='per approved method', point_type='WITNESS',
                           required_evidence=['torque-sheet'], status='PASS'),
    ])
    assert plan.release_blockers() == ['h1', 'w1']


def test_construction_qa_requires_evidence_for_conclusion():
    with pytest.raises(ValidationError):
        ConstructionQARecord(record_id='qa1', check_type='BOLT_TORQUE', asset_or_location='row1',
                             acceptance_criteria='approved torque', status='PASS')
    ok = ConstructionQARecord(record_id='qa2', check_type='GROUNDING', asset_or_location='array',
                              acceptance_criteria='approved test', measured_or_observed='pass',
                              status='PASS', evidence_ids=['test.1'], as_built_item_id='asbuilt.grounding')
    assert ok.status == 'PASS'


def test_controlled_baseline_transition_separates_design_asbuilt_commissioning_operation():
    design = BaselineRecord(baseline_id='d', type='DESIGN', revision=1,
                            effective_at=datetime(2026, 1, 1, tzinfo=timezone.utc), source_item_ids=['calc'])
    asbuilt = BaselineRecord(baseline_id='a', type='AS_BUILT', revision=1,
                             effective_at=datetime(2026, 2, 1, tzinfo=timezone.utc), source_item_ids=['drawing'])
    assert transition_baseline(design, asbuilt, transition_evidence_id='handover.1')['to_type'] == 'AS_BUILT'
    operational = BaselineRecord(baseline_id='o', type='OPERATIONAL', revision=1,
                                  effective_at=datetime(2026, 3, 1, tzinfo=timezone.utc), source_item_ids=['meter'])
    with pytest.raises(ValueError):
        transition_baseline(design, operational, transition_evidence_id='bad')


def test_kpi_dataset_never_invents_benchmark_or_accepts_untraced_measured_value():
    with pytest.raises(ValidationError):
        ProjectKPIRecord(project_id='p1', kpi_id='k1', name='availability', value=.99, unit='fraction',
                         period='2026', quality='MEASURED', source='SCADA')
    record = ProjectKPIRecord(project_id='p1', kpi_id='k1', name='availability', value=.99, unit='fraction',
                              period='2026', quality='MEASURED', source='SCADA', evidence_ids=['meter.1'])
    out = kpi_dataset([record])
    assert out['project_ids'] == ['p1']
    assert 'no management score' in out['limitations'][0]


def test_model_migration_safety_requires_validation_evidence():
    ModelVersionRecord(model_id='yield', version='2', implementation='app.platform.yield_engine',
                       schema_version='1', content_hash='a'*64, validation_record_ids=['val.yield'])
    with pytest.raises(ValidationError):
        ModelMigrationRecord(migration_id='m1', model_id='yield', from_version='1', to_version='2',
                             migration_method='explicit field map', reversible=True, status='VALIDATED')
    ok = ModelMigrationRecord(migration_id='m2', model_id='yield', from_version='1', to_version='2',
                              migration_method='explicit field map', reversible=True,
                              validation_evidence_ids=['golden.1'], status='VALIDATED')
    assert ok.status == 'VALIDATED'


def test_ram_boundary_does_not_infer_failure_rates_or_availability():
    fm = FailureModeRecord(failure_mode_id='fm', asset_id='inv1', failure_mode='trip', effect='loss',
                           criticality='HIGH')
    crit = AssetCriticalityRecord(asset_id='inv1', production_consequence='HIGH',
                                  overall_criticality='HIGH', basis='single inverter block')
    ram = RAMBoundary(boundary_id='ram1', included_asset_ids=['inv1'], failure_modes=[fm],
                      criticality_records=[crit])
    out = ram.readiness()
    assert out['status'] == 'FOUNDATION_READY'
    assert 'No probabilistic RAM solver' in out['limitations'][0]


def test_ot_cybersecurity_architecture_contains_references_not_secrets():
    arch = OTCybersecurityArchitecture(
        architecture_id='cyber1',
        zones=[SecurityZone(zone_id='ot', zone_type='OT_CONTROL', allowed_peer_zone_ids=['dmz'], purpose='plant control'),
               SecurityZone(zone_id='dmz', zone_type='DMZ', allowed_peer_zone_ids=['ot', 'it'], purpose='broker'),
               SecurityZone(zone_id='it', zone_type='IT', allowed_peer_zone_ids=['dmz'], purpose='enterprise')],
        roles=[AccessRole(role_id='operator', permissions=['read', 'ack'], credential_policy_id='policy.unique')],
        requirements=[CybersecurityRequirement(requirement_id='r1', domain='CREDENTIALS', requirement='unique credentials')],
    )
    assert arch.secrets_embedded is False
    with pytest.raises(ValidationError):
        OTCybersecurityArchitecture(architecture_id='bad',
            zones=[SecurityZone(zone_id='ot', zone_type='OT_CONTROL', allowed_peer_zone_ids=['ghost'], purpose='x')])


def test_independent_string_voltage_checker_does_not_call_primary_path():
    data = StringVoltageBoundaryInput(voc_v=50, voc_temperature_coefficient=-0.3,
                                      coefficient_unit='percent_per_c', reference_temperature_c=25,
                                      minimum_cell_temperature_c=-10, maximum_cell_temperature_c=70,
                                      modules_per_string=20, inverter_max_dc_voltage_v=1200)
    expected_cold = 50 * (1 + (-0.3 / 100) * (-10 - 25)) * 20
    verified = verify_string_voltage_boundary(data, expected_cold)
    assert verified.status == 'VERIFIED'
    warning = verify_string_voltage_boundary(data.model_copy(update={'modules_per_string': 22}), expected_cold * 22 / 20)
    assert warning.status == 'VERIFICATION_WARNING'

from app.platform.professional import EngineeringAuthorityMatrix, DesignResponsibilityMatrix, ContractScopeMatrix, ResponsibilityRecord, ScopeBoundary


def test_authority_responsibility_and_scope_matrices_are_unique_and_queryable():
    am = EngineeringAuthorityMatrix(records=[
        AuthorityRecord(output_id='roof', description='roof adequacy', basis='NOT_CHECKED'),
        AuthorityRecord(output_id='voc', description='string voc', basis='CALCULATED', method='independent', maturity='PRELIMINARY'),
    ])
    assert am.not_checked_outputs() == ['roof']
    rm = DesignResponsibilityMatrix(records=[ResponsibilityRecord(
        deliverable_id='grid-study', discipline='GRID', calculation_owner='grid engineer', input_owner='utility',
        review_requirement='independent review', external_approval_required=True)])
    assert rm.external_approval_deliverables() == ['grid-study']
    sm = ContractScopeMatrix(records=[
        ScopeBoundary(item_id='meter', description='revenue meter', scope='UTILITY'),
        ScopeBoundary(item_id='pv', description='PV array', scope='EPC')])
    assert sm.by_scope()['UTILITY'] == ['meter']
    with pytest.raises(ValidationError):
        ContractScopeMatrix(records=[ScopeBoundary(item_id='x', description='a', scope='EPC'),
                                     ScopeBoundary(item_id='x', description='b', scope='OWNER')])
