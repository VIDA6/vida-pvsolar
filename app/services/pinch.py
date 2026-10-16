"""Pinch-analysis foundation services."""
from __future__ import annotations

import math

from ..platform.pinch import (
    PinchAnalysisRequest,
    PinchAnalysisResult,
    PinchCascadePoint,
    PinchFoundationAssessment,
    PinchIntervalResult,
    PinchPoint,
)


def assess_pinch_foundation(
    request: PinchAnalysisRequest,
) -> PinchFoundationAssessment:
    hot = [s for s in request.streams if s.stream_type == "HOT"]
    cold = [s for s in request.streams if s.stream_type == "COLD"]

    hot_duty = math.fsum(
        float(s.heat_capacity_flow_kw_per_k)
        * (float(s.supply_temperature_k) - float(s.target_temperature_k))
        for s in hot
    )
    cold_duty = math.fsum(
        float(s.heat_capacity_flow_kw_per_k)
        * (float(s.target_temperature_k) - float(s.supply_temperature_k))
        for s in cold
    )

    blockers: list[str] = []
    if not hot:
        blockers.append("HOT_STREAM_REQUIRED")
    if not cold:
        blockers.append("COLD_STREAM_REQUIRED")

    return PinchFoundationAssessment(
        study_id=request.study_id,
        hot_stream_count=len(hot),
        cold_stream_count=len(cold),
        total_hot_duty_kw=hot_duty,
        total_cold_duty_kw=cold_duty,
        data_sufficient_for_future_heat_cascade=not blockers,
        blockers=blockers,
        required_future_outputs=[
            "shifted_temperature_intervals",
            "heat_cascade",
            "pinch_temperature",
            "minimum_hot_utility_kw",
            "minimum_cold_utility_kw",
            "maximum_heat_recovery_kw",
        ],
        limitations=[
            "FOUNDATION_ONLY: no heat cascade, pinch point, QHmin, QCmin or "
            "maximum heat recovery is calculated in this revision.",
            "Stream CP flow and temperatures are caller supplied and assumed "
            "constant over each stream temperature interval.",
            "Phase change, variable heat capacity, latent heat and process "
            "feasibility constraints are not represented yet.",
            "A validated literature/reference case is required before enabling "
            "the pinch solver.",
        ],
    )

def evaluate_pinch_analysis(
    request: PinchAnalysisRequest,
) -> PinchAnalysisResult:
    hot = [s for s in request.streams if s.stream_type == "HOT"]
    cold = [s for s in request.streams if s.stream_type == "COLD"]
    if not hot:
        raise ValueError("HOT_STREAM_REQUIRED")
    if not cold:
        raise ValueError("COLD_STREAM_REQUIRED")

    half_dt = float(request.delta_t_min_k) / 2.0

    shifted: dict[str, tuple[float, float]] = {}
    temperatures: set[float] = set()
    for stream in request.streams:
        if stream.stream_type == "HOT":
            supply = float(stream.supply_temperature_k) - half_dt
            target = float(stream.target_temperature_k) - half_dt
        else:
            supply = float(stream.supply_temperature_k) + half_dt
            target = float(stream.target_temperature_k) + half_dt
        supply = round(supply, 10)
        target = round(target, 10)
        shifted[stream.stream_id] = (supply, target)
        temperatures.add(supply)
        temperatures.add(target)

    levels = sorted(temperatures, reverse=True)
    if len(levels) < 2:
        raise ValueError("PINCH_TEMPERATURE_INTERVALS_REQUIRED")

    intervals: list[PinchIntervalResult] = []
    interval_heats: list[float] = []

    for upper, lower in zip(levels, levels[1:]):
        delta_t = upper - lower
        if delta_t <= 0:
            continue

        active_hot = []
        active_cold = []
        hot_cp = 0.0
        cold_cp = 0.0

        for stream in hot:
            supply, target = shifted[stream.stream_id]
            if supply >= upper - 1e-9 and target <= lower + 1e-9:
                active_hot.append(stream.stream_id)
                hot_cp += float(stream.heat_capacity_flow_kw_per_k)

        for stream in cold:
            supply, target = shifted[stream.stream_id]
            if target >= upper - 1e-9 and supply <= lower + 1e-9:
                active_cold.append(stream.stream_id)
                cold_cp += float(stream.heat_capacity_flow_kw_per_k)

        net_cp = hot_cp - cold_cp
        interval_heat = net_cp * delta_t
        intervals.append(
            PinchIntervalResult(
                upper_shifted_temperature_k=upper,
                lower_shifted_temperature_k=lower,
                delta_temperature_k=delta_t,
                active_hot_stream_ids=active_hot,
                active_cold_stream_ids=active_cold,
                hot_cp_kw_per_k=hot_cp,
                cold_cp_kw_per_k=cold_cp,
                net_cp_kw_per_k=net_cp,
                interval_heat_kw=interval_heat,
            )
        )
        interval_heats.append(interval_heat)

    unadjusted = [0.0]
    for heat in interval_heats:
        unadjusted.append(unadjusted[-1] + heat)

    minimum_cascade = min(unadjusted)
    qh_min = max(0.0, -minimum_cascade)
    adjusted = [value + qh_min for value in unadjusted]
    qc_min = max(0.0, adjusted[-1])

    hot_duty = math.fsum(
        float(s.heat_capacity_flow_kw_per_k)
        * (float(s.supply_temperature_k) - float(s.target_temperature_k))
        for s in hot
    )
    cold_duty = math.fsum(
        float(s.heat_capacity_flow_kw_per_k)
        * (float(s.target_temperature_k) - float(s.supply_temperature_k))
        for s in cold
    )

    recovery_from_hot = hot_duty - qc_min
    recovery_from_cold = cold_duty - qh_min
    maximum_recovery = max(
        0.0,
        0.5 * (recovery_from_hot + recovery_from_cold),
    )
    balance_residual = hot_duty + qh_min - cold_duty - qc_min

    cascade: list[PinchCascadePoint] = []
    pinch_points: list[PinchPoint] = []
    seen_pinch: set[float] = set()
    for temperature, raw, adj in zip(levels, unadjusted, adjusted):
        is_pinch = abs(adj) <= 1e-8
        cascade.append(
            PinchCascadePoint(
                shifted_temperature_k=temperature,
                unadjusted_cascade_kw=raw,
                adjusted_cascade_kw=max(0.0, adj),
                is_pinch=is_pinch,
            )
        )
        if is_pinch and temperature not in seen_pinch:
            seen_pinch.add(temperature)
            pinch_points.append(
                PinchPoint(
                    shifted_temperature_k=temperature,
                    hot_process_temperature_k=temperature + half_dt,
                    cold_process_temperature_k=temperature - half_dt,
                )
            )

    warnings: list[str] = []
    if request.delta_t_min_source is None:
        warnings.append("DELTA_T_MIN_SOURCE_NOT_DECLARED")
    if any(stream.confidence == "UNKNOWN" for stream in request.streams):
        warnings.append("ONE_OR_MORE_STREAM_CONFIDENCE_LEVELS_UNKNOWN")
    if any(
        stream.source_quality in {"ASSUMED", "UNVERIFIED"}
        for stream in request.streams
    ):
        warnings.append("ONE_OR_MORE_STREAMS_ASSUMED_OR_UNVERIFIED")
    if abs(balance_residual) > 1e-6:
        warnings.append("PINCH_ENERGY_BALANCE_RESIDUAL_EXCEEDS_TOLERANCE")
    if len(pinch_points) > 1:
        warnings.append("MULTIPLE_PINCH_LEVELS")

    return PinchAnalysisResult(
        study_id=request.study_id,
        delta_t_min_k=request.delta_t_min_k,
        total_hot_duty_kw=hot_duty,
        total_cold_duty_kw=cold_duty,
        minimum_hot_utility_kw=qh_min,
        minimum_cold_utility_kw=qc_min,
        maximum_heat_recovery_kw=maximum_recovery,
        energy_balance_residual_kw=balance_residual,
        intervals=intervals,
        cascade=cascade,
        pinch_points=pinch_points,
        temperature_unit=request.temperature_unit,
        heat_duty_unit=request.heat_duty_unit,
        heat_capacity_flow_unit=request.heat_capacity_flow_unit,
        stream_provenance={
            stream.stream_id: {
                "source": stream.source,
                "source_quality": stream.source_quality,
                "confidence": stream.confidence,
                "thermal_model": stream.thermal_model,
            }
            for stream in request.streams
        },
        assumptions=list(request.assumptions),
        warnings=warnings,
        limitations=[
            "Problem-table heat cascade assumes constant sensible-heat CP over each stream temperature range.",
            "Hot streams are shifted down and cold streams up by delta_t_min_k / 2.",
            "Phase change, latent heat, variable CP, stream splitting, forbidden matches and exchanger-network synthesis are not modeled.",
            "Utility temperatures/costs and economic optimum delta-Tmin are not inferred.",
            "Maximum heat recovery is an energy target, not a heat-exchanger network design.",
        ],
    )

