"""Solver-neutral robust/stochastic optimization foundation."""
from __future__ import annotations

from typing import Literal
import math

from pydantic import Field, model_validator

from .models import Identifier, Model


class UncertainParameter(Model):
    name: Identifier
    nominal: float
    lower: float
    upper: float
    unit: str | None = None
    source: str = Field(min_length=1, max_length=512)

    @model_validator(mode="after")
    def bounds(self):
        if not self.lower <= self.nominal <= self.upper:
            raise ValueError(
                "Uncertain parameter requires lower <= nominal <= upper"
            )
        if self.lower == self.upper:
            raise ValueError(
                "Uncertain parameter lower and upper must differ"
            )
        return self


class OptimizationScenario(Model):
    scenario_id: Identifier
    parameter_values: dict[Identifier, float]
    probability: float | None = Field(default=None, ge=0, le=1)
    source: str = Field(min_length=1, max_length=512)


class RobustOptimizationFoundationRequest(Model):
    study_id: Identifier
    mode: Literal[
        "SCENARIO",
        "STOCHASTIC",
        "ROBUST",
    ]
    objective_name: str = Field(min_length=1, max_length=128)
    decision_variable_ids: list[Identifier] = Field(min_length=1)
    uncertain_parameters: list[UncertainParameter] = Field(min_length=1)
    scenarios: list[OptimizationScenario] = Field(default_factory=list)
    risk_measure: Literal[
        "EXPECTED_VALUE",
        "WORST_CASE",
        "CVAR",
        "CUSTOM",
    ] | None = None
    risk_aversion: float | None = Field(default=None, ge=0)
    source: str = Field(min_length=1, max_length=512)

    @model_validator(mode="after")
    def coherent(self):
        names = [p.name for p in self.uncertain_parameters]
        if len(names) != len(set(names)):
            raise ValueError("Duplicate uncertain parameter name")
        known = set(names)
        for scenario in self.scenarios:
            unknown = set(scenario.parameter_values) - known
            if unknown:
                raise ValueError(
                    f"Scenario {scenario.scenario_id} contains unknown parameters"
                )
        if self.mode == "STOCHASTIC":
            if not self.scenarios:
                raise ValueError("STOCHASTIC mode requires scenarios")
            if any(s.probability is None for s in self.scenarios):
                raise ValueError(
                    "STOCHASTIC scenarios require explicit probabilities"
                )
            total = sum(float(s.probability) for s in self.scenarios)
            if abs(total - 1.0) > 1e-9:
                raise ValueError(
                    "STOCHASTIC scenario probabilities must sum to 1"
                )
        if self.mode == "ROBUST" and self.risk_measure not in {
            None,
            "WORST_CASE",
            "CUSTOM",
        }:
            raise ValueError(
                "ROBUST foundation does not accept stochastic risk measure"
            )
        return self


class RobustOptimizationFoundationAssessment(Model):
    study_id: Identifier
    status: Literal["FOUNDATION_ONLY"] = "FOUNDATION_ONLY"
    mode: Literal["SCENARIO", "STOCHASTIC", "ROBUST"]
    uncertainty_dimension: int = Field(ge=1, strict=True)
    scenario_count: int = Field(ge=0, strict=True)
    data_sufficient_for_future_solver: bool
    blockers: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)

class ScenarioDecisionOutcome(Model):
    decision_id: Identifier
    scenario_id: Identifier
    objective_cost: float
    source: str = Field(min_length=1, max_length=512)

    @model_validator(mode="after")
    def finite_cost(self):
        if not math.isfinite(float(self.objective_cost)):
            raise ValueError("Scenario objective_cost must be finite")
        return self


class FiniteScenarioRiskRequest(Model):
    study_id: Identifier
    risk_measure: Literal["EXPECTED_VALUE", "WORST_CASE", "CVAR"]
    scenarios: list[OptimizationScenario] = Field(min_length=1, max_length=100000)
    outcomes: list[ScenarioDecisionOutcome] = Field(min_length=1, max_length=1000000)
    cvar_alpha: float | None = Field(default=None, gt=0, lt=1)
    source: str = Field(min_length=1, max_length=512)

    @model_validator(mode="after")
    def coherent_matrix(self):
        scenario_ids = [scenario.scenario_id for scenario in self.scenarios]
        if len(scenario_ids) != len(set(scenario_ids)):
            raise ValueError("Duplicate finite-risk scenario_id")
        if self.risk_measure in {"EXPECTED_VALUE", "CVAR"}:
            if any(s.probability is None for s in self.scenarios):
                raise ValueError(
                    f"{self.risk_measure} requires explicit scenario probabilities"
                )
            total = sum(float(s.probability) for s in self.scenarios)
            if abs(total - 1.0) > 1e-9:
                raise ValueError(
                    "Finite-risk scenario probabilities must sum to 1"
                )
        if self.risk_measure == "CVAR" and self.cvar_alpha is None:
            raise ValueError("CVAR requires cvar_alpha")
        if self.risk_measure != "CVAR" and self.cvar_alpha is not None:
            raise ValueError("cvar_alpha is only valid for CVAR")

        known = set(scenario_ids)
        pairs = [(o.decision_id, o.scenario_id) for o in self.outcomes]
        if len(pairs) != len(set(pairs)):
            raise ValueError("Duplicate decision/scenario outcome")
        unknown = sorted({o.scenario_id for o in self.outcomes} - known)
        if unknown:
            raise ValueError(
                f"Outcome contains unknown scenario_id values: {unknown}"
            )
        decisions = sorted({o.decision_id for o in self.outcomes})
        for decision_id in decisions:
            covered = {
                o.scenario_id
                for o in self.outcomes
                if o.decision_id == decision_id
            }
            missing = known - covered
            extra = covered - known
            if missing or extra:
                raise ValueError(
                    f"Decision {decision_id} must cover exactly all scenarios"
                )
        return self


class FiniteDecisionRiskMetric(Model):
    decision_id: Identifier
    expected_cost: float | None = None
    worst_case_cost: float
    cvar_cost: float | None = None
    risk_value: float


class FiniteScenarioRiskResult(Model):
    study_id: Identifier
    status: Literal["CALCULATED"] = "CALCULATED"
    risk_measure: Literal["EXPECTED_VALUE", "WORST_CASE", "CVAR"]
    cvar_alpha: float | None = None
    selected_decision_id: Identifier
    selected_risk_value: float
    decision_metrics: list[FiniteDecisionRiskMetric]
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)

