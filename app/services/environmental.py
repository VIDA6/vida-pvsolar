"""Evidence-based environmental metric calculations."""
from __future__ import annotations

import math

from ..platform.environmental import (
    EnvironmentalActivityResult,
    EnvironmentalAssessmentRequest,
    EnvironmentalAssessmentResult,
)


def evaluate_environmental_assessment(
    request: EnvironmentalAssessmentRequest,
) -> EnvironmentalAssessmentResult:
    activity_results: list[EnvironmentalActivityResult] = []
    operational_ghg = 0.0
    embodied_ghg = 0.0
    water_withdrawal = 0.0
    water_consumption = 0.0
    ghg_by_scope: dict[str, float] = {}
    embodied_by_stage: dict[str, float] = {}
    warnings: list[str] = []

    for activity in request.activities:
        factor = activity.factor
        value = float(activity.activity_value) * float(factor.factor_value)
        if not math.isfinite(value):
            raise ValueError(
                f"Environmental result is non-finite for activity {activity.activity_id}"
            )

        item_warnings: list[str] = []
        if factor.source_quality in {"ASSUMED", "UNVERIFIED"}:
            item_warnings.append("FACTOR_SOURCE_ASSUMED_OR_UNVERIFIED")
        if factor.confidence == "UNKNOWN":
            item_warnings.append("FACTOR_CONFIDENCE_UNKNOWN")
        if factor.effective_date is None:
            item_warnings.append("FACTOR_EFFECTIVE_DATE_MISSING")
        if factor.geography is None:
            item_warnings.append("FACTOR_GEOGRAPHY_NOT_DECLARED")
        if factor.technology_or_carrier is None:
            item_warnings.append("FACTOR_TECHNOLOGY_OR_CARRIER_NOT_DECLARED")

        if factor.metric == "OPERATIONAL_GHG_CO2E":
            operational_ghg += value
            ghg_by_scope[factor.ghg_scope] = (
                ghg_by_scope.get(factor.ghg_scope, 0.0) + value
            )
        elif factor.metric == "EMBODIED_GHG_CO2E":
            embodied_ghg += value
            embodied_by_stage[factor.lifecycle_stage] = (
                embodied_by_stage.get(factor.lifecycle_stage, 0.0) + value
            )
            if factor.ghg_scope == "SCOPE_3":
                ghg_by_scope["SCOPE_3"] = (
                    ghg_by_scope.get("SCOPE_3", 0.0) + value
                )
        elif factor.metric == "WATER_WITHDRAWAL":
            water_withdrawal += value
        elif factor.metric == "WATER_CONSUMPTION":
            water_consumption += value
        else:  # pragma: no cover - Literal schema should make this unreachable.
            raise ValueError(f"Unsupported environmental metric: {factor.metric}")

        activity_results.append(
            EnvironmentalActivityResult(
                activity_id=activity.activity_id,
                metric=factor.metric,
                activity_value=activity.activity_value,
                activity_unit=activity.activity_unit,
                factor_value=factor.factor_value,
                result_value=value,
                result_unit=factor.factor_numerator_unit,
                ghg_scope=factor.ghg_scope,
                lifecycle_stage=factor.lifecycle_stage,
                factor_source=factor.source,
                factor_source_quality=factor.source_quality,
                factor_confidence=factor.confidence,
                warnings=item_warnings,
            )
        )
        warnings.extend(
            f"{activity.activity_id}:{warning}" for warning in item_warnings
        )

    total_ghg = operational_ghg + embodied_ghg
    intensity: dict[str, float] = {}
    if request.functional_output_value is not None:
        denominator = float(request.functional_output_value)
        if denominator > 0:
            unit = str(request.functional_output_unit)
            intensity = {
                f"total_ghg_kgco2e_per_{unit}": total_ghg / denominator,
                f"operational_ghg_kgco2e_per_{unit}": (
                    operational_ghg / denominator
                ),
                f"embodied_ghg_kgco2e_per_{unit}": (
                    embodied_ghg / denominator
                ),
                f"water_withdrawal_m3_per_{unit}": (
                    water_withdrawal / denominator
                ),
                f"water_consumption_m3_per_{unit}": (
                    water_consumption / denominator
                ),
            }
        else:
            warnings.append(
                "ENVIRONMENTAL_INTENSITY_UNDEFINED_ZERO_FUNCTIONAL_OUTPUT"
            )

    if request.esg_boundary is None:
        warnings.append("ESG_BOUNDARY_NOT_DECLARED")

    return EnvironmentalAssessmentResult(
        study_id=request.study_id,
        activity_results=activity_results,
        total_operational_ghg_kgco2e=operational_ghg,
        total_embodied_ghg_kgco2e=embodied_ghg,
        total_ghg_kgco2e=total_ghg,
        total_water_withdrawal_m3=water_withdrawal,
        total_water_consumption_m3=water_consumption,
        ghg_by_scope_kgco2e=ghg_by_scope,
        embodied_ghg_by_lifecycle_stage_kgco2e=embodied_by_stage,
        intensity_by_functional_output=intensity,
        esg_boundary=request.esg_boundary,
        warnings=sorted(set(warnings)),
        limitations=[
            "Every environmental result is activity multiplied by an explicit "
            "caller/source-supplied factor; Vida contains no universal country, "
            "fuel, grid, technology, embodied-carbon or water-intensity default.",
            "GHG values are accepted only as already characterized kgCO2e factors; "
            "Vida does not infer gas composition or global-warming potentials.",
            "Embodied and operational GHG are reported separately before total.",
            "Water withdrawal and water consumption are separate metrics and are "
            "never substituted for one another.",
            "ESG boundary metadata is tracked, but no ESG score, regulatory "
            "compliance, certification or lifecycle-assessment conformance is claimed.",
            "Functional-output intensity is calculated only when an explicit "
            "functional output denominator is supplied.",
        ],
    )
