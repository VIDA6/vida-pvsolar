"""Capacity-credit risk matching for Vida Energy Intelligence.

PRASCapacityCredits is the method/reference boundary. Vida supports:
- deterministic chronology screening, and
- exact independent two-state small-fleet probabilistic risk matching.

The probabilistic mode is still not sequential Monte Carlo and must not be
represented as PRAS-equivalent professional fleet-wide capacity credit.
"""
from __future__ import annotations

from ..platform.adequacy import (
    AdequacySupplySeries,
    DeterministicAdequacyRequest,
    ProbabilisticAdequacyRequest,
)
from ..platform.capacity_credit import (
    CapacityCreditIteration,
    CapacityCreditRequest,
    CapacityCreditResult,
)
from ..platform.energy_intelligence import (
    EnergyAsset,
    EnergyProvenance,
)
from .adequacy import (
    evaluate_deterministic_adequacy,
    evaluate_probabilistic_adequacy,
)


def _risk(
    request: DeterministicAdequacyRequest,
    metric: str,
    risk_model: str,
    max_stochastic_assets: int,
) -> float:
    if risk_model == "DETERMINISTIC":
        result = evaluate_deterministic_adequacy(request)
        if metric == "EUE_MWH":
            return float(result.eue_mwh)
        if metric == "LOLE_EVENT_PERIODS":
            return float(result.lole_event_periods)
    elif risk_model == "EXACT_PROBABILISTIC":
        result = evaluate_probabilistic_adequacy(
            ProbabilisticAdequacyRequest(
                base=request,
                max_stochastic_assets=max_stochastic_assets,
            )
        )
        if metric == "EUE_MWH":
            return float(result.expected_eue_mwh)
        if metric == "LOLE_EVENT_PERIODS":
            return float(result.expected_lole_event_periods)

    raise ValueError(
        f"Unsupported capacity-credit risk model/metric: {risk_model}/{metric}"
    )


def _with_load_increase(
    request: DeterministicAdequacyRequest,
    capacity_mw: float,
) -> DeterministicAdequacyRequest:
    return DeterministicAdequacyRequest(
        study_id=request.study_id,
        scenario_id=request.scenario_id,
        timestamps=request.timestamps,
        load_mw=[float(value) + capacity_mw for value in request.load_mw],
        supply=request.supply,
        timestep_hours=request.timestep_hours,
        timezone=request.timezone,
        time_basis=request.time_basis,
        shortfall_tolerance_mw=request.shortfall_tolerance_mw,
        portfolio=request.portfolio,
        input_source=request.input_source,
    )


def _with_firm_capacity(
    request: DeterministicAdequacyRequest,
    capacity_mw: float,
    *,
    preserve_portfolio: bool,
) -> DeterministicAdequacyRequest:
    synthetic_id = "vida.capacity_credit.firm"
    synthetic = AdequacySupplySeries(
        asset_id=synthetic_id,
        available_mw=[capacity_mw] * len(request.timestamps),
        source="Vida capacity-credit perfect-firm comparator",
    )

    portfolio = None
    if preserve_portfolio:
        if request.portfolio is None:
            raise ValueError(
                "Probabilistic EFC requires an EnergyAssetPortfolio"
            )
        if synthetic_id in {asset.asset_id for asset in request.portfolio.assets}:
            raise ValueError(
                "Reserved capacity-credit comparator asset_id already exists"
            )
        comparator = EnergyAsset(
            asset_id=synthetic_id,
            asset_kind="GENERATION",
            technology="PERFECT_FIRM_CAPACITY_COMPARATOR",
            carrier="ELECTRICITY",
            installed_capacity_mw=capacity_mw,
            available_capacity_mw=capacity_mw,
            dependable_capacity_mw=capacity_mw,
            firm_capacity_mw=capacity_mw,
            forced_outage_rate=0.0,
            provenance=EnergyProvenance(
                source="Vida capacity-credit model comparator",
                source_quality="ASSUMED",
                confidence="LOW",
                notes=[
                    "Synthetic perfect-firm comparator used only for EFC risk matching."
                ],
            ),
            assumptions=[
                "Perfectly firm capacity with zero forced-outage probability."
            ],
        )
        portfolio = request.portfolio.model_copy(
            update={"assets": [*request.portfolio.assets, comparator]}
        )

    return DeterministicAdequacyRequest(
        study_id=request.study_id,
        scenario_id=request.scenario_id,
        timestamps=request.timestamps,
        load_mw=request.load_mw,
        supply=[*request.supply, synthetic],
        timestep_hours=request.timestep_hours,
        timezone=request.timezone,
        time_basis=request.time_basis,
        shortfall_tolerance_mw=request.shortfall_tolerance_mw,
        portfolio=portfolio,
        input_source=request.input_source,
    )


def evaluate_screening_capacity_credit(
    request: CapacityCreditRequest,
) -> CapacityCreditResult:
    """Estimate ELCC or EFC by matching an explicit adequacy risk metric."""

    risk_model = request.risk_model
    max_stochastic_assets = request.max_stochastic_assets

    def risk(system: DeterministicAdequacyRequest) -> float:
        return _risk(
            system,
            request.risk_metric,
            risk_model,
            max_stochastic_assets,
        )

    if request.method == "ELCC":
        target_risk = risk(request.baseline)

        def evaluator(capacity_mw: float) -> float:
            return risk(
                _with_load_increase(request.augmented, capacity_mw)
            )

        direction = "INCREASING"
    else:
        target_risk = risk(request.augmented)

        def evaluator(capacity_mw: float) -> float:
            return risk(
                _with_firm_capacity(
                    request.baseline,
                    capacity_mw,
                    preserve_portfolio=(
                        risk_model == "EXACT_PROBABILISTIC"
                    ),
                )
            )

        direction = "DECREASING"

    low = 0.0
    high = float(request.capacity_max_mw)
    low_risk = evaluator(low)
    high_risk = evaluator(high)
    history = [
        CapacityCreditIteration(capacity_mw=low, risk_value=low_risk),
        CapacityCreditIteration(capacity_mw=high, risk_value=high_risk),
    ]
    warnings: list[str] = []

    if risk_model == "EXACT_PROBABILISTIC":
        warnings.append("EXACT_PROBABILISTIC_SMALL_FLEET_MODEL")

    if direction == "INCREASING":
        if low_risk > target_risk + float(request.risk_tolerance):
            warnings.append(
                "AUGMENTED_SYSTEM_RISK_EXCEEDS_BASELINE_AT_ZERO_LOAD_INCREMENT"
            )
            low = high = 0.0
        elif high_risk <= target_risk + float(request.risk_tolerance):
            warnings.append("CAPACITY_MAX_DOES_NOT_BRACKET_TARGET_RISK")
            low = high = float(request.capacity_max_mw)
    else:
        if low_risk <= target_risk + float(request.risk_tolerance):
            warnings.append(
                "BASELINE_SYSTEM_ALREADY_MEETS_OR_BEATS_AUGMENTED_TARGET"
            )
            low = high = 0.0
        elif high_risk > target_risk + float(request.risk_tolerance):
            warnings.append("CAPACITY_MAX_DOES_NOT_BRACKET_TARGET_RISK")
            low = high = float(request.capacity_max_mw)

    for _ in range(request.max_iterations):
        if high - low <= float(request.capacity_tolerance_mw):
            break

        midpoint = (low + high) / 2.0
        metric = evaluator(midpoint)
        history.append(
            CapacityCreditIteration(
                capacity_mw=midpoint,
                risk_value=metric,
            )
        )

        if direction == "INCREASING":
            # ELCC: largest load increase whose risk does not exceed target.
            # Equality may span a plateau, so continue upward.
            if metric <= target_risk + float(request.risk_tolerance):
                low = midpoint
            else:
                high = midpoint
        else:
            # EFC: smallest perfect-firm capacity whose risk meets/beats target.
            if metric > target_risk + float(request.risk_tolerance):
                low = midpoint
            else:
                high = midpoint

    gap = high - low
    converged = gap <= float(request.capacity_tolerance_mw)
    if not converged:
        warnings.append("CAPACITY_TOLERANCE_NOT_REACHED")

    if risk_model == "EXACT_PROBABILISTIC":
        screening_method = (
            "exact_probabilistic_risk_matching_bisection_v1"
        )
        limitations = [
            "Bounded exact small-fleet capacity-state model; not sequential Monte Carlo.",
            "Forced-outage rates are independent two-state per-period unavailability probabilities.",
            "No failure/repair transition rates, outage persistence, common-mode failures or statistical p-value stopping test.",
            "Renewable chronology remains deterministic unless represented through another validated uncertainty model.",
            "Storage stochastic capacity credit is not inferred; storage requires explicit chronology and a validated probabilistic storage method.",
            "Single-area uniform load increase for ELCC; no regional allocation shares.",
            "EFC comparator is perfectly firm constant capacity with FOR=0.",
            "PRAS/RTS-GMLC cross-solver validation remains required before fleet-scale professional capacity-credit claims.",
        ]
    else:
        screening_method = "deterministic_risk_matching_bisection_v1"
        limitations = [
            "SCREENING only: deterministic chronology, not probabilistic adequacy.",
            "Single-area uniform load increase for ELCC; no regional allocation shares.",
            "EFC comparator is perfectly firm constant capacity with no outage.",
            "Risk matching supports deterministic EUE or LOLE event-periods only.",
            "No statistical significance stopping test is applied because deterministic metrics have no sampling standard error.",
            "Probabilistic PRAS/RTS-GMLC cross-validation is required before professional capacity-credit claims.",
        ]

    return CapacityCreditResult(
        method=request.method,
        screening_method=screening_method,
        risk_metric=request.risk_metric,
        risk_model=risk_model,
        target_risk=target_risk,
        lower_bound_mw=low,
        upper_bound_mw=high,
        estimate_mw=(low + high) / 2.0,
        bound_gap_mw=gap,
        iterations=history,
        converged_to_capacity_tolerance=converged,
        warnings=warnings,
        limitations=limitations,
    )
