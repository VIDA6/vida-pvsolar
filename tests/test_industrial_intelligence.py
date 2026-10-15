from datetime import datetime, timedelta, timezone

import pytest

from app.platform.energy_intelligence import EnergyProvenance
from app.platform.industrial import (
    IndustrialBalanceRequest,
    IndustrialCarrierFlow,
    RootCauseEvidence,
)
from app.services.industrial_intelligence import (
    assess_root_causes,
    derive_balance_imbalances,
    evaluate_industrial_balance,
)


def provenance(confidence='MEDIUM'):
    return EnergyProvenance(
        source='TEST FIXTURE',
        source_quality='USER_PROVIDED',
        confidence=confidence,
    )


def period():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    return start, start + timedelta(hours=24)


def test_multi_carrier_balance_keeps_energy_and_capacity_separate():
    start, end = period()
    result = evaluate_industrial_balance(
        IndustrialBalanceRequest(
            study_id='factory',
            scenario_id='base',
            period_start=start,
            period_end=end,
            flows=[
                IndustrialCarrierFlow(
                    flow_id='grid',
                    carrier='ELECTRICITY',
                    kind='PURCHASED',
                    energy_mwh=100,
                    capacity_mw=5,
                    provenance=provenance('HIGH'),
                ),
                IndustrialCarrierFlow(
                    flow_id='pv',
                    carrier='ELECTRICITY',
                    kind='ONSITE_GENERATED',
                    energy_mwh=20,
                    capacity_mw=2,
                    provenance=provenance('MEDIUM'),
                ),
                IndustrialCarrierFlow(
                    flow_id='elec-load',
                    carrier='ELECTRICITY',
                    kind='PROCESS_CONSUMPTION',
                    energy_mwh=140,
                    capacity_mw=8,
                    provenance=provenance('HIGH'),
                ),
                IndustrialCarrierFlow(
                    flow_id='gas-supply',
                    carrier='NATURAL_GAS',
                    kind='PURCHASED',
                    energy_mwh=200,
                    capacity_mw=15,
                    provenance=provenance('HIGH'),
                ),
                IndustrialCarrierFlow(
                    flow_id='gas-use',
                    carrier='NATURAL_GAS',
                    kind='PROCESS_CONSUMPTION',
                    energy_mwh=180,
                    capacity_mw=12,
                    provenance=provenance('HIGH'),
                ),
            ],
        )
    )

    elec = next(c for c in result.carriers if c.carrier == 'ELECTRICITY')
    gas = next(c for c in result.carriers if c.carrier == 'NATURAL_GAS')

    assert elec.energy_deficit_mwh == pytest.approx(20)
    assert elec.capacity_deficit_mw == pytest.approx(1)
    assert elec.capacity_margin_mw == pytest.approx(-1)
    assert elec.confidence == 'MEDIUM'

    assert gas.energy_deficit_mwh == 0
    assert gas.energy_surplus_mwh == pytest.approx(20)
    assert gas.capacity_margin_mw == pytest.approx(3)


def test_missing_capacity_never_becomes_zero_capacity():
    start, end = period()
    result = evaluate_industrial_balance(
        IndustrialBalanceRequest(
            study_id='factory',
            scenario_id='base',
            period_start=start,
            period_end=end,
            flows=[
                IndustrialCarrierFlow(
                    flow_id='steam-supply',
                    carrier='STEAM',
                    kind='ONSITE_GENERATED',
                    energy_mwh=50,
                    capacity_mw=None,
                    provenance=provenance(),
                ),
                IndustrialCarrierFlow(
                    flow_id='steam-use',
                    carrier='STEAM',
                    kind='UTILITY_CONSUMPTION',
                    energy_mwh=60,
                    capacity_mw=4,
                    provenance=provenance(),
                ),
            ],
        )
    )
    steam = result.carriers[0]
    assert steam.capacity_complete is False
    assert steam.capacity_margin_mw is None
    assert steam.capacity_deficit_mw is None
    assert 'STEAM_CAPACITY_INCOMPLETE' in result.warnings


def test_balance_deficits_map_to_normalized_taxonomy_only_when_supported():
    start, end = period()
    result = evaluate_industrial_balance(
        IndustrialBalanceRequest(
            study_id='factory',
            scenario_id='base',
            period_start=start,
            period_end=end,
            flows=[
                IndustrialCarrierFlow(
                    flow_id='grid',
                    carrier='ELECTRICITY',
                    kind='PURCHASED',
                    energy_mwh=90,
                    capacity_mw=5,
                    provenance=provenance(),
                ),
                IndustrialCarrierFlow(
                    flow_id='load',
                    carrier='ELECTRICITY',
                    kind='PROCESS_CONSUMPTION',
                    energy_mwh=120,
                    capacity_mw=7,
                    provenance=provenance(),
                ),
                IndustrialCarrierFlow(
                    flow_id='gas',
                    carrier='NATURAL_GAS',
                    kind='PURCHASED',
                    energy_mwh=50,
                    capacity_mw=4,
                    provenance=provenance(),
                ),
                IndustrialCarrierFlow(
                    flow_id='gas-use',
                    carrier='NATURAL_GAS',
                    kind='PROCESS_CONSUMPTION',
                    energy_mwh=70,
                    capacity_mw=4,
                    provenance=provenance(),
                ),
            ],
        )
    )
    findings = derive_balance_imbalances(result)
    kinds = {finding.deficit_type for finding in findings}

    assert 'ELECTRICITY_ENERGY_DEFICIT' in kinds
    assert 'ELECTRICITY_CAPACITY_DEFICIT' in kinds
    assert 'GAS_SUPPLY_DEFICIT' in kinds
    assert 'GAS_DELIVERABILITY_DEFICIT' not in kinds
    assert 'ELECTRICITY_RAMP_DEFICIT' not in kinds
    assert 'RESERVE_DEFICIT' not in kinds


def test_no_causal_evidence_returns_unattributed_instead_of_fabricated_cause():
    start, end = period()
    finding = derive_balance_imbalances(
        evaluate_industrial_balance(
            IndustrialBalanceRequest(
                study_id='factory',
                scenario_id='base',
                period_start=start,
                period_end=end,
                flows=[
                    IndustrialCarrierFlow(
                        flow_id='s',
                        carrier='ELECTRICITY',
                        kind='PURCHASED',
                        energy_mwh=50,
                        provenance=provenance(),
                    ),
                    IndustrialCarrierFlow(
                        flow_id='d',
                        carrier='ELECTRICITY',
                        kind='PROCESS_CONSUMPTION',
                        energy_mwh=60,
                        provenance=provenance(),
                    ),
                ],
            )
        )
    )[0]

    assessment = assess_root_causes(finding, [])
    assert assessment.attributions[0].cause == 'UNATTRIBUTED'
    assert assessment.unattributed_energy_mwh == pytest.approx(10)
    assert assessment.attribution_complete is False
    assert 'NO_ROOT_CAUSE_EVIDENCE' in assessment.warnings


def test_root_cause_attribution_can_remain_partial():
    start, end = period()
    finding = derive_balance_imbalances(
        evaluate_industrial_balance(
            IndustrialBalanceRequest(
                study_id='factory',
                scenario_id='base',
                period_start=start,
                period_end=end,
                flows=[
                    IndustrialCarrierFlow(
                        flow_id='s',
                        carrier='ELECTRICITY',
                        kind='PURCHASED',
                        energy_mwh=80,
                        provenance=provenance(),
                    ),
                    IndustrialCarrierFlow(
                        flow_id='d',
                        carrier='ELECTRICITY',
                        kind='PROCESS_CONSUMPTION',
                        energy_mwh=100,
                        provenance=provenance(),
                    ),
                ],
            )
        )
    )[0]
    assessment = assess_root_causes(
        finding,
        [
            RootCauseEvidence(
                evidence_id='e1',
                cause='CAPACITY_SHORTAGE',
                affected_finding_id=finding.finding_id,
                contribution_mwh=8,
                confidence='HIGH',
                source='operator event log',
            ),
            RootCauseEvidence(
                evidence_id='e2',
                cause='FUEL_SHORTAGE',
                affected_finding_id=finding.finding_id,
                contribution_mwh=5,
                confidence='MEDIUM',
                source='fuel nomination record',
            ),
        ],
    )

    assert assessment.attributed_energy_mwh == pytest.approx(13)
    assert assessment.unattributed_energy_mwh == pytest.approx(7)
    assert assessment.attribution_complete is False
    assert 'ROOT_CAUSE_ATTRIBUTION_INCOMPLETE' in assessment.warnings


def test_root_cause_attribution_cannot_exceed_observed_deficit():
    start, end = period()
    finding = derive_balance_imbalances(
        evaluate_industrial_balance(
            IndustrialBalanceRequest(
                study_id='factory',
                scenario_id='base',
                period_start=start,
                period_end=end,
                flows=[
                    IndustrialCarrierFlow(
                        flow_id='s',
                        carrier='ELECTRICITY',
                        kind='PURCHASED',
                        energy_mwh=90,
                        provenance=provenance(),
                    ),
                    IndustrialCarrierFlow(
                        flow_id='d',
                        carrier='ELECTRICITY',
                        kind='PROCESS_CONSUMPTION',
                        energy_mwh=100,
                        provenance=provenance(),
                    ),
                ],
            )
        )
    )[0]

    with pytest.raises(ValueError, match='exceeds deficit energy'):
        assess_root_causes(
            finding,
            [
                RootCauseEvidence(
                    evidence_id='e1',
                    cause='CAPACITY_SHORTAGE',
                    affected_finding_id=finding.finding_id,
                    contribution_mwh=11,
                    confidence='HIGH',
                    source='fixture',
                )
            ],
        )
