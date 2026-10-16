import pytest
from pydantic import ValidationError

from app.platform.exergy import (
    ExergoeconomicComponentBasis,
    ExergoeconomicFoundationRequest,
    ExergyReferenceEnvironment,
)
from app.services.exergy import assess_exergoeconomic_foundation


def env():
    return ExergyReferenceEnvironment(
        ambient_temperature_k=298.15,
        ambient_pressure_pa=101325,
        fluid="Water",
        property_backend="CoolProp 8.0.0",
        source="REFERENCE ENVIRONMENT",
    )


def component(**updates):
    values = dict(
        component_id="c1",
        fuel_exergy_kw=100,
        product_exergy_kw=60,
        capital_cost_rate_per_hour=20,
        om_cost_rate_per_hour=5,
        supplied_fuel_exergy_cost_per_gj=12,
        source="CLIENT COST BASIS",
    )
    values.update(updates)
    return ExergoeconomicComponentBasis(**values)


def test_complete_exergoeconomic_basis_is_ready_but_still_foundation_only():
    result = assess_exergoeconomic_foundation(
        ExergoeconomicFoundationRequest(
            study_id="exergoecon.ready",
            currency="USD",
            price_base_year=2026,
            reference_environment=env(),
            methodology_source="VALIDATED COST-BALANCE METHOD TO BE IMPLEMENTED",
            components=[component()],
            source="TEST",
        )
    )

    assert result.status == "FOUNDATION_ONLY"
    assert result.ready_for_future_cost_balance is True
    assert result.blockers == []
    assert "product_exergy_unit_cost" in result.required_future_outputs
    assert any(
        "no exergoeconomic cost balance is solved" in x.lower()
        for x in result.limitations
    )


def test_missing_cost_basis_is_reported_as_blockers_not_invented():
    result = assess_exergoeconomic_foundation(
        ExergoeconomicFoundationRequest(
            study_id="exergoecon.missing",
            currency="USD",
            reference_environment=env(),
            components=[
                component(
                    capital_cost_rate_per_hour=None,
                    om_cost_rate_per_hour=None,
                    supplied_fuel_exergy_cost_per_gj=None,
                )
            ],
            source="TEST",
        )
    )

    assert result.ready_for_future_cost_balance is False
    assert "PRICE_BASE_YEAR_REQUIRED" in result.blockers
    assert "COST_BALANCE_METHODOLOGY_SOURCE_REQUIRED" in result.blockers
    assert "CAPITAL_COST_RATE_REQUIRED:c1" in result.blockers
    assert "OM_COST_RATE_REQUIRED:c1" in result.blockers
    assert "FUEL_EXERGY_COST_BASIS_REQUIRED:c1" in result.blockers


def test_duplicate_component_ids_are_rejected():
    with pytest.raises(ValidationError, match="Duplicate exergoeconomic"):
        ExergoeconomicFoundationRequest(
            study_id="exergoecon.dup",
            currency="USD",
            price_base_year=2026,
            reference_environment=env(),
            methodology_source="METHOD",
            components=[component(), component()],
            source="TEST",
        )


def test_no_vendor_or_equipment_cost_is_created_by_foundation():
    result = assess_exergoeconomic_foundation(
        ExergoeconomicFoundationRequest(
            study_id="exergoecon.noinvent",
            currency="USD",
            price_base_year=2026,
            reference_environment=env(),
            methodology_source="METHOD",
            components=[component()],
            source="TEST",
        )
    )

    joined = " ".join(result.limitations).lower()
    assert "vendor price" in joined
    assert "cost correlation" in joined
