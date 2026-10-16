from __future__ import annotations

from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from app.platform.tracker_bifacial import (
    BifacialIrradianceInput,
    NearShadingAdjustmentInput,
    SingleAxisTrackerInput,
    TrackerBifacialInput,
)
from app.services.tracker_bifacial import (
    apply_near_shading,
    bifacial_infinite_sheds,
    single_axis_tracker,
    tracker_bifacial,
)


def base_bifacial(**updates):
    raw = dict(
        surface_tilt_deg=25,
        surface_azimuth_deg=180,
        solar_zenith_deg=30,
        solar_azimuth_deg=180,
        gcr=0.35,
        row_center_height_m=1.5,
        pitch_m=5.0,
        ghi_w_m2=900,
        dhi_w_m2=200,
        dni_w_m2=700,
        albedo=0.2,
        albedo_source="measured/site assumption",
        bifaciality=0.8,
    )
    raw.update(updates)
    return BifacialIrradianceInput(**raw)


def test_single_axis_tracker_reference_geometry_and_night():
    out = single_axis_tracker(
        SingleAxisTrackerInput(
            apparent_zenith_deg=30,
            solar_azimuth_deg=180,
            axis_tilt_deg=0,
            axis_azimuth_deg=0,
            max_angle_deg=60,
            backtrack=True,
            gcr=0.35,
        )
    )
    assert out["status"] == "PASS"
    assert out["tracker_theta_deg"] == pytest.approx(0, abs=1e-10)
    assert out["surface_tilt_deg"] == pytest.approx(0, abs=1e-10)
    assert out["aoi_deg"] == pytest.approx(30)

    night = single_axis_tracker(
        SingleAxisTrackerInput(
            apparent_zenith_deg=95,
            solar_azimuth_deg=180,
        )
    )
    assert night["status"] == "SUN_BELOW_HORIZON"
    assert night["tracker_theta_deg"] is None


def test_backtracking_reduces_rotation_magnitude_at_low_sun():
    common = dict(
        apparent_zenith_deg=80,
        solar_azimuth_deg=90,
        axis_tilt_deg=0,
        axis_azimuth_deg=180,
        max_angle_deg=80,
        gcr=0.45,
    )
    true_tracking = single_axis_tracker(
        SingleAxisTrackerInput(**common, backtrack=False)
    )
    backtracked = single_axis_tracker(
        SingleAxisTrackerInput(**common, backtrack=True)
    )
    assert true_tracking["status"] == "PASS"
    assert backtracked["status"] == "PASS"
    assert abs(backtracked["tracker_theta_deg"]) <= abs(
        true_tracking["tracker_theta_deg"]
    )


def test_bifacial_infinite_sheds_energy_identity_and_provenance():
    out = bifacial_infinite_sheds(base_bifacial())
    assert out["status"] == "PASS"
    assert out["pvlib_version"] == "0.16.1"
    assert out["albedo"] == 0.2
    assert out["albedo_source"] == "measured/site assumption"
    assert out["poa_front_incident_w_m2"] > 0
    assert out["poa_back_incident_w_m2"] >= 0
    assert out["poa_back_effective_contribution_w_m2"] >= 0
    assert out["poa_global_effective_w_m2"] == pytest.approx(
        out["poa_front_incident_w_m2"]
        + out["poa_back_effective_contribution_w_m2"]
    )
    assert out["poa_back_effective_contribution_w_m2"] == pytest.approx(
        out["poa_back_incident_w_m2"] * 0.8 * 0.98
    )
    assert 0 <= out["shaded_fraction_front"] <= 1
    assert 0 <= out["shaded_fraction_back"] <= 1


def test_haydavies_requires_basis_and_accepts_timestamp_basis():
    with pytest.raises(ValidationError, match="haydavies requires"):
        base_bifacial(model="haydavies")

    out = bifacial_infinite_sheds(
        base_bifacial(
            model="haydavies",
            timestamp=datetime(2026, 6, 21, 12, tzinfo=timezone.utc),
        )
    )
    assert out["status"] == "PASS"
    assert out["model"] == "haydavies"


def test_bifacial_night_is_zero():
    out = bifacial_infinite_sheds(
        base_bifacial(
            solar_zenith_deg=100,
            solar_azimuth_deg=270,
            ghi_w_m2=0,
            dhi_w_m2=0,
            dni_w_m2=0,
        )
    )
    assert out["status"] == "SUN_BELOW_HORIZON"
    assert out["poa_global_effective_w_m2"] == 0
    assert out["poa_back_effective_contribution_w_m2"] == 0


def test_tracker_bifacial_uses_tracker_orientation():
    tracker = SingleAxisTrackerInput(
        apparent_zenith_deg=40,
        solar_azimuth_deg=135,
        axis_tilt_deg=0,
        axis_azimuth_deg=180,
        max_angle_deg=60,
        backtrack=True,
        gcr=0.35,
    )
    irradiance = base_bifacial(
        solar_zenith_deg=40,
        solar_azimuth_deg=135,
        surface_tilt_deg=0,
        surface_azimuth_deg=180,
    )
    out = tracker_bifacial(
        TrackerBifacialInput(tracker=tracker, irradiance=irradiance)
    )
    assert out["tracker"]["status"] == "PASS"
    assert out["bifacial"]["status"] == "PASS"
    assert out["bifacial"]["poa_global_effective_w_m2"] > 0


def test_near_obstacle_shading_reduces_front_direct_only():
    request = NearShadingAdjustmentInput(
        bifacial=base_bifacial(),
        front_direct_near_shade_fraction=0.25,
        occluder_categories=["OBSTACLE"],
    )
    out = apply_near_shading(request)
    base = out["base"]
    adjusted = out["near_shading"]
    expected_loss = base["poa_front_direct_incident_w_m2"] * 0.25
    assert adjusted["direct_beam_loss_w_m2"] == pytest.approx(expected_loss)
    assert adjusted["adjusted_poa_front_w_m2"] == pytest.approx(
        base["poa_front_incident_w_m2"] - expected_loss
    )
    assert adjusted["adjusted_poa_global_w_m2"] == pytest.approx(
        base["poa_global_effective_w_m2"] - expected_loss
    )
    assert adjusted["rear_irradiance_unchanged"] is True
    assert adjusted["diffuse_irradiance_unchanged"] is True


def test_array_row_near_shading_is_rejected_to_prevent_double_counting():
    with pytest.raises(ValidationError, match="SHADING_DOUBLE_COUNT_ARRAY_ROW"):
        NearShadingAdjustmentInput(
            bifacial=base_bifacial(),
            front_direct_near_shade_fraction=0.2,
            occluder_categories=["ARRAY_ROW"],
        )


def test_tracker_and_bifacial_solar_angles_must_align():
    with pytest.raises(ValidationError, match="zenith"):
        TrackerBifacialInput(
            tracker=SingleAxisTrackerInput(
                apparent_zenith_deg=30,
                solar_azimuth_deg=180,
            ),
            irradiance=base_bifacial(solar_zenith_deg=31),
        )


def test_bifacial_rejects_positive_irradiance_below_horizon():
    with pytest.raises(
        ValidationError,
        match="Positive irradiance with solar_zenith_deg >= 90",
    ):
        base_bifacial(
            solar_zenith_deg=100,
            solar_azimuth_deg=270,
        )
