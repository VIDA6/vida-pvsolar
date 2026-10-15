"""Robust/stochastic optimization foundation assessment."""
from __future__ import annotations

from ..platform.robust_optimization import (
    FiniteDecisionRiskMetric,
    FiniteScenarioRiskRequest,
    FiniteScenarioRiskResult,
    RobustOptimizationFoundationAssessment,
    RobustOptimizationFoundationRequest,
)


def assess_robust_optimization_foundation(
    request: RobustOptimizationFoundationRequest,
) -> RobustOptimizationFoundationAssessment:
    blockers: list[str] = []
    if request.mode == "SCENARIO" and not request.scenarios:
        blockers.append("SCENARIO_SET_NOT_SUPPLIED")

    return RobustOptimizationFoundationAssessment(
        study_id=request.study_id,
        mode=request.mode,
        uncertainty_dimension=len(request.uncertain_parameters),
        scenario_count=len(request.scenarios),
        data_sufficient_for_future_solver=not blockers,
        blockers=blockers,
        limitations=[
            "FOUNDATION_ONLY: no optimization model or solver is executed.",
            "Decision-variable domains, engineering constraints and objective "
            "equations must be supplied by a validated domain optimization model.",
            "No probability distribution is inferred from lower/nominal/upper bounds.",
            "CVAR/chance constraints, decomposition and robust counterpart "
            "formulations remain future validated methods.",
        ],
    )

def _weighted_cvar_upper_tail(
    losses: list[tuple[float, float]],
    alpha: float,
) -> float:
    """Weighted empirical CVaR for a cost/loss distribution.

    Uses the Rockafellar-Uryasev identity over the finite support:
        CVaR_alpha = min_t [t + E[(L-t)+]/(1-alpha)]
    """
    candidates = sorted({float(loss) for loss, _ in losses})
    best = None
    for threshold in candidates:
        value = threshold + (
            sum(
                float(probability)
                * max(float(loss) - threshold, 0.0)
                for loss, probability in losses
            )
            / (1.0 - alpha)
        )
        if best is None or value < best:
            best = value
    assert best is not None
    return float(best)


def evaluate_finite_scenario_risk(
    request: FiniteScenarioRiskRequest,
) -> FiniteScenarioRiskResult:
    probability_by_scenario = {
        scenario.scenario_id: (
            None
            if scenario.probability is None
            else float(scenario.probability)
        )
        for scenario in request.scenarios
    }

    outcomes_by_decision: dict[str, dict[str, float]] = {}
    for outcome in request.outcomes:
        outcomes_by_decision.setdefault(outcome.decision_id, {})[
            outcome.scenario_id
        ] = float(outcome.objective_cost)

    metrics: list[FiniteDecisionRiskMetric] = []
    for decision_id in sorted(outcomes_by_decision):
        scenario_costs = outcomes_by_decision[decision_id]
        worst_case = max(scenario_costs.values())

        expected = None
        if all(
            probability_by_scenario[scenario_id] is not None
            for scenario_id in scenario_costs
        ):
            expected = sum(
                scenario_costs[scenario_id]
                * float(probability_by_scenario[scenario_id])
                for scenario_id in scenario_costs
            )

        cvar = None
        if request.risk_measure == "CVAR":
            alpha = float(request.cvar_alpha)
            cvar = _weighted_cvar_upper_tail(
                [
                    (
                        scenario_costs[scenario_id],
                        float(probability_by_scenario[scenario_id]),
                    )
                    for scenario_id in scenario_costs
                ],
                alpha,
            )

        if request.risk_measure == "EXPECTED_VALUE":
            assert expected is not None
            risk_value = expected
        elif request.risk_measure == "WORST_CASE":
            risk_value = worst_case
        else:
            assert cvar is not None
            risk_value = cvar

        metrics.append(
            FiniteDecisionRiskMetric(
                decision_id=decision_id,
                expected_cost=expected,
                worst_case_cost=worst_case,
                cvar_cost=cvar,
                risk_value=risk_value,
            )
        )

    selected = min(
        metrics,
        key=lambda item: (float(item.risk_value), item.decision_id),
    )

    warnings: list[str] = []
    if request.risk_measure == "WORST_CASE" and any(
        scenario.probability is not None
        for scenario in request.scenarios
    ):
        warnings.append(
            "SCENARIO_PROBABILITIES_IGNORED_FOR_WORST_CASE_SELECTION"
        )

    return FiniteScenarioRiskResult(
        study_id=request.study_id,
        risk_measure=request.risk_measure,
        cvar_alpha=request.cvar_alpha,
        selected_decision_id=selected.decision_id,
        selected_risk_value=selected.risk_value,
        decision_metrics=metrics,
        warnings=warnings,
        limitations=[
            "Finite-scenario decision ranking only; no continuous decision "
            "variables or engineering constraints are optimized here.",
            "Scenario outcomes must be supplied by a validated domain model; "
            "Vida does not infer outcome values from uncertain-parameter bounds.",
            "CVAR is the weighted empirical upper-tail cost risk over the explicit "
            "scenario support.",
            "No probability distribution fitting, chance constraint, robust "
            "counterpart, decomposition or stochastic-program solver is executed.",
        ],
    )

