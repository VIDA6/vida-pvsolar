from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from app.platform.adequacy import (
    AdequacySupplySeries,
    DeterministicAdequacyRequest,
)
from app.platform.capacity_credit import CapacityCreditRequest
from app.platform.energy_intelligence import (
    EnergyAsset,
    EnergyAssetPortfolio,
    EnergyProvenance,
)
from app.services.capacity_credit import evaluate_screening_capacity_credit


def adequacy(study_id, load, supply):
    ts = [datetime(2026, 1, 1, tzinfo=timezone.utc)]
    return DeterministicAdequacyRequest(
        study_id=study_id,
        scenario_id='base',
        timestamps=ts,
        load_mw=[load],
        supply=[
            AdequacySupplySeries(
                asset_id='g1',
                available_mw=[supply],
                source='TEST FIXTURE',
            )
        ],
        timestep_hours=1,
        timezone='UTC',
        input_source='TEST FIXTURE',
    )


def test_screening_elcc_matches_deterministic_eue_risk_boundary():
    # Baseline: 100 MW load, 90 MW supply => EUE = 10 MWh.
    # Augmented: 100 MW load, 110 MW supply.
    # Increasing augmented load by 20 MW restores EUE to 10 MWh.
    result = evaluate_screening_capacity_credit(
        CapacityCreditRequest(
            study_id='elcc',
            method='ELCC',
            risk_metric='EUE_MWH',
            baseline=adequacy('base', 100, 90),
            augmented=adequacy('aug', 100, 110),
            capacity_max_mw=50,
            capacity_tolerance_mw=0.01,
        )
    )

    assert result.target_risk == pytest.approx(10)
    assert result.lower_bound_mw <= 20 <= result.upper_bound_mw
    assert result.estimate_mw == pytest.approx(20, abs=0.02)
    assert result.converged_to_capacity_tolerance is True


def test_screening_efc_matches_firm_capacity_equivalence():
    # Baseline: 100 MW load, 90 MW supply.
    # Augmented: 100 MW supply and zero EUE.
    # 10 MW of perfectly firm comparator capacity is required.
    result = evaluate_screening_capacity_credit(
        CapacityCreditRequest(
            study_id='efc',
            method='EFC',
            risk_metric='EUE_MWH',
            baseline=adequacy('base', 100, 90),
            augmented=adequacy('aug', 100, 100),
            capacity_max_mw=30,
            capacity_tolerance_mw=0.01,
        )
    )

    assert result.target_risk == 0
    assert result.lower_bound_mw <= 10 <= result.upper_bound_mw
    assert result.estimate_mw == pytest.approx(10, abs=0.02)


def test_elcc_does_not_stop_at_zero_risk_plateau():
    # Target baseline EUE is zero. Augmented system has 20 MW spare capacity.
    # ELCC screening should find the edge of the zero-risk plateau, not the
    # first midpoint that happens to also have zero risk.
    result = evaluate_screening_capacity_credit(
        CapacityCreditRequest(
            study_id='elcc.zero',
            method='ELCC',
            risk_metric='EUE_MWH',
            baseline=adequacy('base', 100, 100),
            augmented=adequacy('aug', 100, 120),
            capacity_max_mw=40,
            capacity_tolerance_mw=0.01,
        )
    )
    assert result.estimate_mw == pytest.approx(20, abs=0.02)


def test_capacity_credit_reports_unbracketed_upper_bound():
    result = evaluate_screening_capacity_credit(
        CapacityCreditRequest(
            study_id='elcc.unbounded',
            method='ELCC',
            risk_metric='EUE_MWH',
            baseline=adequacy('base', 100, 100),
            augmented=adequacy('aug', 100, 150),
            capacity_max_mw=20,
            capacity_tolerance_mw=0.01,
        )
    )
    assert result.estimate_mw == pytest.approx(20)
    assert 'CAPACITY_MAX_DOES_NOT_BRACKET_TARGET_RISK' in result.warnings


def test_capacity_credit_requires_aligned_chronology():
    a = adequacy('a', 100, 90)
    b = adequacy('b', 100, 100).model_copy(
        update={'timezone': 'Asia/Baku'}
    )
    with pytest.raises(ValidationError, match='timezone must match'):
        CapacityCreditRequest(
            study_id='bad',
            method='ELCC',
            risk_metric='EUE_MWH',
            baseline=a,
            augmented=b,
            capacity_max_mw=20,
        )


def test_capacity_credit_is_explicitly_screening_not_pras_equivalence():
    result = evaluate_screening_capacity_credit(
        CapacityCreditRequest(
            study_id='screening',
            method='EFC',
            risk_metric='LOLE_EVENT_PERIODS',
            baseline=adequacy('base', 100, 90),
            augmented=adequacy('aug', 100, 100),
            capacity_max_mw=20,
            capacity_tolerance_mw=0.01,
        )
    )
    assert result.screening_method == 'deterministic_risk_matching_bisection_v1'
    assert any('SCREENING only' in item for item in result.limitations)
    assert any('PRAS/RTS-GMLC' in item for item in result.limitations)

def probabilistic_provenance():
    return EnergyProvenance(
        source='CAPACITY CREDIT ANALYTICAL FIXTURE',
        source_quality='USER_PROVIDED',
        confidence='MEDIUM',
    )


def probabilistic_system(study_id, solar_mw=0.0):
    ts = [datetime(2026, 1, 1, tzinfo=timezone.utc)]
    assets = [
        EnergyAsset(
            asset_id='thermal',
            asset_kind='GENERATION',
            technology='THERMAL',
            carrier='ELECTRICITY',
            installed_capacity_mw=100,
            forced_outage_rate=0.1,
            provenance=probabilistic_provenance(),
        )
    ]
    supply = [
        AdequacySupplySeries(
            asset_id='thermal',
            available_mw=[100],
            source='ANALYTICAL FIXTURE',
        )
    ]
    if solar_mw > 0:
        assets.append(
            EnergyAsset(
                asset_id='solar',
                asset_kind='GENERATION',
                technology='SOLAR_PV',
                carrier='ELECTRICITY',
                installed_capacity_mw=solar_mw,
                forced_outage_rate=0.0,
                provenance=probabilistic_provenance(),
            )
        )
        supply.append(
            AdequacySupplySeries(
                asset_id='solar',
                available_mw=[solar_mw],
                source='ANALYTICAL FIXTURE',
            )
        )

    portfolio = EnergyAssetPortfolio(
        portfolio_id=f'p.{study_id}',
        scenario_id='base',
        assets=assets,
    )
    return DeterministicAdequacyRequest(
        study_id=study_id,
        scenario_id='base',
        timestamps=ts,
        load_mw=[50],
        supply=supply,
        timestep_hours=1,
        timezone='UTC',
        portfolio=portfolio,
        input_source='ANALYTICAL FIXTURE',
    )


def test_exact_probabilistic_elcc_matches_hand_calculated_eue_boundary():
    # Baseline: 100 MW thermal, FOR=.1, load=50 MW.
    # EUE = .1 * 50 = 5 MWh.
    # Augmented adds deterministic 20 MW solar.
    # With x MW added load, outage-state deficit = 30 + x MW.
    # .1 * (30 + x) = 5 => x = 20 MW ELCC.
    result = evaluate_screening_capacity_credit(
        CapacityCreditRequest(
            study_id='elcc.prob',
            method='ELCC',
            risk_metric='EUE_MWH',
            risk_model='EXACT_PROBABILISTIC',
            baseline=probabilistic_system('base', solar_mw=0),
            augmented=probabilistic_system('aug', solar_mw=20),
            capacity_max_mw=50,
            capacity_tolerance_mw=0.01,
        )
    )

    assert result.risk_model == 'EXACT_PROBABILISTIC'
    assert (
        result.screening_method
        == 'exact_probabilistic_risk_matching_bisection_v1'
    )
    assert result.target_risk == pytest.approx(5.0)
    assert result.lower_bound_mw <= 20 <= result.upper_bound_mw
    assert result.estimate_mw == pytest.approx(20, abs=0.02)
    assert result.converged_to_capacity_tolerance is True
    assert 'EXACT_PROBABILISTIC_SMALL_FLEET_MODEL' in result.warnings


def test_exact_probabilistic_efc_matches_hand_calculated_firm_equivalence():
    # Augmented target EUE with 20 MW deterministic solar:
    # outage-state deficit = 30 MW, so EUE = 3 MWh.
    # Baseline + c MW perfect firm comparator has EUE=.1*(50-c).
    # Matching 3 MWh requires c=20 MW.
    result = evaluate_screening_capacity_credit(
        CapacityCreditRequest(
            study_id='efc.prob',
            method='EFC',
            risk_metric='EUE_MWH',
            risk_model='EXACT_PROBABILISTIC',
            baseline=probabilistic_system('base', solar_mw=0),
            augmented=probabilistic_system('aug', solar_mw=20),
            capacity_max_mw=50,
            capacity_tolerance_mw=0.01,
        )
    )

    assert result.target_risk == pytest.approx(3.0)
    assert result.lower_bound_mw <= 20 <= result.upper_bound_mw
    assert result.estimate_mw == pytest.approx(20, abs=0.02)


def test_probabilistic_capacity_credit_materially_differs_from_deterministic_case():
    baseline = probabilistic_system('base', solar_mw=0)
    augmented = probabilistic_system('aug', solar_mw=20)

    deterministic = evaluate_screening_capacity_credit(
        CapacityCreditRequest(
            study_id='elcc.det.compare',
            method='ELCC',
            risk_metric='EUE_MWH',
            risk_model='DETERMINISTIC',
            baseline=baseline,
            augmented=augmented,
            capacity_max_mw=100,
            capacity_tolerance_mw=0.01,
        )
    )
    probabilistic = evaluate_screening_capacity_credit(
        CapacityCreditRequest(
            study_id='elcc.prob.compare',
            method='ELCC',
            risk_metric='EUE_MWH',
            risk_model='EXACT_PROBABILISTIC',
            baseline=baseline,
            augmented=augmented,
            capacity_max_mw=100,
            capacity_tolerance_mw=0.01,
        )
    )

    # Deterministically, the augmented system has 120 MW available against
    # 50 MW load, so zero-EUE ELCC reaches the 70 MW spare-capacity edge.
    assert deterministic.estimate_mw == pytest.approx(70, abs=0.02)
    # With thermal FOR=.1, the outage-state EUE limits ELCC to 20 MW.
    assert probabilistic.estimate_mw == pytest.approx(20, abs=0.02)


def test_exact_probabilistic_capacity_credit_requires_explicit_portfolios():
    with pytest.raises(
        ValidationError,
        match='requires baseline and augmented portfolios',
    ):
        CapacityCreditRequest(
            study_id='bad.prob',
            method='ELCC',
            risk_metric='EUE_MWH',
            risk_model='EXACT_PROBABILISTIC',
            baseline=adequacy('base', 100, 90),
            augmented=adequacy('aug', 100, 110),
            capacity_max_mw=20,
        )

