import pytest
from pydantic import ValidationError

from app.platform.robust_optimization import (
    FiniteScenarioRiskRequest,
    OptimizationScenario,
    ScenarioDecisionOutcome,
)
from app.services.robust_optimization import evaluate_finite_scenario_risk


def scenarios(with_probabilities=True):
    return [
        OptimizationScenario(
            scenario_id="normal",
            parameter_values={"demand": 1.0},
            probability=0.8 if with_probabilities else None,
            source="TEST",
        ),
        OptimizationScenario(
            scenario_id="stress",
            parameter_values={"demand": 1.2},
            probability=0.2 if with_probabilities else None,
            source="TEST",
        ),
    ]


def outcomes():
    return [
        ScenarioDecisionOutcome(
            decision_id="A",
            scenario_id="normal",
            objective_cost=100,
            source="DOMAIN MODEL",
        ),
        ScenarioDecisionOutcome(
            decision_id="A",
            scenario_id="stress",
            objective_cost=500,
            source="DOMAIN MODEL",
        ),
        ScenarioDecisionOutcome(
            decision_id="B",
            scenario_id="normal",
            objective_cost=200,
            source="DOMAIN MODEL",
        ),
        ScenarioDecisionOutcome(
            decision_id="B",
            scenario_id="stress",
            objective_cost=300,
            source="DOMAIN MODEL",
        ),
    ]


def test_expected_value_selects_lowest_probability_weighted_cost():
    result = evaluate_finite_scenario_risk(
        FiniteScenarioRiskRequest(
            study_id="risk.ev",
            risk_measure="EXPECTED_VALUE",
            scenarios=scenarios(),
            outcomes=outcomes(),
            source="TEST",
        )
    )

    metrics = {x.decision_id: x for x in result.decision_metrics}
    assert metrics["A"].expected_cost == pytest.approx(180)
    assert metrics["B"].expected_cost == pytest.approx(220)
    assert result.selected_decision_id == "A"
    assert result.selected_risk_value == pytest.approx(180)


def test_worst_case_selects_minimax_decision_without_needing_probabilities():
    result = evaluate_finite_scenario_risk(
        FiniteScenarioRiskRequest(
            study_id="risk.worst",
            risk_measure="WORST_CASE",
            scenarios=scenarios(with_probabilities=False),
            outcomes=outcomes(),
            source="TEST",
        )
    )

    metrics = {x.decision_id: x for x in result.decision_metrics}
    assert metrics["A"].worst_case_cost == pytest.approx(500)
    assert metrics["B"].worst_case_cost == pytest.approx(300)
    assert result.selected_decision_id == "B"
    assert result.selected_risk_value == pytest.approx(300)


def test_cvar_80_percent_selects_lower_upper_tail_cost():
    result = evaluate_finite_scenario_risk(
        FiniteScenarioRiskRequest(
            study_id="risk.cvar",
            risk_measure="CVAR",
            cvar_alpha=0.8,
            scenarios=scenarios(),
            outcomes=outcomes(),
            source="TEST",
        )
    )

    metrics = {x.decision_id: x for x in result.decision_metrics}
    assert metrics["A"].cvar_cost == pytest.approx(500)
    assert metrics["B"].cvar_cost == pytest.approx(300)
    assert result.selected_decision_id == "B"
    assert result.selected_risk_value == pytest.approx(300)


def test_worst_case_ignores_supplied_probabilities_explicitly():
    result = evaluate_finite_scenario_risk(
        FiniteScenarioRiskRequest(
            study_id="risk.worst.prob",
            risk_measure="WORST_CASE",
            scenarios=scenarios(),
            outcomes=outcomes(),
            source="TEST",
        )
    )

    assert "SCENARIO_PROBABILITIES_IGNORED_FOR_WORST_CASE_SELECTION" in (
        result.warnings
    )


@pytest.mark.parametrize("measure", ["EXPECTED_VALUE", "CVAR"])
def test_probability_based_measures_require_probabilities(measure):
    kwargs = {"cvar_alpha": 0.8} if measure == "CVAR" else {}
    with pytest.raises(
        ValidationError,
        match="requires explicit scenario probabilities",
    ):
        FiniteScenarioRiskRequest(
            study_id="risk.noprob",
            risk_measure=measure,
            scenarios=scenarios(with_probabilities=False),
            outcomes=outcomes(),
            source="TEST",
            **kwargs,
        )


def test_probabilities_must_sum_to_one():
    bad = scenarios()
    bad[0] = bad[0].model_copy(update={"probability": 0.7})

    with pytest.raises(ValidationError, match="must sum to 1"):
        FiniteScenarioRiskRequest(
            study_id="risk.badsum",
            risk_measure="EXPECTED_VALUE",
            scenarios=bad,
            outcomes=outcomes(),
            source="TEST",
        )


def test_each_decision_must_cover_exactly_all_scenarios():
    incomplete = outcomes()[:-1]

    with pytest.raises(
        ValidationError,
        match="must cover exactly all scenarios",
    ):
        FiniteScenarioRiskRequest(
            study_id="risk.matrix",
            risk_measure="WORST_CASE",
            scenarios=scenarios(with_probabilities=False),
            outcomes=incomplete,
            source="TEST",
        )


def test_duplicate_decision_scenario_outcome_is_rejected():
    duplicate = outcomes() + [outcomes()[0]]

    with pytest.raises(
        ValidationError,
        match="Duplicate decision/scenario outcome",
    ):
        FiniteScenarioRiskRequest(
            study_id="risk.dup",
            risk_measure="WORST_CASE",
            scenarios=scenarios(with_probabilities=False),
            outcomes=duplicate,
            source="TEST",
        )


def test_unknown_scenario_outcome_is_rejected():
    bad = outcomes()
    bad[-1] = bad[-1].model_copy(update={"scenario_id": "unknown"})

    with pytest.raises(
        ValidationError,
        match="unknown scenario_id",
    ):
        FiniteScenarioRiskRequest(
            study_id="risk.unknown",
            risk_measure="WORST_CASE",
            scenarios=scenarios(with_probabilities=False),
            outcomes=bad,
            source="TEST",
        )


def test_cvar_alpha_only_valid_for_cvar():
    with pytest.raises(
        ValidationError,
        match="only valid for CVAR",
    ):
        FiniteScenarioRiskRequest(
            study_id="risk.alpha",
            risk_measure="WORST_CASE",
            cvar_alpha=0.9,
            scenarios=scenarios(with_probabilities=False),
            outcomes=outcomes(),
            source="TEST",
        )


def test_engine_does_not_claim_continuous_stochastic_optimization():
    result = evaluate_finite_scenario_risk(
        FiniteScenarioRiskRequest(
            study_id="risk.scope",
            risk_measure="EXPECTED_VALUE",
            scenarios=scenarios(),
            outcomes=outcomes(),
            source="TEST",
        )
    )

    joined = " ".join(result.limitations).lower()
    assert "finite-scenario decision ranking only" in joined
    assert "no probability distribution fitting" in joined
    assert "chance constraint" in joined
