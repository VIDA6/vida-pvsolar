"""Industrial production-impact and avoided-loss economics."""
from __future__ import annotations

import math

from ..platform.production_impact import (
    ImpactAvoidanceFinanceRequest,
    ImpactAvoidanceFinanceResult,
    ProductionImpactRequest,
    ProductionImpactResult,
)
from ..platform.professional import LifecycleCostInput, lifecycle_cost
from .finance_common import irr, payback


def evaluate_production_impact(
    request: ProductionImpactRequest,
) -> ProductionImpactResult:
    transition_hours = (
        float(request.additional_shutdown_hours)
        + float(request.restart_time_hours)
    )
    total_downtime = float(request.deficit_duration_hours) + transition_hours
    fraction = float(request.affected_production_fraction)
    warnings: list[str] = []

    if request.mapping_method == "DOWNTIME_RATE":
        lost_units = (
            total_downtime
            * float(request.production_rate_units_per_hour)
            * fraction
        )
    elif request.mapping_method == "ENERGY_INTENSITY":
        lost_units = (
            float(request.energy_deficit_mwh)
            / float(request.energy_intensity_mwh_per_unit)
            * fraction
        )
        if transition_hours > 0:
            if request.production_rate_units_per_hour is not None:
                lost_units += (
                    transition_hours
                    * float(request.production_rate_units_per_hour)
                    * fraction
                )
            else:
                warnings.append(
                    "TRANSITION_PRODUCTION_LOSS_NOT_QUANTIFIED"
                )
    else:
        lost_units = (
            float(request.user_supplied_lost_production_units) * fraction
        )
        if transition_hours > 0:
            warnings.append(
                "USER_SUPPLIED_LOST_PRODUCTION_ASSUMED_TO_COVER_EVENT_SCOPE"
            )

    production_loss = lost_units * float(request.economic_value_per_unit)
    scrap_loss = (
        float(request.scrap_units) * float(request.scrap_cost_per_unit)
    )
    extra_downtime_cost = (
        total_downtime * float(request.additional_downtime_cost_per_hour)
    )
    if request.additional_downtime_cost_per_hour > 0:
        warnings.append(
            "ADDITIONAL_DOWNTIME_COST_MAY_OVERLAP_PRODUCTION_LOSS_VALUE"
        )

    total_loss = math.fsum(
        [
            production_loss,
            scrap_loss,
            float(request.restart_cost),
            extra_downtime_cost,
        ]
    )
    cost_per_mwh = (
        total_loss / float(request.energy_deficit_mwh)
        if request.energy_deficit_mwh > 0
        else None
    )

    return ProductionImpactResult(
        study_id=request.study_id,
        carrier=request.carrier,
        mapping_method=request.mapping_method,
        energy_deficit_mwh=request.energy_deficit_mwh,
        deficit_duration_hours=request.deficit_duration_hours,
        total_downtime_hours=total_downtime,
        lost_production_units=lost_units,
        production_loss_value=production_loss,
        scrap_loss_value=scrap_loss,
        restart_cost=request.restart_cost,
        additional_downtime_cost=extra_downtime_cost,
        total_economic_loss=total_loss,
        cost_per_deficit_mwh=cost_per_mwh,
        economic_value_basis=request.economic_value_basis,
        currency=request.currency,
        source=request.source,
        warnings=warnings,
        limitations=[
            "Economic values, production rate/intensity, scrap and restart costs "
            "are caller supplied; Vida does not invent plant economics.",
            "CONTRIBUTION_MARGIN is preferred when estimating incremental lost "
            "economic contribution; GROSS_PRODUCT_VALUE can overstate economic loss.",
            "Aggregate event mapping does not replace process-dynamic simulation.",
            "No cascading process dependency, inventory buffering or restart "
            "sequence is inferred unless explicitly represented by caller inputs.",
        ],
    )


def evaluate_impact_avoidance_economics(
    request: ImpactAvoidanceFinanceRequest,
) -> ImpactAvoidanceFinanceResult:
    event = request.event_impact
    baseline_annual_loss = (
        float(event.total_economic_loss)
        * float(request.annual_event_frequency)
    )
    residual_annual_loss = (
        baseline_annual_loss
        * float(request.residual_economic_loss_fraction)
    )
    annual_avoided_loss = baseline_annual_loss - residual_annual_loss

    baseline_cost = lifecycle_cost(
        LifecycleCostInput(
            currency=event.currency,
            project_life_years=request.project_life_years,
            discount_rate=request.discount_rate,
            initial_capex=0.0,
            annual_opex=baseline_annual_loss,
            opex_escalation_fraction=request.annual_escalation_fraction,
            source=request.source,
        )
    )
    intervention_cost = lifecycle_cost(
        LifecycleCostInput(
            currency=event.currency,
            project_life_years=request.project_life_years,
            discount_rate=request.discount_rate,
            initial_capex=request.intervention_capex,
            annual_opex=(
                residual_annual_loss
                + float(request.intervention_annual_opex)
            ),
            opex_escalation_fraction=request.annual_escalation_fraction,
            replacements=request.replacements,
            decommissioning_cost=request.decommissioning_cost,
            salvage_value=request.salvage_value,
            source=request.source,
        )
    )
    project_cost = lifecycle_cost(
        LifecycleCostInput(
            currency=event.currency,
            project_life_years=request.project_life_years,
            discount_rate=request.discount_rate,
            initial_capex=request.intervention_capex,
            annual_opex=request.intervention_annual_opex,
            opex_escalation_fraction=request.annual_escalation_fraction,
            replacements=request.replacements,
            decommissioning_cost=request.decommissioning_cost,
            salvage_value=request.salvage_value,
            source=request.source,
        )
    )

    replacements = {}
    for replacement in request.replacements:
        replacements[replacement.year] = (
            replacements.get(replacement.year, 0.0)
            + float(replacement.cost)
        )

    flows = [-float(request.intervention_capex)]
    discounted = [-float(request.intervention_capex)]
    for year in range(1, request.project_life_years + 1):
        escalation = (1 + request.annual_escalation_fraction) ** (year - 1)
        avoided = annual_avoided_loss * escalation
        opex = float(request.intervention_annual_opex) * escalation
        flow = avoided - opex - replacements.get(year, 0.0)
        if year == request.project_life_years:
            flow -= float(request.decommissioning_cost)
            flow += float(request.salvage_value)
        flows.append(flow)
        discounted.append(flow / ((1 + request.discount_rate) ** year))

    incremental_npv = math.fsum(discounted)
    lifecycle_delta = (
        float(baseline_cost["discounted_lifecycle_cost"])
        - float(intervention_cost["discounted_lifecycle_cost"])
    )
    if abs(incremental_npv - lifecycle_delta) > 1e-7 * max(
        1.0, abs(incremental_npv), abs(lifecycle_delta)
    ):
        raise RuntimeError(
            "Finance reconciliation failed: incremental NPV does not match "
            "baseline/intervention lifecycle-cost difference"
        )

    irr_value, irr_reason = irr(flows)

    avoided_deficit = None
    cost_per_avoided_deficit = None
    if request.residual_energy_deficit_fraction is not None:
        avoided_deficit = (
            float(event.energy_deficit_mwh)
            * float(request.annual_event_frequency)
            * (1 - float(request.residual_energy_deficit_fraction))
        )
        if avoided_deficit > 0:
            discounted_quantity = math.fsum(
                avoided_deficit / ((1 + request.discount_rate) ** year)
                for year in range(1, request.project_life_years + 1)
            )
            if discounted_quantity > 0:
                cost_per_avoided_deficit = (
                    float(project_cost["discounted_lifecycle_cost"])
                    / discounted_quantity
                )

    avoided_downtime = None
    cost_per_avoided_downtime = None
    if request.residual_downtime_fraction is not None:
        avoided_downtime = (
            float(event.total_downtime_hours)
            * float(request.annual_event_frequency)
            * (1 - float(request.residual_downtime_fraction))
        )
        if avoided_downtime > 0:
            discounted_hours = math.fsum(
                avoided_downtime / ((1 + request.discount_rate) ** year)
                for year in range(1, request.project_life_years + 1)
            )
            if discounted_hours > 0:
                cost_per_avoided_downtime = (
                    float(project_cost["discounted_lifecycle_cost"])
                    / discounted_hours
                )

    warnings: list[str] = []
    if event.economic_value_basis == "GROSS_PRODUCT_VALUE":
        warnings.append(
            "GROSS_PRODUCT_VALUE_MAY_OVERSTATE_INCREMENTAL_ECONOMIC_LOSS"
        )

    return ImpactAvoidanceFinanceResult(
        study_id=request.study_id,
        currency=event.currency,
        baseline_annual_impact_loss=baseline_annual_loss,
        residual_annual_impact_loss=residual_annual_loss,
        annual_avoided_impact_loss=annual_avoided_loss,
        baseline_discounted_lifecycle_cost=baseline_cost[
            "discounted_lifecycle_cost"
        ],
        intervention_discounted_lifecycle_cost=intervention_cost[
            "discounted_lifecycle_cost"
        ],
        intervention_project_discounted_lifecycle_cost=project_cost[
            "discounted_lifecycle_cost"
        ],
        incremental_npv=incremental_npv,
        irr=irr_value,
        irr_diagnostic=irr_reason,
        simple_payback_years=payback(flows),
        discounted_payback_years=payback(discounted),
        incremental_cashflows=flows,
        discounted_incremental_cashflows=discounted,
        annual_avoided_deficit_mwh=avoided_deficit,
        cost_per_avoided_deficit_mwh=cost_per_avoided_deficit,
        annual_avoided_downtime_hours=avoided_downtime,
        cost_per_avoided_downtime_hour=cost_per_avoided_downtime,
        warnings=warnings,
        limitations=[
            "Avoided-loss economics uses the existing Vida discounted lifecycle "
            "cost engine and shared IRR/payback math.",
            "One annual escalation rate is applied consistently to avoided impact "
            "loss and intervention annual OPEX in this screening bridge.",
            "Residual economic loss, residual energy deficit and residual downtime "
            "are separate inputs; one is never inferred from another.",
            "No tax, debt, FX, inflation consistency, tariff forecast or probability "
            "of future events is invented.",
        ],
    )
