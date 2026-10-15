from datetime import datetime, timedelta, timezone
import math

import pytest
from hypothesis import given, settings, strategies as st

from app.platform.adequacy import (
    AdequacyStorageSpec,
    AdequacySupplySeries,
    DeterministicAdequacyRequest,
    StorageAdequacyRequest,
)
from app.platform.pinch import PinchAnalysisRequest, PinchStream
from app.services.adequacy import (
    evaluate_deterministic_adequacy,
    evaluate_storage_adequacy,
)
from app.services.pinch import evaluate_pinch_analysis


FINITE_POWER = st.floats(
    min_value=0.0,
    max_value=500.0,
    allow_nan=False,
    allow_infinity=False,
)
TIMESTEP = st.sampled_from([0.25, 0.5, 1.0, 2.0])


def adequacy_request(load, supply, timestep_hours):
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    timestamps = [
        start + timedelta(hours=timestep_hours * i)
        for i in range(len(load))
    ]
    return DeterministicAdequacyRequest(
        study_id="property.adequacy",
        scenario_id="base",
        timestamps=timestamps,
        load_mw=load,
        supply=[
            AdequacySupplySeries(
                asset_id="g1",
                available_mw=supply,
                source="HYPOTHESIS GENERATED TEST DATA",
            )
        ],
        timestep_hours=timestep_hours,
        timezone="UTC",
        input_source="HYPOTHESIS GENERATED TEST DATA",
    )


@settings(max_examples=60, deadline=None)
@given(
    pairs=st.lists(
        st.tuples(FINITE_POWER, FINITE_POWER),
        min_size=1,
        max_size=24,
    ),
    timestep_hours=TIMESTEP,
)
def test_deterministic_adequacy_preserves_energy_and_probability_invariants(
    pairs,
    timestep_hours,
):
    load = [float(item[0]) for item in pairs]
    supply = [float(item[1]) for item in pairs]
    result = evaluate_deterministic_adequacy(
        adequacy_request(load, supply, timestep_hours)
    )

    expected_deficits = [max(0.0, l - s) for l, s in zip(load, supply)]
    expected_energy = math.fsum(expected_deficits) * timestep_hours

    assert result.energy_deficit_mwh == pytest.approx(expected_energy, abs=1e-6)
    assert result.eue_mwh == pytest.approx(result.energy_deficit_mwh)
    assert 0.0 <= result.lolp_fraction <= 1.0
    assert result.lole_event_periods >= 0
    assert result.peak_deficit_mw >= 0
    assert result.deficit_duration_hours >= 0
    assert all(math.isfinite(float(value)) for value in (
        result.energy_deficit_mwh,
        result.eue_mwh,
        result.lolp_fraction,
        result.peak_deficit_mw,
        result.deficit_duration_hours,
    ))


@settings(max_examples=50, deadline=None)
@given(
    pairs=st.lists(
        st.tuples(FINITE_POWER, FINITE_POWER),
        min_size=1,
        max_size=16,
    ),
    timestep_hours=TIMESTEP,
    energy_mwh=st.floats(
        min_value=0.1,
        max_value=500.0,
        allow_nan=False,
        allow_infinity=False,
    ),
    power_mw=st.floats(
        min_value=0.0,
        max_value=250.0,
        allow_nan=False,
        allow_infinity=False,
    ),
    charge_efficiency=st.floats(
        min_value=0.5,
        max_value=1.0,
        allow_nan=False,
        allow_infinity=False,
    ),
    discharge_efficiency=st.floats(
        min_value=0.5,
        max_value=1.0,
        allow_nan=False,
        allow_infinity=False,
    ),
    initial_soc=st.floats(
        min_value=0.0,
        max_value=1.0,
        allow_nan=False,
        allow_infinity=False,
    ),
)
def test_storage_adequacy_preserves_soc_bounds_and_cannot_worsen_unserved_energy(
    pairs,
    timestep_hours,
    energy_mwh,
    power_mw,
    charge_efficiency,
    discharge_efficiency,
    initial_soc,
):
    load = [float(item[0]) for item in pairs]
    supply = [float(item[1]) for item in pairs]
    base = adequacy_request(load, supply, timestep_hours)
    storage = AdequacyStorageSpec(
        asset_id="b1",
        charge_capacity_mw=power_mw,
        discharge_capacity_mw=power_mw,
        energy_capacity_mwh=energy_mwh,
        charge_efficiency=charge_efficiency,
        discharge_efficiency=discharge_efficiency,
        soc_min=0.0,
        soc_max=1.0,
        initial_soc=initial_soc,
        availability=[True] * len(pairs),
        source="HYPOTHESIS GENERATED TEST DATA",
    )
    result = evaluate_storage_adequacy(
        StorageAdequacyRequest(base=base, storage=storage)
    )

    assert result.after_storage.energy_deficit_mwh <= (
        result.before_storage.energy_deficit_mwh + 1e-6
    )
    assert result.avoided_unserved_energy_mwh == pytest.approx(
        result.before_storage.energy_deficit_mwh
        - result.after_storage.energy_deficit_mwh,
        abs=1e-6,
    )
    assert result.conversion_loss_mwh >= -1e-9

    capacity = float(storage.effective_energy_capacity_mwh)
    for point in result.storage_points:
        assert -1e-9 <= float(point.soc) <= 1.0 + 1e-9
        assert -1e-7 <= float(point.stored_energy_mwh) <= capacity + 1e-6
        assert float(point.charge_input_mwh) >= -1e-9
        assert float(point.discharge_output_mwh) >= -1e-9
        assert all(math.isfinite(float(value)) for value in (
            point.soc,
            point.stored_energy_mwh,
            point.charge_input_mwh,
            point.discharge_output_mwh,
        ))


@settings(max_examples=60, deadline=None)
@given(
    hot_target=st.floats(
        min_value=280.0,
        max_value=500.0,
        allow_nan=False,
        allow_infinity=False,
    ),
    hot_delta=st.floats(
        min_value=1.0,
        max_value=200.0,
        allow_nan=False,
        allow_infinity=False,
    ),
    cold_supply=st.floats(
        min_value=250.0,
        max_value=450.0,
        allow_nan=False,
        allow_infinity=False,
    ),
    cold_delta=st.floats(
        min_value=1.0,
        max_value=200.0,
        allow_nan=False,
        allow_infinity=False,
    ),
    hot_cp=st.floats(
        min_value=0.05,
        max_value=20.0,
        allow_nan=False,
        allow_infinity=False,
    ),
    cold_cp=st.floats(
        min_value=0.05,
        max_value=20.0,
        allow_nan=False,
        allow_infinity=False,
    ),
    delta_t_min=st.floats(
        min_value=0.1,
        max_value=20.0,
        allow_nan=False,
        allow_infinity=False,
    ),
)
def test_pinch_heat_cascade_preserves_first_law_identity(
    hot_target,
    hot_delta,
    cold_supply,
    cold_delta,
    hot_cp,
    cold_cp,
    delta_t_min,
):
    request = PinchAnalysisRequest(
        study_id="property.pinch",
        delta_t_min_k=delta_t_min,
        delta_t_min_source="HYPOTHESIS GENERATED TEST DATA",
        streams=[
            PinchStream(
                stream_id="H1",
                stream_type="HOT",
                supply_temperature_k=hot_target + hot_delta,
                target_temperature_k=hot_target,
                heat_capacity_flow_kw_per_k=hot_cp,
                source="HYPOTHESIS GENERATED TEST DATA",
            ),
            PinchStream(
                stream_id="C1",
                stream_type="COLD",
                supply_temperature_k=cold_supply,
                target_temperature_k=cold_supply + cold_delta,
                heat_capacity_flow_kw_per_k=cold_cp,
                source="HYPOTHESIS GENERATED TEST DATA",
            ),
        ],
    )
    result = evaluate_pinch_analysis(request)

    assert result.minimum_hot_utility_kw >= 0
    assert result.minimum_cold_utility_kw >= 0
    assert result.maximum_heat_recovery_kw >= 0
    assert result.maximum_heat_recovery_kw <= (
        min(result.total_hot_duty_kw, result.total_cold_duty_kw) + 1e-6
    )
    assert result.energy_balance_residual_kw == pytest.approx(0.0, abs=1e-6)
    assert all(point.adjusted_cascade_kw >= 0 for point in result.cascade)

