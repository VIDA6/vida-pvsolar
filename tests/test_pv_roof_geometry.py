import math

import pytest

from app.services.pv_roof_geometry import calculate_roof_row_geometry


def geometry(**overrides):
    params = dict(
        module_length_m=2.0,
        module_tilt_deg=30.0,
        solar_elevation_deg=45.0,
        solar_azimuth_offset_deg=0.0,
        roof_slope_deg=0.0,
    )
    params.update(overrides)
    return calculate_roof_row_geometry(**params)


def test_flat_roof_classification():
    assert geometry().roof_type == "FLAT"


def test_pitched_roof_classification():
    assert geometry(roof_slope_deg=15).roof_type == "PITCHED"


def test_module_height():
    assert geometry().module_height_m == pytest.approx(1.0)


def test_module_footprint():
    assert geometry().module_footprint_m == pytest.approx(
        2.0 * math.cos(math.radians(30))
    )


def test_flat_roof_shadow():
    assert geometry().shadow_length_m == pytest.approx(1.0)


def test_flat_roof_pitch():
    assert geometry().minimum_geometric_pitch_m == pytest.approx(
        2.0 * math.cos(math.radians(30)) + 1.0
    )


def test_zero_tilt():
    result = geometry(module_tilt_deg=0)
    assert result.module_height_m == pytest.approx(0)
    assert result.minimum_geometric_pitch_m == pytest.approx(2.0)


def test_higher_solar_elevation_reduces_pitch():
    low = geometry(solar_elevation_deg=25)
    high = geometry(solar_elevation_deg=60)
    assert low.minimum_geometric_pitch_m > high.minimum_geometric_pitch_m


def test_azimuth_offset_reduces_shadow_projection():
    aligned = geometry(solar_azimuth_offset_deg=0)
    offset = geometry(solar_azimuth_offset_deg=45)
    assert offset.shadow_projection_m < aligned.shadow_projection_m


def test_negative_module_length_rejected():
    with pytest.raises(ValueError, match="INVALID_MODULE_LENGTH"):
        geometry(module_length_m=-2)


def test_invalid_roof_slope_rejected():
    with pytest.raises(ValueError, match="INVALID_ROOF_SLOPE"):
        geometry(roof_slope_deg=65)


def test_non_finite_input_rejected():
    with pytest.raises(ValueError, match="NON_FINITE_INPUT"):
        geometry(solar_elevation_deg=math.nan)
