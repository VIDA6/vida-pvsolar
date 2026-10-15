from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.adapters.oemof_solph import (
    build_oemof_solph_planning_payload,
    oemof_solph_dependency_available,
    run_oemof_solph_planning,
)
from app.platform.planning import (
    CapacityExpansionRequest,
    PlanningCandidateAsset,
    PlanningDemandSeries,
    PlanningExistingAsset,
    PlanningPolicyConstraint,
    PlanningTransfer,
)


def demand(region='A'):
    start = datetime(2030, 1, 1, tzinfo=timezone.utc)
    return PlanningDemandSeries(
        demand_id=f'demand.{region}',
        region=region,
        carrier='ELECTRICITY',
        timestamps=[start, start + timedelta(hours=1)],
        demand_mw=[100, 120],
    )


def request():
    return CapacityExpansionRequest(
        study_id='plan',
        scenario_id='base',
        currency='USD',
        discount_rate=0.08,
        planning_start_year=2030,
        planning_end_year=2040,
        existing_assets=[
            PlanningExistingAsset(
                asset_id='existing.gas',
                technology='CCGT',
                carrier='ELECTRICITY',
                region='A',
                capacity_mw=80,
                efficiency=0.55,
                variable_opex_per_mwh=5,
                fixed_opex_per_mw_year=10000,
                retirement_year=2038,
                source='TEST FIXTURE',
            )
        ],
        candidate_assets=[
            PlanningCandidateAsset(
                candidate_id='new.pv',
                technology='SOLAR_PV',
                carrier='ELECTRICITY',
                region='A',
                maximum_new_capacity_mw=200,
                capex_per_mw=700000,
                fixed_opex_per_mw_year=10000,
                availability_fraction=0.25,
                lifetime_years=25,
                construction_time_years=1,
                source='TEST FIXTURE',
            ),
            PlanningCandidateAsset(
                candidate_id='new.bess',
                technology='LFP',
                carrier='ELECTRICITY',
                region='A',
                maximum_new_capacity_mw=100,
                maximum_new_energy_capacity_mwh=400,
                capex_per_mw=200000,
                capex_per_mwh=150000,
                lifetime_years=15,
                construction_time_years=1,
                source='TEST FIXTURE',
            ),
        ],
        demand=[demand()],
        transfers=[
            PlanningTransfer(
                transfer_id='A-B',
                carrier='ELECTRICITY',
                from_region='A',
                to_region='B',
                existing_capacity_mw=20,
                maximum_new_capacity_mw=50,
                capex_per_mw=100000,
                lifetime_years=30,
            )
        ],
        policy_constraints=[
            PlanningPolicyConstraint(
                constraint_id='renewable',
                metric='MIN_RENEWABLE_SHARE',
                lower_bound=0.4,
                unit='fraction',
                source='TEST POLICY',
            )
        ],
        input_source='TEST FIXTURE',
    )


def test_planning_schema_preserves_assets_storage_transfer_policy_and_economics():
    payload = build_oemof_solph_planning_payload(request())

    assert payload.executable is True
    assert payload.source_license == 'MIT'
    assert {'region': 'A', 'carrier': 'ELECTRICITY', 'balanced': True} in payload.buses
    assert payload.existing_assets[0]['nominal_capacity_mw'] == pytest.approx(80)

    bess = next(x for x in payload.investments if x['candidate_id'] == 'new.bess')
    assert bess['maximum_new_capacity_mw'] == pytest.approx(100)
    assert bess['maximum_new_energy_capacity_mwh'] == pytest.approx(400)
    assert bess['capex_per_mwh'] == pytest.approx(150000)

    assert payload.transfers[0]['from_region'] == 'A'
    assert payload.transfers[0]['to_region'] == 'B'
    assert payload.policy_constraints[0]['metric'] == 'MIN_RENEWABLE_SHARE'
    assert payload.economics['discount_rate'] == pytest.approx(0.08)


def test_planning_demand_requires_common_chronology():
    start = datetime(2030, 1, 1, tzinfo=timezone.utc)
    shifted = PlanningDemandSeries(
        demand_id='d2',
        region='B',
        carrier='ELECTRICITY',
        timestamps=[start + timedelta(hours=1), start + timedelta(hours=2)],
        demand_mw=[1, 2],
    )
    base = request()
    with pytest.raises(ValidationError, match='share one chronology'):
        CapacityExpansionRequest(
            **{
                **base.model_dump(exclude={'demand'}),
                'demand': [demand(), shifted],
            }
        )


def test_planning_transfer_rejects_self_loop():
    with pytest.raises(ValidationError, match='distinct regions'):
        PlanningTransfer(
            transfer_id='bad',
            carrier='ELECTRICITY',
            from_region='A',
            to_region='A',
            existing_capacity_mw=1,
        )


def test_planning_policy_requires_explicit_bound():
    with pytest.raises(ValidationError, match='requires a lower or upper bound'):
        PlanningPolicyConstraint(
            constraint_id='bad',
            metric='CUSTOM',
            unit='-',
            source='fixture',
        )


def test_oemof_solph_runtime_dependency_boundary_and_scope_are_explicit():
    if not oemof_solph_dependency_available():
        with pytest.raises(RuntimeError, match='DEPENDENCY_UNAVAILABLE'):
            run_oemof_solph_planning(request())
    else:
        result = run_oemof_solph_planning(request())
        assert result.status == 'OUT_OF_SCOPE'
        assert result.warnings == ['MULTI_YEAR_RUNTIME_NOT_VALIDATED']
