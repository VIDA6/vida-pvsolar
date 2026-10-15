import pytest
from pydantic import ValidationError

from app.platform.production_impact import ProductionImpactRequest
from app.platform.reliability_cost import (
    InterruptionCostContext,
    ReliabilityCostRequest,
)
from app.services.production_impact import evaluate_production_impact
from app.services.reliability_cost import evaluate_reliability_cost


def impact(currency="USD", duration=2.0, deficit=10.0):
    return evaluate_production_impact(
        ProductionImpactRequest(
            study_id="impact.voll",
            carrier="ELECTRICITY",
            energy_deficit_mwh=deficit,
            deficit_duration_hours=duration,
            mapping_method="DOWNTIME_RATE",
            production_rate_units_per_hour=10,
            economic_value_per_unit=100,
            economic_value_basis="CONTRIBUTION_MARGIN",
            currency=currency,
            source="CLIENT PRODUCTION MODEL",
        )
    )


def test_known_voll_times_known_eens_and_event_energy_are_distinct_outputs():
    result = evaluate_reliability_cost(
        ReliabilityCostRequest(
            study_id="voll.eens",
            unserved_energy_mwh=5,
            expected_unserved_energy_mwh=20,
            expected_unserved_energy_basis="ANNUAL",
            context=InterruptionCostContext(
                customer_type="industrial",
                industry="steel",
                interruption_duration_hours=2,
            ),
            user_supplied_voll_per_mwh=2000,
            user_supplied_voll_source="CLIENT VOLL STUDY",
            user_supplied_voll_confidence="HIGH",
            user_supplied_voll_data_quality="VERIFIED",
            currency="USD",
            price_base_year=2026,
        )
    )

    assert result.cost_of_unserved_energy == pytest.approx(10000)
    assert result.event_cost == pytest.approx(10000)
    assert result.duration_specific_loss == pytest.approx(10000)
    assert result.expected_interruption_cost == pytest.approx(40000)
    assert result.expected_interruption_cost_method == "EENS_X_VOLL"
    assert result.annualized_expected_cost == pytest.approx(40000)
    assert result.currency == "USD"
    assert result.price_base_year == 2026
    assert result.confidence == "HIGH"
    assert result.data_quality == "VERIFIED"


def test_probability_times_event_cost_is_explicit_and_not_eens_method():
    result = evaluate_reliability_cost(
        ReliabilityCostRequest(
            study_id="voll.probability",
            unserved_energy_mwh=4,
            interruption_event_probability=0.25,
            interruption_event_probability_basis="ANNUAL",
            context=InterruptionCostContext(
                customer_type="commercial",
                interruption_duration_hours=1,
            ),
            user_supplied_voll_per_mwh=1000,
            user_supplied_voll_source="CLIENT STUDY",
            currency="EUR",
            price_base_year=2025,
        )
    )

    assert result.event_cost == pytest.approx(4000)
    assert result.expected_interruption_cost == pytest.approx(1000)
    assert (
        result.expected_interruption_cost_method
        == "PROBABILITY_X_EVENT_COST"
    )
    assert result.annualized_expected_cost == pytest.approx(1000)


def test_expected_cost_is_not_silently_chosen_when_eens_and_probability_both_exist():
    result = evaluate_reliability_cost(
        ReliabilityCostRequest(
            study_id="voll.ambiguous",
            unserved_energy_mwh=2,
            expected_unserved_energy_mwh=10,
            expected_unserved_energy_basis="ANNUAL",
            interruption_event_probability=0.2,
            interruption_event_probability_basis="ANNUAL",
            context=InterruptionCostContext(customer_type="industrial"),
            user_supplied_voll_per_mwh=1000,
            user_supplied_voll_source="SOURCE",
            currency="USD",
            price_base_year=2026,
        )
    )

    assert result.expected_interruption_cost is None
    assert result.expected_interruption_cost_method == "NONE"
    assert (
        "EXPECTED_COST_METHOD_AMBIGUOUS_EENS_AND_EVENT_PROBABILITY_SUPPLIED"
        in result.warnings
    )


def test_zero_voll_is_allowed_but_explicitly_warned():
    result = evaluate_reliability_cost(
        ReliabilityCostRequest(
            study_id="voll.zero",
            unserved_energy_mwh=5,
            context=InterruptionCostContext(customer_type="industrial"),
            user_supplied_voll_per_mwh=0,
            user_supplied_voll_source="CONTRACTUAL ZERO VALUE",
            currency="USD",
            price_base_year=2026,
        )
    )

    assert result.event_cost == pytest.approx(0)
    assert "ZERO_VOLL_SUPPLIED" in result.warnings


def test_negative_voll_is_rejected_by_schema():
    with pytest.raises(ValidationError):
        ReliabilityCostRequest(
            study_id="voll.negative",
            unserved_energy_mwh=1,
            context=InterruptionCostContext(),
            user_supplied_voll_per_mwh=-1,
            user_supplied_voll_source="BAD",
            currency="USD",
        )


def test_missing_currency_is_rejected():
    with pytest.raises(ValidationError):
        ReliabilityCostRequest(
            study_id="voll.currency",
            unserved_energy_mwh=1,
            context=InterruptionCostContext(),
            user_supplied_voll_per_mwh=1000,
            user_supplied_voll_source="SOURCE",
            currency="",
        )


def test_mixed_production_impact_currency_is_rejected():
    with pytest.raises(
        ValidationError,
        match="currency must match",
    ):
        ReliabilityCostRequest(
            study_id="voll.mixed",
            unserved_energy_mwh=10,
            context=InterruptionCostContext(interruption_duration_hours=2),
            production_impact=impact(currency="USD"),
            currency="EUR",
        )


def test_missing_base_year_unverified_data_and_unknown_sector_are_visible():
    result = evaluate_reliability_cost(
        ReliabilityCostRequest(
            study_id="voll.metadata.gaps",
            unserved_energy_mwh=1,
            context=InterruptionCostContext(),
            user_supplied_voll_per_mwh=500,
            user_supplied_voll_source="UNVERIFIED NOTE",
            currency="USD",
        )
    )

    assert "PRICE_BASE_YEAR_MISSING" in result.warnings
    assert "USER_SUPPLIED_VOLL_DATA_UNVERIFIED" in result.warnings
    assert "CUSTOMER_SECTOR_CONTEXT_UNKNOWN" in result.warnings
    assert result.data_quality == "UNVERIFIED"
    assert result.confidence == "UNKNOWN"


def test_duration_mismatch_between_context_and_production_impact_is_rejected():
    with pytest.raises(
        ValidationError,
        match="duration context must match",
    ):
        ReliabilityCostRequest(
            study_id="voll.duration",
            unserved_energy_mwh=10,
            context=InterruptionCostContext(interruption_duration_hours=3),
            production_impact=impact(duration=2),
            currency="USD",
        )


def test_production_impact_event_value_remains_event_specific_without_permission():
    result = evaluate_reliability_cost(
        ReliabilityCostRequest(
            study_id="voll.event.only",
            unserved_energy_mwh=10,
            expected_unserved_energy_mwh=50,
            expected_unserved_energy_basis="ANNUAL",
            context=InterruptionCostContext(
                customer_type="industrial",
                interruption_duration_hours=2,
            ),
            production_impact=impact(duration=2, deficit=10),
            currency="USD",
            price_base_year=2026,
        )
    )

    assert result.status == "PRODUCTION_IMPACT_DERIVED"
    assert result.event_cost == pytest.approx(2000)
    assert result.duration_specific_loss == pytest.approx(2000)
    assert result.effective_voll_per_mwh == pytest.approx(200)
    assert result.expected_interruption_cost is None
    assert result.annualized_expected_cost is None
    assert (
        "EXPECTED_INTERRUPTION_COST_NOT_EXTRAPOLATED_WITHOUT_EXPLICIT_PERMISSION"
        in result.warnings
    )


def test_production_impact_probability_expected_cost_does_not_require_eens_extrapolation():
    result = evaluate_reliability_cost(
        ReliabilityCostRequest(
            study_id="voll.event.prob",
            unserved_energy_mwh=10,
            interruption_event_probability=0.5,
            interruption_event_probability_basis="ANNUAL",
            context=InterruptionCostContext(
                customer_type="industrial",
                interruption_duration_hours=2,
            ),
            production_impact=impact(duration=2, deficit=10),
            currency="USD",
            price_base_year=2026,
        )
    )

    assert result.event_cost == pytest.approx(2000)
    assert result.expected_interruption_cost == pytest.approx(1000)
    assert (
        result.expected_interruption_cost_method
        == "PROBABILITY_X_EVENT_COST"
    )
    assert result.annualized_expected_cost == pytest.approx(1000)


def test_data_method_gap_explicitly_refuses_to_fabricate_value():
    result = evaluate_reliability_cost(
        ReliabilityCostRequest(
            study_id="voll.gap",
            unserved_energy_mwh=10,
            expected_unserved_energy_mwh=20,
            expected_unserved_energy_basis="ANNUAL",
            context=InterruptionCostContext(
                customer_type="industrial",
                industry="unknown",
            ),
            currency="USD",
            price_base_year=2026,
        )
    )

    assert result.status == "DATA_METHOD_GAP"
    assert result.event_cost is None
    assert result.cost_of_unserved_energy is None
    assert result.expected_interruption_cost is None
    assert result.annualized_expected_cost is None
    assert (
        "NO_CREDIBLE_INTERRUPTION_COST_METHOD_OR_VALUE_SUPPLIED"
        in result.warnings
    )
    assert any(
        "does not create a universal" in item
        for item in result.limitations
    )
