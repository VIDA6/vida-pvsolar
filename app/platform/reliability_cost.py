"""Evidence-gated VOLL/CENS reliability-cost contracts.

No universal interruption value is embedded in Vida. Every monetary result is
tied either to caller-supplied VOLL evidence or to an explicit production-impact
calculation.
"""
from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from .energy_intelligence import (
    ConfidenceLevel,
    NonNegative,
    SourceQuality,
)
from .models import Identifier, Model
from .production_impact import ProductionImpactResult


ExpectedEnergyBasis = Literal["ANNUAL", "STUDY_PERIOD", "UNKNOWN"]
ProbabilityBasis = Literal["ANNUAL", "STUDY_PERIOD", "UNKNOWN"]
ExpectedCostMethod = Literal[
    "NONE",
    "EENS_X_VOLL",
    "PROBABILITY_X_EVENT_COST",
    "EENS_X_EVENT_DERIVED_EFFECTIVE_VALUE",
]


class InterruptionCostContext(Model):
    customer_type: str | None = None
    industry: str | None = None
    process: str | None = None
    interruption_duration_hours: NonNegative | None = None
    restart_effect: str | None = None
    source: str | None = None


class ReliabilityCostRequest(Model):
    study_id: Identifier
    unserved_energy_mwh: NonNegative
    expected_unserved_energy_mwh: NonNegative | None = None
    expected_unserved_energy_basis: ExpectedEnergyBasis = "UNKNOWN"
    interruption_event_probability: float | None = Field(
        default=None,
        ge=0,
        le=1,
    )
    interruption_event_probability_basis: ProbabilityBasis = "UNKNOWN"
    context: InterruptionCostContext
    user_supplied_voll_per_mwh: NonNegative | None = None
    user_supplied_voll_source: str | None = None
    user_supplied_voll_confidence: ConfidenceLevel = "UNKNOWN"
    user_supplied_voll_data_quality: SourceQuality = "UNVERIFIED"
    production_impact: ProductionImpactResult | None = None
    allow_event_value_extrapolation_to_eens: bool = False
    currency: str = Field(min_length=1, max_length=32)
    price_base_year: int | None = Field(default=None, ge=1900, le=2200)

    @model_validator(mode="after")
    def evidence_pairing(self):
        if (
            self.user_supplied_voll_per_mwh is None
        ) != (
            self.user_supplied_voll_source is None
        ):
            raise ValueError(
                "user_supplied_voll_per_mwh and source must be supplied together"
            )
        if (
            self.production_impact is not None
            and self.production_impact.currency != self.currency
        ):
            raise ValueError(
                "Production-impact currency must match reliability-cost currency"
            )
        if (
            self.production_impact is not None
            and self.context.interruption_duration_hours is not None
            and abs(
                float(self.production_impact.deficit_duration_hours)
                - float(self.context.interruption_duration_hours)
            )
            > 1e-9
        ):
            raise ValueError(
                "Interruption duration context must match production-impact "
                "deficit duration when both are supplied"
            )
        if (
            self.interruption_event_probability is None
            and self.interruption_event_probability_basis != "UNKNOWN"
        ):
            raise ValueError(
                "interruption_event_probability_basis requires a probability"
            )
        if (
            self.expected_unserved_energy_mwh is None
            and self.expected_unserved_energy_basis != "UNKNOWN"
        ):
            raise ValueError(
                "expected_unserved_energy_basis requires expected_unserved_energy_mwh"
            )
        return self


class ReliabilityCostResult(Model):
    study_id: Identifier
    status: Literal[
        "DATA_METHOD_GAP",
        "USER_SUPPLIED_VOLL",
        "PRODUCTION_IMPACT_DERIVED",
    ]
    currency: str
    price_base_year: int | None = None
    cost_of_unserved_energy: NonNegative | None = None
    event_cost: NonNegative | None = None
    duration_specific_loss: NonNegative | None = None
    effective_voll_per_mwh: NonNegative | None = None
    expected_interruption_cost: NonNegative | None = None
    expected_interruption_cost_method: ExpectedCostMethod = "NONE"
    annualized_expected_cost: NonNegative | None = None
    method_source: str | None = None
    confidence: ConfidenceLevel = "UNKNOWN"
    data_quality: SourceQuality = "UNVERIFIED"
    provenance: dict[str, str | int | float | bool | None] = Field(
        default_factory=dict
    )
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
