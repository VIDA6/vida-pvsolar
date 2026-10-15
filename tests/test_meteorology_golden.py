from __future__ import annotations

import hashlib
import math
from datetime import datetime, timedelta, timezone

import pytest

from app.platform.meteorology import (
    AirDensityRequest,
    WindObservation,
)
from app.platform.thermal import PsychrometricStateRequest
from app.services.meteorology import (
    air_density,
    create_weather_provenance,
    fit_weibull_plot,
    wind_rose,
)
from app.services.thermophysical import evaluate_psychrometric_state


UTC = timezone.utc


def _obs(index: int, speed: float, direction: float) -> WindObservation:
    return WindObservation(
        timestamp=datetime(2026, 1, 1, tzinfo=UTC) + timedelta(hours=index),
        wind_speed_m_s=speed,
        wind_direction_deg=direction,
        source_reference_id=f"weather.synthetic.{index}",
    )


def test_m_g1_wind_rose_known_bin_frequencies_close_exactly():
    observations = [
        _obs(0, 5.0, 10.0),
        _obs(1, 6.0, 20.0),
        _obs(2, 4.0, 50.0),
        _obs(3, 7.0, 100.0),
        _obs(4, 8.0, 190.0),
        _obs(5, 9.0, 200.0),
        _obs(6, 3.0, 280.0),
        _obs(7, 0.0, 350.0),
    ]

    result = wind_rose(
        observations,
        direction_bins=8,
        calm_threshold_m_s=0.1,
    )

    assert result.observations == 8
    assert result.calm_count == 1
    assert result.calm_fraction == pytest.approx(1 / 8)
    assert result.closure_fraction == pytest.approx(1.0, abs=1e-12)

    counts = [item.count for item in result.bins]
    assert counts == [2, 1, 1, 0, 2, 0, 1, 0]

    frequencies = [item.frequency_fraction for item in result.bins]
    assert sum(frequencies) + result.calm_fraction == pytest.approx(
        1.0,
        abs=1e-12,
    )
    assert result.bins[0].mean_speed_m_s == pytest.approx(5.5)


def test_m_g1_direction_wrap_and_timestamp_contract():
    result = wind_rose(
        [
            _obs(0, 4.0, 0.0),
            _obs(1, 4.0, 359.999),
        ],
        direction_bins=4,
    )

    assert result.bins[0].count == 1
    assert result.bins[3].count == 1


def test_m_g2_weibull_recovers_known_synthetic_distribution():
    shape_true = 2.0
    scale_true = 8.0
    n = 40

    # Exact deterministic Weibull quantiles at the same median-rank plotting
    # positions used by the bounded Vida regression fit.
    speeds = []
    for index in range(1, n + 1):
        f = (index - 0.5) / n
        speeds.append(
            scale_true * (-math.log(1.0 - f)) ** (1.0 / shape_true)
        )

    result = fit_weibull_plot(speeds)

    assert result.shape_k == pytest.approx(shape_true, rel=1e-12)
    assert result.scale_lambda_m_s == pytest.approx(scale_true, rel=1e-12)
    assert result.r_squared == pytest.approx(1.0, abs=1e-12)
    assert result.sample_count == n
    assert any(
        "Empirical distribution" in item
        for item in result.limitations
    )


def test_m_g2_weibull_rejects_zero_calm_values_instead_of_modifying_them():
    with pytest.raises(
        ValueError,
        match="FINITE_POSITIVE_SPEEDS",
    ):
        fit_weibull_plot([0.0, 2.0, 3.0, 4.0])


def test_m_g3_humid_air_density_matches_coolprop_reference():
    request = AirDensityRequest(
        temperature_c=25.0,
        pressure_pa=101325.0,
        relative_humidity_fraction=0.5,
    )
    vida = air_density(request)

    reference = evaluate_psychrometric_state(
        PsychrometricStateRequest(
            dry_bulb_temperature_k=298.15,
            relative_humidity_fraction=0.5,
            pressure_pa=101325.0,
            source="M-G3 COOLPROP REFERENCE",
        )
    )

    # CoolProp returns specific volume per kg dry air and humidity ratio
    # kg_water/kg_dry_air. Convert to kg moist air per m3.
    reference_density = (
        1.0 + reference.humidity_ratio_kg_water_per_kg_dry_air
    ) / reference.specific_volume_m3_per_kg_dry_air

    assert vida.density_kg_m3 == pytest.approx(
        reference_density,
        rel=0.002,
    )
    assert vida.water_vapor_partial_pressure_pa > 0
    assert vida.dry_air_partial_pressure_pa < request.pressure_pa


def test_m_g3_dry_air_known_reference_case():
    result = air_density(
        AirDensityRequest(
            temperature_c=15.0,
            pressure_pa=101325.0,
            relative_humidity_fraction=0.0,
        )
    )

    # Standard-atmosphere dry-air density near 15 C and 1 atm.
    assert result.density_kg_m3 == pytest.approx(
        1.225,
        rel=0.001,
    )


def test_m_g4_provider_provenance_retains_identity_period_and_hashes():
    raw = {
        "provider": "FIXED_PROVIDER",
        "dataset": "SYNTHETIC_HOURLY",
        "version": "2026.1",
        "rows": [{"t": "2026-01-01T00:00:00Z", "wind": 5.0}],
    }
    normalized = [
        {
            "timestamp": "2026-01-01T00:00:00+00:00",
            "wind_speed_m_s": 5.0,
        }
    ]

    provenance = create_weather_provenance(
        provenance_id="weather.provenance.mg4",
        provider="FIXED_PROVIDER",
        dataset="SYNTHETIC_HOURLY",
        dataset_version="2026.1",
        latitude_deg=35.7,
        longitude_deg=51.4,
        timezone_name="UTC",
        period_start=datetime(2026, 1, 1, tzinfo=UTC),
        period_end=datetime(2026, 1, 2, tzinfo=UTC),
        resolution="1h",
        retrieved_at=datetime(2026, 10, 6, tzinfo=UTC),
        transformations=[
            "rename wind -> wind_speed_m_s",
            "normalize timestamps to ISO-8601 UTC",
        ],
        raw_payload=raw,
        normalized_payload=normalized,
    )

    assert provenance.provider == "FIXED_PROVIDER"
    assert provenance.dataset == "SYNTHETIC_HOURLY"
    assert provenance.dataset_version == "2026.1"
    assert provenance.latitude_deg == pytest.approx(35.7)
    assert provenance.longitude_deg == pytest.approx(51.4)
    assert provenance.timezone == "UTC"
    assert provenance.resolution == "1h"
    assert provenance.period_start.isoformat() == "2026-01-01T00:00:00+00:00"
    assert provenance.period_end.isoformat() == "2026-01-02T00:00:00+00:00"
    assert len(provenance.transformations) == 2
    assert len(provenance.raw_payload_sha256) == 64
    assert len(provenance.normalized_payload_sha256) == 64
    assert provenance.raw_payload_sha256 != provenance.normalized_payload_sha256


def test_m_g4_hashes_are_deterministic_for_semantically_equal_dicts():
    common = dict(
        provenance_id="weather.provenance.hash",
        provider="P",
        dataset="D",
        dataset_version="1",
        latitude_deg=0.0,
        longitude_deg=0.0,
        timezone_name="UTC",
        period_start=datetime(2026, 1, 1, tzinfo=UTC),
        period_end=datetime(2026, 1, 2, tzinfo=UTC),
        resolution="1h",
        retrieved_at=datetime(2026, 10, 6, tzinfo=UTC),
        transformations=[],
        normalized_payload={"rows": [1, 2, 3]},
    )

    first = create_weather_provenance(
        **common,
        raw_payload={"b": 2, "a": 1},
    )
    second = create_weather_provenance(
        **common,
        raw_payload={"a": 1, "b": 2},
    )

    assert first.raw_payload_sha256 == second.raw_payload_sha256
