
"""PV roof geometry calculations.

Geometric calculations only, not installation compliance approval.
"""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class RoofGeometryResult:
    roof_type: str
    module_height_m: float
    shadow_length_m: float
    shadow_projection_m: float
    module_footprint_m: float
    minimum_geometric_pitch_m: float


def _validate_positive(name: str, value: float) -> None:
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"INVALID_{name.upper()}")


def calculate_roof_row_geometry(
    module_length_m: float,
    module_tilt_deg: float,
    solar_elevation_deg: float,
    solar_azimuth_offset_deg: float = 0.0,
    roof_slope_deg: float = 0.0,
) -> RoofGeometryResult:
    """Calculate row geometry for a planar roof.

    Assumptions:
    - Tilt is measured relative to the horizontal.
    - Roof slope is along the row-spacing direction.
    - Positive roof slope rises toward the next row.
    - Solar azimuth offset is measured from the row-normal direction.
    - Module rows are parallel.
    - No surrounding obstructions are included.
    """

    values = (
        module_length_m,
        module_tilt_deg,
        solar_elevation_deg,
        solar_azimuth_offset_deg,
        roof_slope_deg,
    )
    if not all(math.isfinite(v) for v in values):
        raise ValueError("NON_FINITE_INPUT")

    _validate_positive("module_length", module_length_m)

    if not 0 <= module_tilt_deg < 90:
        raise ValueError("INVALID_MODULE_TILT")

    if not 0 < solar_elevation_deg <= 90:
        raise ValueError("INVALID_SOLAR_ELEVATION")

    if not -90 <= solar_azimuth_offset_deg <= 90:
        raise ValueError("INVALID_SOLAR_AZIMUTH_OFFSET")

    if not -60 < roof_slope_deg < 60:
        raise ValueError("INVALID_ROOF_SLOPE")

    tilt = math.radians(module_tilt_deg)
    elevation = math.radians(solar_elevation_deg)
    azimuth = math.radians(solar_azimuth_offset_deg)
    slope = math.radians(roof_slope_deg)

    height = module_length_m * math.sin(tilt)
    footprint = module_length_m * math.cos(tilt)

    # Horizontal shadow component in the row-normal direction.
    # Positive values represent shadow extending toward the next row.
    shadow_projection = (
        height / math.tan(elevation) * math.cos(azimuth)
    )

    # Roof elevation changes along the shadow direction.
    # This simplified geometry is only valid when the denominator is positive.
    denominator = math.tan(elevation) + math.tan(slope) * math.cos(azimuth)

    if denominator <= 1e-9:
        raise ValueError("ROOF_SHADOW_GEOMETRY_UNRESOLVED")

    roof_shadow = height * math.cos(azimuth) / denominator

    return RoofGeometryResult(
        roof_type="FLAT" if roof_slope_deg == 0 else "PITCHED",
        module_height_m=height,
        shadow_length_m=height / math.tan(elevation),
        shadow_projection_m=shadow_projection,
        module_footprint_m=footprint,
        minimum_geometric_pitch_m=footprint + max(0.0, roof_shadow),
    )
