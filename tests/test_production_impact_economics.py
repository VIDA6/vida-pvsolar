import pytest
from pydantic import ValidationError

from app.platform.production_impact import (
    ImpactAvoidanceFinanceRequest,
    ProductionImpactRequest,
)
from app.platform.professional import LifecycleReplacement
from app.services.production_impact import (
    evaluate_impact_avoidance_economics,
    evaluate_production_impact,
)


def downtime_request(**updates):
    values = dict(
        study_id="factory.event",
        carrier="ELECTRICITY",
        energy_deficit_mwh=10,
        deficit_duration_hours=2,
        mapping_method="DOWNTIME_RATE",
        production_rate_units_per_hour=100,
        affected_production_fraction=0.5,
        additional_shutdown_hours=1,
        restart_time_hours=1,
        economic_value_per_unit=20,
        economic_value_basis="CONTRIBUTION_MARGIN",
        scrap_units=10,
        scrap_cost_per_unit=5,
        restart_cost=200,
        additional_downtime_cost_per_hour=0,
        currency="USD",
        source="TEST FIXTURE",
    )
    values.update(updates)
    return ProductionImpactRequest(**values)


def test_downtime_rate_maps_deficit_to_lost_production_and_economic_loss():
    result = evaluate_production_impact(downtime_request())

    # 2 h outage + 1 h shutdown + 1 h restart = 4 h.
    # 100 units/h * 50% affected = 200 lost units.
    assert result.total_downtime_hours == pytest.approx(4)
    assert result.lost_production_units == pytest.approx(200)
    assert result.production_loss_value == pytest.approx(4000)
    assert result.scrap_loss_value == pytest.approx(50)
    assert result.restart_cost == pytest.approx(200)
    assert result.total_economic_loss == pytest.approx(4250)
    assert result.cost_per_deficit_mwh == pytest.approx(425)


def test_energy_intensity_mapping_uses_deficit_energy_and_explicit_transition_rate():
    result = evaluate_production_impact(
        ProductionImpactRequest(
            study_id="factory.energy",
            carrier="ELECTRICITY",
            energy_deficit_mwh=20,
            deficit_duration_hours=1,
            mapping_method="ENERGY_INTENSITY",
            energy_intensity_mwh_per_unit=0.1,
            production_rate_units_per_hour=50,
            affected_production_fraction=1,
            additional_shutdown_hours=1,
            restart_time_hours=1,
            economic_value_per_unit=10,
            economic_value_basis="CONTRIBUTION_MARGIN",
            currency="USD",
            source="TEST FIXTURE",
        )
    )

    # Energy deficit: 20 / 0.1 = 200 units.
    # Transition: 2 h * 50 units/h = 100 more units.
    assert result.lost_production_units == pytest.approx(300)
    assert result.production_loss_value == pytest.approx(3000)


def test_energy_intensity_does_not_invent_transition_production_loss():
    result = evaluate_production_impact(
        ProductionImpactRequest(
            study_id="factory.energy.unknown",
            carrier="ELECTRICITY",
            energy_deficit_mwh=20,
            deficit_duration_hours=1,
            mapping_method="ENERGY_INTENSITY",
            energy_intensity_mwh_per_unit=0.1,
            additional_shutdown_hours=2,
            economic_value_per_unit=10,
            economic_value_basis="CONTRIBUTION_MARGIN",
            currency="USD",
            source="TEST FIXTURE",
        )
    )

    assert result.lost_production_units == pytest.approx(200)
    assert "TRANSITION_PRODUCTION_LOSS_NOT_QUANTIFIED" in result.warnings


def test_mapping_method_requires_its_own_input():
    with pytest.raises(ValidationError, match="production_rate_units_per_hour"):
        ProductionImpactRequest(
            study_id="bad",
            carrier="ELECTRICITY",
            energy_deficit_mwh=1,
            deficit_duration_hours=1,
            mapping_method="DOWNTIME_RATE",
            economic_value_per_unit=1,
            economic_value_basis="CONTRIBUTION_MARGIN",
            currency="USD",
            source="fixture",
        )


def test_additional_downtime_cost_is_explicit_and_warned_for_overlap():
    result = evaluate_production_impact(
        downtime_request(additional_downtime_cost_per_hour=100)
    )
    assert result.additional_downtime_cost == pytest.approx(400)
    assert result.total_economic_loss == pytest.approx(4650)
    assert (
        "ADDITIONAL_DOWNTIME_COST_MAY_OVERLAP_PRODUCTION_LOSS_VALUE"
        in result.warnings
    )


def test_avoided_loss_finance_reconciles_to_existing_lifecycle_cost_engine():
    event = evaluate_production_impact(
        downtime_request(
            energy_deficit_mwh=10,
            deficit_duration_hours=1,
            additional_shutdown_hours=0,
            restart_time_hours=0,
            production_rate_units_per_hour=100,
            affected_production_fraction=1,
            economic_value_per_unit=100,
            scrap_units=0,
            restart_cost=0,
        )
    )
    assert event.total_economic_loss == pytest.approx(10000)

    result = evaluate_impact_avoidance_economics(
        ImpactAvoidanceFinanceRequest(
            study_id="avoidance",
            event_impact=event,
            annual_event_frequency=2,
            intervention_capex=30000,
            intervention_annual_opex=1000,
            residual_economic_loss_fraction=0.25,
            annual_escalation_fraction=0,
            discount_rate=0,
            project_life_years=5,
            residual_energy_deficit_fraction=0.5,
            residual_downtime_fraction=0.5,
            source="TEST FIXTURE",
        )
    )

    # Baseline = 20k/year * 5 = 100k.
    # Intervention = 30k capex + (5k residual + 1k opex)*5 = 60k.
    # Incremental NPV = 40k.
    assert result.baseline_annual_impact_loss == pytest.approx(20000)
    assert result.residual_annual_impact_loss == pytest.approx(5000)
    assert result.annual_avoided_impact_loss == pytest.approx(15000)
    assert result.baseline_discounted_lifecycle_cost == pytest.approx(100000)
    assert result.intervention_discounted_lifecycle_cost == pytest.approx(60000)
    assert result.incremental_npv == pytest.approx(40000)
    assert result.incremental_cashflows == pytest.approx(
        [-30000, 14000, 14000, 14000, 14000, 14000]
    )
    assert result.irr is not None
    assert result.simple_payback_years == pytest.approx(30 / 14, rel=1e-6)

    # Energy/downtime effectiveness is independent from economic residual.
    assert result.annual_avoided_deficit_mwh == pytest.approx(10)
    assert result.annual_avoided_downtime_hours == pytest.approx(1)


def test_cost_per_avoided_metrics_use_project_cost_not_residual_loss_cost():
    event = evaluate_production_impact(downtime_request())
    result = evaluate_impact_avoidance_economics(
        ImpactAvoidanceFinanceRequest(
            study_id="metrics",
            event_impact=event,
            annual_event_frequency=1,
            intervention_capex=10000,
            intervention_annual_opex=1000,
            residual_economic_loss_fraction=0,
            annual_escalation_fraction=0,
            discount_rate=0,
            project_life_years=2,
            residual_energy_deficit_fraction=0,
            residual_downtime_fraction=0,
            source="TEST FIXTURE",
        )
    )

    # Project lifecycle cost = 10k + 1k + 1k = 12k.
    # Avoided deficit = 10 MWh/year for two years = 20 MWh discounted at 0%.
    assert result.intervention_project_discounted_lifecycle_cost == pytest.approx(12000)
    assert result.cost_per_avoided_deficit_mwh == pytest.approx(600)
    # 4 h/year * 2 years = 8 h.
    assert result.cost_per_avoided_downtime_hour == pytest.approx(1500)


def test_replacement_cost_is_shared_with_existing_lifecycle_economics():
    event = evaluate_production_impact(downtime_request())
    result = evaluate_impact_avoidance_economics(
        ImpactAvoidanceFinanceRequest(
            study_id="replacement",
            event_impact=event,
            annual_event_frequency=2,
            intervention_capex=1000,
            intervention_annual_opex=0,
            residual_economic_loss_fraction=0,
            annual_escalation_fraction=0,
            discount_rate=0,
            project_life_years=3,
            replacements=[
                LifecycleReplacement(
                    year=2,
                    cost=500,
                    description="replacement",
                    source="TEST FIXTURE",
                )
            ],
            source="TEST FIXTURE",
        )
    )
    assert result.incremental_cashflows[2] == pytest.approx(
        result.annual_avoided_impact_loss - 500
    )


def test_gross_product_value_is_allowed_but_warned_as_potential_overstatement():
    event = evaluate_production_impact(
        downtime_request(economic_value_basis="GROSS_PRODUCT_VALUE")
    )
    result = evaluate_impact_avoidance_economics(
        ImpactAvoidanceFinanceRequest(
            study_id="gross",
            event_impact=event,
            annual_event_frequency=1,
            intervention_capex=1000,
            intervention_annual_opex=0,
            residual_economic_loss_fraction=0.5,
            project_life_years=2,
            source="TEST FIXTURE",
        )
    )
    assert (
        "GROSS_PRODUCT_VALUE_MAY_OVERSTATE_INCREMENTAL_ECONOMIC_LOSS"
        in result.warnings
    )
