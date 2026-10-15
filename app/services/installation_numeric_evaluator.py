
"""Numerical calculations for installation engineering.

These calculations are NOT proof of regulatory compliance.
Actual installation limits require approved engineering sources.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum


class NumericStatus(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    BLOCKED = "BLOCKED"


@dataclass(frozen=True)
class NumericResult:
    status: NumericStatus
    reason: str
    calculated_value: float | None = None
    required_value: float | None = None
    unit: str | None = None


def calculate_pv_row_spacing(
    module_length_m: float,
    tilt_deg: float,
    solar_elevation_deg: float,
) -> float:
    """Calculate horizontal shadow length on level ground.

    This is not a complete row-pitch or rooftop setback calculation.
    """
    if not all(math.isfinite(v) for v in (
        module_length_m, tilt_deg, solar_elevation_deg
    )):
        raise ValueError("NON_FINITE_INPUT")

    if module_length_m <= 0:
        raise ValueError("INVALID_MODULE_LENGTH")

    if not 0 <= tilt_deg < 90:
        raise ValueError("INVALID_TILT")

    if not 0 < solar_elevation_deg <= 90:
        raise ValueError("INVALID_SOLAR_ELEVATION")

    height = module_length_m * math.sin(math.radians(tilt_deg))
    return height / math.tan(math.radians(solar_elevation_deg))


def evaluate_minimum_clearance(
    actual_m: float,
    required_m: float | None,
    *,
    source_approved: bool = False,
) -> NumericResult:
    """Compare a clearance with an independently approved requirement."""

    if not math.isfinite(actual_m) or actual_m < 0:
        return NumericResult(NumericStatus.BLOCKED, "INVALID_ACTUAL_CLEARANCE")

    if not source_approved or required_m is None:
        return NumericResult(NumericStatus.BLOCKED, "REQUIREMENT_NOT_APPROVED")

    if not math.isfinite(required_m) or required_m < 0:
        return NumericResult(NumericStatus.BLOCKED, "INVALID_REQUIRED_CLEARANCE")

    if actual_m >= required_m:
        return NumericResult(
            NumericStatus.PASS,
            "NUMERIC_CLEARANCE_SATISFIED",
            actual_m,
            required_m,
            "m",
        )

    return NumericResult(
        NumericStatus.FAIL,
        "NUMERIC_CLEARANCE_INSUFFICIENT",
        actual_m,
        required_m,
        "m",
    )
