import math

import pytest

from app.services.installation_numeric_evaluator import (
    NumericStatus,
    calculate_pv_row_spacing,
    evaluate_minimum_clearance,
)


def test_zero_tilt_has_zero_shadow():
    assert calculate_pv_row_spacing(2.0, 0, 30) == pytest.approx(0)


def test_known_shadow_geometry():
    assert calculate_pv_row_spacing(2.0, 30, 45) == pytest.approx(1.0)


def test_higher_solar_elevation_reduces_shadow():
    low = calculate_pv_row_spacing(2.0, 30, 20)
    high = calculate_pv_row_spacing(2.0, 30, 60)
    assert low > high


def test_negative_module_length_rejected():
    with pytest.raises(ValueError, match="INVALID_MODULE_LENGTH"):
        calculate_pv_row_spacing(-2, 30, 45)


def test_invalid_tilt_rejected():
    with pytest.raises(ValueError, match="INVALID_TILT"):
        calculate_pv_row_spacing(2, 90, 45)


def test_zero_solar_elevation_rejected():
    with pytest.raises(ValueError, match="INVALID_SOLAR_ELEVATION"):
        calculate_pv_row_spacing(2, 30, 0)


def test_non_finite_geometry_rejected():
    with pytest.raises(ValueError, match="NON_FINITE_INPUT"):
        calculate_pv_row_spacing(math.nan, 30, 45)


def test_unapproved_requirement_blocked():
    result = evaluate_minimum_clearance(0.3, 0.2)
    assert result.status == NumericStatus.BLOCKED


def test_missing_requirement_blocked():
    result = evaluate_minimum_clearance(
        0.3, None, source_approved=True
    )
    assert result.status == NumericStatus.BLOCKED


def test_approved_synthetic_clearance_passes():
    result = evaluate_minimum_clearance(
        0.3, 0.2, source_approved=True
    )
    assert result.status == NumericStatus.PASS


def test_insufficient_clearance_fails():
    result = evaluate_minimum_clearance(
        0.1, 0.2, source_approved=True
    )
    assert result.status == NumericStatus.FAIL


def test_invalid_clearance_blocked():
    result = evaluate_minimum_clearance(
        -0.1, 0.2, source_approved=True
    )
    assert result.status == NumericStatus.BLOCKED
