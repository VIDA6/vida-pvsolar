"""Capacity-credit contracts for Vida Energy Intelligence.

The first implementation is an explicitly screening-level, single-area,
deterministic risk-matching method. It mirrors the ELCC/EFC *definition* and
bisection architecture without claiming PRAS sequential-Monte-Carlo
equivalence.
"""
from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from .adequacy import DeterministicAdequacyRequest
from .energy_intelligence import NonNegative, Positive
from .models import Identifier, Model


CapacityCreditMethod = Literal['ELCC', 'EFC']
CapacityCreditRiskMetric = Literal['EUE_MWH', 'LOLE_EVENT_PERIODS']
CapacityCreditRiskModel = Literal['DETERMINISTIC', 'EXACT_PROBABILISTIC']


class CapacityCreditRequest(Model):
    study_id: Identifier
    method: CapacityCreditMethod
    risk_metric: CapacityCreditRiskMetric
    risk_model: CapacityCreditRiskModel = 'DETERMINISTIC'
    max_stochastic_assets: int = Field(default=12, ge=1, le=20, strict=True)
    baseline: DeterministicAdequacyRequest
    augmented: DeterministicAdequacyRequest
    capacity_max_mw: Positive
    capacity_tolerance_mw: Positive = 0.1
    risk_tolerance: NonNegative = 1e-9
    max_iterations: int = Field(default=60, ge=1, le=200, strict=True)

    @model_validator(mode='after')
    def compatible_chronology(self):
        if self.baseline.timestamps != self.augmented.timestamps:
            raise ValueError('Capacity-credit baseline and augmented timestamps must match')
        if abs(
            float(self.baseline.timestep_hours)
            - float(self.augmented.timestep_hours)
        ) > 1e-12:
            raise ValueError('Capacity-credit timestep_hours must match')
        if self.baseline.timezone != self.augmented.timezone:
            raise ValueError('Capacity-credit timezone must match')
        if self.risk_model == 'EXACT_PROBABILISTIC':
            if self.baseline.portfolio is None or self.augmented.portfolio is None:
                raise ValueError(
                    'Exact probabilistic capacity credit requires baseline and augmented portfolios'
                )
        return self


class CapacityCreditIteration(Model):
    capacity_mw: NonNegative
    risk_value: NonNegative


class CapacityCreditResult(Model):
    method: CapacityCreditMethod
    screening_method: Literal[
        'deterministic_risk_matching_bisection_v1',
        'exact_probabilistic_risk_matching_bisection_v1',
    ]
    risk_metric: CapacityCreditRiskMetric
    risk_model: CapacityCreditRiskModel
    target_risk: NonNegative
    lower_bound_mw: NonNegative
    upper_bound_mw: NonNegative
    estimate_mw: NonNegative
    bound_gap_mw: NonNegative
    iterations: list[CapacityCreditIteration]
    converged_to_capacity_tolerance: bool
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
