"""Vida-owned industrial carrier balance and evidence-based deficit attribution."""
from __future__ import annotations

import math

from ..platform.industrial import (
    CarrierBalance,
    ImbalanceFinding,
    IndustrialBalanceRequest,
    IndustrialBalanceResult,
    RootCauseAssessment,
    RootCauseEvidence,
)


_SUPPLY_KINDS = {'PURCHASED', 'ONSITE_GENERATED', 'IMPORT', 'STORAGE_DISCHARGE'}
_DEMAND_KINDS = {
    'PROCESS_CONSUMPTION',
    'UTILITY_CONSUMPTION',
    'EXPORT',
    'STORAGE_CHARGE',
    'LOSS',
}


def _aggregate_confidence(flows) -> str:
    levels = {flow.provenance.confidence for flow in flows}
    if not levels:
        return 'UNKNOWN'
    if 'LOW' in levels:
        return 'LOW'
    if 'UNKNOWN' in levels:
        return 'UNKNOWN'
    if levels == {'HIGH'}:
        return 'HIGH'
    return 'MEDIUM'


def evaluate_industrial_balance(
    request: IndustrialBalanceRequest,
) -> IndustrialBalanceResult:
    carriers = sorted({flow.carrier for flow in request.flows})
    results: list[CarrierBalance] = []
    warnings: list[str] = []

    for carrier in carriers:
        flows = [flow for flow in request.flows if flow.carrier == carrier]
        supply_flows = [flow for flow in flows if flow.kind in _SUPPLY_KINDS]
        demand_flows = [flow for flow in flows if flow.kind in _DEMAND_KINDS]

        supply_energy = math.fsum(float(flow.energy_mwh) for flow in supply_flows)
        demand_energy = math.fsum(float(flow.energy_mwh) for flow in demand_flows)
        net_energy = supply_energy - demand_energy

        capacity_complete = all(flow.capacity_mw is not None for flow in flows)
        supply_capacity = math.fsum(
            float(flow.capacity_mw)
            for flow in supply_flows
            if flow.capacity_mw is not None
        )
        demand_capacity = math.fsum(
            float(flow.capacity_mw)
            for flow in demand_flows
            if flow.capacity_mw is not None
        )
        capacity_margin = supply_capacity - demand_capacity if capacity_complete else None
        capacity_deficit = (
            max(demand_capacity - supply_capacity, 0.0)
            if capacity_complete
            else None
        )
        if not capacity_complete:
            warnings.append(f'{carrier}_CAPACITY_INCOMPLETE')

        results.append(
            CarrierBalance(
                carrier=carrier,
                supply_energy_mwh=supply_energy,
                demand_energy_mwh=demand_energy,
                net_energy_mwh=net_energy,
                energy_deficit_mwh=max(-net_energy, 0.0),
                energy_surplus_mwh=max(net_energy, 0.0),
                known_supply_capacity_mw=supply_capacity,
                known_demand_capacity_mw=demand_capacity,
                capacity_complete=capacity_complete,
                capacity_margin_mw=capacity_margin,
                capacity_deficit_mw=capacity_deficit,
                confidence=_aggregate_confidence(flows),
                source_flow_ids=[flow.flow_id for flow in flows],
            )
        )

    return IndustrialBalanceResult(
        study_id=request.study_id,
        scenario_id=request.scenario_id,
        period_start=request.period_start,
        period_end=request.period_end,
        carriers=results,
        warnings=sorted(set(warnings)),
        limitations=[
            'All energy values must already be expressed on a consistent MWh-equivalent basis per carrier.',
            'No conversion between gas volume, fuel mass, steam mass, enthalpy and MWh is invented.',
            'Aggregate period energy balance does not replace chronological adequacy or network deliverability analysis.',
        ],
    )


def derive_balance_imbalances(
    balance: IndustrialBalanceResult,
) -> list[ImbalanceFinding]:
    findings: list[ImbalanceFinding] = []
    duration_hours = (
        balance.period_end - balance.period_start
    ).total_seconds() / 3600.0

    for carrier in balance.carriers:
        if carrier.energy_deficit_mwh > 0:
            if carrier.carrier == 'ELECTRICITY':
                deficit_type = 'ELECTRICITY_ENERGY_DEFICIT'
            elif carrier.carrier == 'NATURAL_GAS':
                deficit_type = 'GAS_SUPPLY_DEFICIT'
            elif carrier.carrier == 'STEAM':
                deficit_type = 'THERMAL_DEFICIT'
            elif carrier.carrier in {'HEAT', 'COOLING'}:
                deficit_type = 'THERMAL_DEFICIT'
            else:
                deficit_type = 'FUEL_SECURITY_DEFICIT'
            findings.append(
                ImbalanceFinding(
                    finding_id=f'{balance.study_id}.{carrier.carrier}.energy',
                    deficit_type=deficit_type,
                    carrier=carrier.carrier,
                    period_start=balance.period_start,
                    period_end=balance.period_end,
                    energy_mwh=carrier.energy_deficit_mwh,
                    duration_hours=duration_hours,
                    confidence=carrier.confidence,
                    source_data=carrier.source_flow_ids,
                    explanation=(
                        f'{carrier.carrier} demand exceeds explicitly accounted supply '
                        f'by {carrier.energy_deficit_mwh:.6g} MWh over the study period.'
                    ),
                )
            )

        if carrier.capacity_complete and (carrier.capacity_deficit_mw or 0) > 0:
            if carrier.carrier == 'ELECTRICITY':
                deficit_type = 'ELECTRICITY_CAPACITY_DEFICIT'
            elif carrier.carrier == 'STEAM':
                deficit_type = 'STEAM_CAPACITY_DEFICIT'
            elif carrier.carrier in {'HEAT', 'COOLING'}:
                deficit_type = 'THERMAL_DEFICIT'
            elif carrier.carrier == 'NATURAL_GAS':
                deficit_type = 'GAS_SUPPLY_DEFICIT'
            else:
                deficit_type = 'FUEL_SECURITY_DEFICIT'
            findings.append(
                ImbalanceFinding(
                    finding_id=f'{balance.study_id}.{carrier.carrier}.capacity',
                    deficit_type=deficit_type,
                    carrier=carrier.carrier,
                    period_start=balance.period_start,
                    period_end=balance.period_end,
                    magnitude_mw=carrier.capacity_deficit_mw,
                    confidence=carrier.confidence,
                    source_data=carrier.source_flow_ids,
                    explanation=(
                        f'{carrier.carrier} known demand capacity exceeds known supply '
                        f'capacity by {carrier.capacity_deficit_mw:.6g} MW.'
                    ),
                )
            )

    return findings


def assess_root_causes(
    finding: ImbalanceFinding,
    evidence: list[RootCauseEvidence],
) -> RootCauseAssessment:
    relevant = [
        item for item in evidence
        if item.affected_finding_id == finding.finding_id
    ]
    warnings: list[str] = []
    if not relevant:
        unattributed = RootCauseEvidence(
            evidence_id=f'{finding.finding_id}.unattributed',
            cause='UNATTRIBUTED',
            affected_finding_id=finding.finding_id,
            contribution_mw=finding.magnitude_mw,
            contribution_mwh=finding.energy_mwh,
            confidence='UNKNOWN',
            source='No causal evidence supplied',
        )
        return RootCauseAssessment(
            finding_id=finding.finding_id,
            attributions=[unattributed],
            attributed_energy_mwh=0.0 if finding.energy_mwh is not None else None,
            unattributed_energy_mwh=finding.energy_mwh,
            attribution_complete=False,
            warnings=['NO_ROOT_CAUSE_EVIDENCE'],
        )

    attributed_energy = None
    unattributed_energy = None
    complete = False
    if finding.energy_mwh is not None:
        contributions = [
            item.contribution_mwh for item in relevant
            if item.contribution_mwh is not None
        ]
        attributed_energy = math.fsum(float(v) for v in contributions)
        if attributed_energy > finding.energy_mwh + 1e-9:
            raise ValueError('Root-cause energy attribution exceeds deficit energy')
        unattributed_energy = max(finding.energy_mwh - attributed_energy, 0.0)
        complete = (
            len(contributions) == len(relevant)
            and unattributed_energy <= 1e-9
        )
        if unattributed_energy > 1e-9:
            warnings.append('ROOT_CAUSE_ATTRIBUTION_INCOMPLETE')

    return RootCauseAssessment(
        finding_id=finding.finding_id,
        attributions=relevant,
        attributed_energy_mwh=attributed_energy,
        unattributed_energy_mwh=unattributed_energy,
        attribution_complete=complete,
        warnings=warnings,
    )
