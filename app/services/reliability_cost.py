"""Reliability interruption-cost methods with explicit evidence gates."""
from __future__ import annotations

from ..platform.reliability_cost import (
    ReliabilityCostRequest,
    ReliabilityCostResult,
)


def _context_warnings(request: ReliabilityCostRequest) -> list[str]:
    warnings: list[str] = []
    context = request.context

    if (
        context.customer_type is None
        and context.industry is None
        and context.process is None
    ):
        warnings.append("CUSTOMER_SECTOR_CONTEXT_UNKNOWN")

    if request.price_base_year is None:
        warnings.append("PRICE_BASE_YEAR_MISSING")

    if (
        request.user_supplied_voll_per_mwh is not None
        and request.user_supplied_voll_data_quality == "UNVERIFIED"
    ):
        warnings.append("USER_SUPPLIED_VOLL_DATA_UNVERIFIED")

    if request.user_supplied_voll_per_mwh == 0:
        warnings.append("ZERO_VOLL_SUPPLIED")

    return warnings


def _annualized_if_defensible(
    *,
    expected_cost: float | None,
    method: str,
    request: ReliabilityCostRequest,
) -> float | None:
    if expected_cost is None:
        return None
    if (
        method in {"EENS_X_VOLL", "EENS_X_EVENT_DERIVED_EFFECTIVE_VALUE"}
        and request.expected_unserved_energy_basis == "ANNUAL"
    ):
        return expected_cost
    if (
        method == "PROBABILITY_X_EVENT_COST"
        and request.interruption_event_probability_basis == "ANNUAL"
    ):
        return expected_cost
    return None


def _select_expected_cost_from_voll(
    request: ReliabilityCostRequest,
    *,
    event_cost: float,
    voll: float,
) -> tuple[float | None, str, list[str]]:
    warnings: list[str] = []
    has_eens = request.expected_unserved_energy_mwh is not None
    has_probability = request.interruption_event_probability is not None

    if has_eens and has_probability:
        warnings.append(
            "EXPECTED_COST_METHOD_AMBIGUOUS_EENS_AND_EVENT_PROBABILITY_SUPPLIED"
        )
        return None, "NONE", warnings

    if has_eens:
        expected = float(request.expected_unserved_energy_mwh) * voll
        return expected, "EENS_X_VOLL", warnings

    if has_probability:
        expected = float(request.interruption_event_probability) * event_cost
        return expected, "PROBABILITY_X_EVENT_COST", warnings

    return None, "NONE", warnings


def evaluate_reliability_cost(
    request: ReliabilityCostRequest,
) -> ReliabilityCostResult:
    warnings = _context_warnings(request)

    if request.user_supplied_voll_per_mwh is not None:
        value = float(request.user_supplied_voll_per_mwh)
        event_cost = float(request.unserved_energy_mwh) * value
        expected, method, expected_warnings = _select_expected_cost_from_voll(
            request,
            event_cost=event_cost,
            voll=value,
        )
        warnings.extend(expected_warnings)

        annualized = _annualized_if_defensible(
            expected_cost=expected,
            method=method,
            request=request,
        )
        if expected is not None and annualized is None:
            warnings.append(
                "EXPECTED_INTERRUPTION_COST_NOT_ANNUALIZED_WITHOUT_ANNUAL_BASIS"
            )

        duration_specific = (
            event_cost
            if request.context.interruption_duration_hours is not None
            else None
        )

        return ReliabilityCostResult(
            study_id=request.study_id,
            status="USER_SUPPLIED_VOLL",
            currency=request.currency,
            price_base_year=request.price_base_year,
            cost_of_unserved_energy=event_cost,
            event_cost=event_cost,
            duration_specific_loss=duration_specific,
            effective_voll_per_mwh=value,
            expected_interruption_cost=expected,
            expected_interruption_cost_method=method,
            annualized_expected_cost=annualized,
            method_source=request.user_supplied_voll_source,
            confidence=request.user_supplied_voll_confidence,
            data_quality=request.user_supplied_voll_data_quality,
            provenance={
                "method": "USER_SUPPLIED_VOLL",
                "source": request.user_supplied_voll_source,
                "currency": request.currency,
                "price_base_year": request.price_base_year,
                "customer_type": request.context.customer_type,
                "industry": request.context.industry,
                "process": request.context.process,
            },
            warnings=warnings,
            limitations=[
                "The VOLL value is caller supplied and is not a universal Vida default.",
                "Applicability to customer type, industry, process and interruption "
                "duration remains the caller's evidence responsibility.",
                "Cost of unserved energy is calculated as event unserved MWh times "
                "the supplied currency/MWh VOLL.",
                "Expected interruption cost uses either EENS x VOLL or probability "
                "x event cost; the two methods are never silently mixed.",
                "Annualized expected cost is emitted only when the corresponding "
                "EENS or probability basis is explicitly ANNUAL.",
            ],
        )

    if request.production_impact is not None:
        impact = request.production_impact
        if impact.energy_deficit_mwh <= 0:
            warnings.append(
                "PRODUCTION_IMPACT_HAS_NO_POSITIVE_ENERGY_DEFICIT"
            )
            effective = None
        else:
            effective = (
                float(impact.total_economic_loss)
                / float(impact.energy_deficit_mwh)
            )

        event_cost = float(impact.total_economic_loss)
        expected = None
        method = "NONE"

        if request.interruption_event_probability is not None:
            expected = (
                float(request.interruption_event_probability) * event_cost
            )
            method = "PROBABILITY_X_EVENT_COST"
        elif (
            request.expected_unserved_energy_mwh is not None
            and effective is not None
        ):
            if request.allow_event_value_extrapolation_to_eens:
                expected = (
                    float(request.expected_unserved_energy_mwh) * effective
                )
                method = "EENS_X_EVENT_DERIVED_EFFECTIVE_VALUE"
                warnings.append(
                    "EVENT_SPECIFIC_VALUE_EXTRAPOLATED_TO_EXPECTED_UNSERVED_ENERGY"
                )
            else:
                warnings.append(
                    "EXPECTED_INTERRUPTION_COST_NOT_EXTRAPOLATED_WITHOUT_EXPLICIT_PERMISSION"
                )

        annualized = _annualized_if_defensible(
            expected_cost=expected,
            method=method,
            request=request,
        )
        if expected is not None and annualized is None:
            warnings.append(
                "EXPECTED_INTERRUPTION_COST_NOT_ANNUALIZED_WITHOUT_ANNUAL_BASIS"
            )

        return ReliabilityCostResult(
            study_id=request.study_id,
            status="PRODUCTION_IMPACT_DERIVED",
            currency=request.currency,
            price_base_year=request.price_base_year,
            cost_of_unserved_energy=event_cost,
            event_cost=event_cost,
            duration_specific_loss=event_cost,
            effective_voll_per_mwh=effective,
            expected_interruption_cost=expected,
            expected_interruption_cost_method=method,
            annualized_expected_cost=annualized,
            method_source=impact.source,
            confidence="MEDIUM",
            data_quality="USER_PROVIDED",
            provenance={
                "method": "PRODUCTION_IMPACT_DERIVED",
                "source": impact.source,
                "currency": request.currency,
                "price_base_year": request.price_base_year,
                "economic_value_basis": impact.economic_value_basis,
                "mapping_method": impact.mapping_method,
                "energy_deficit_mwh": float(impact.energy_deficit_mwh),
                "deficit_duration_hours": float(impact.deficit_duration_hours),
            },
            warnings=warnings,
            limitations=[
                "This is an event-specific effective interruption value derived "
                "from explicit production-impact economics, not a universal VOLL.",
                "Event-specific values are not extrapolated to EENS unless the "
                "caller explicitly permits that assumption.",
                "Lost revenue is not converted automatically to economic loss; "
                "the production-impact economic value basis is preserved.",
                "Annualized expected cost is emitted only when an annual EENS or "
                "annual event-probability basis is explicit.",
            ],
        )

    return ReliabilityCostResult(
        study_id=request.study_id,
        status="DATA_METHOD_GAP",
        currency=request.currency,
        price_base_year=request.price_base_year,
        confidence="UNKNOWN",
        data_quality="UNVERIFIED",
        provenance={
            "method": "DATA_METHOD_GAP",
            "currency": request.currency,
            "price_base_year": request.price_base_year,
        },
        warnings=[
            *warnings,
            "NO_CREDIBLE_INTERRUPTION_COST_METHOD_OR_VALUE_SUPPLIED",
        ],
        limitations=[
            "Vida does not create a universal VOLL/CENS value.",
            "Provide a sourced customer/industry/process-specific interruption "
            "cost value or an explicit production-impact model.",
            "No monetary interruption result is fabricated when the evidence "
            "method is missing.",
        ],
    )
