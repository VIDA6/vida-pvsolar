"""Bounded deterministic civil/foundation screening calculations."""
from __future__ import annotations

import math

from ..platform.civil import (
    BallastOverturningRequest,
    BallastOverturningResult,
    BallastSlidingRequest,
    BallastSlidingResult,
    FootingBearingRequest,
    FootingBearingResult,
    RationalDrainageRequest,
    RationalDrainageResult,
    TerrainAnalysisResult,
    TerrainCellResult,
    TerrainGridRequest,
)


def footing_bearing_screen(
    data: FootingBearingRequest,
) -> FootingBearingResult:
    area = data.footing_width_m * data.footing_length_m
    applied = data.vertical_load_n / area

    if data.allowable_bearing_pressure_pa is None:
        required = None
        utilization = None
        status = "NOT_CHECKED"
    else:
        required = data.vertical_load_n / data.allowable_bearing_pressure_pa
        utilization = applied / data.allowable_bearing_pressure_pa
        status = "PASS" if utilization <= 1.0 else "FAIL"

    return FootingBearingResult(
        calculation_id=data.calculation_id,
        footing_area_m2=area,
        applied_bearing_pressure_pa=applied,
        required_area_m2=required,
        utilization_fraction=utilization,
        status=status,
        design_basis=data.design_basis,
        limitations=[
            "Uniform gross bearing pressure screening only.",
            "No eccentricity, settlement, groundwater, layered soil, effective stress, punching, uplift, seismic or ultimate bearing-capacity model is inferred.",
            "PASS is available only when caller supplies an allowable bearing pressure.",
        ],
        source_reference_ids=list(data.source_reference_ids),
    )


def ballast_sliding_screen(
    data: BallastSlidingRequest,
) -> BallastSlidingResult:
    resistance = data.friction_coefficient * data.ballast_weight_n
    factor = (
        None
        if data.horizontal_force_n == 0
        else resistance / data.horizontal_force_n
    )

    if data.minimum_factor is None:
        status = "NOT_CHECKED"
    elif factor is None:
        status = "PASS"
    else:
        status = "PASS" if factor >= data.minimum_factor else "FAIL"

    return BallastSlidingResult(
        calculation_id=data.calculation_id,
        friction_resistance_n=resistance,
        factor_of_safety=factor,
        status=status,
        limitations=[
            "Rigid-body friction screening only.",
            "No cohesion, anchors, passive resistance, suction, uplift reduction or dynamic effect is inferred.",
            "PASS is available only when caller supplies the minimum factor.",
        ],
        source_reference_ids=list(data.source_reference_ids),
    )


def ballast_overturning_screen(
    data: BallastOverturningRequest,
) -> BallastOverturningResult:
    overturning = data.horizontal_force_n * data.force_height_m
    resisting = data.ballast_weight_n * data.resisting_arm_m
    factor = None if overturning == 0 else resisting / overturning

    if data.minimum_factor is None:
        status = "NOT_CHECKED"
    elif factor is None:
        status = "PASS"
    else:
        status = "PASS" if factor >= data.minimum_factor else "FAIL"

    return BallastOverturningResult(
        calculation_id=data.calculation_id,
        overturning_moment_nm=overturning,
        resisting_moment_nm=resisting,
        factor_of_safety=factor,
        status=status,
        limitations=[
            "Rigid-body overturning screening only.",
            "No soil contact redistribution, uplift, anchorage, eccentric bearing, dynamic or code effect is inferred.",
            "PASS is available only when caller supplies the minimum factor.",
        ],
        source_reference_ids=list(data.source_reference_ids),
    )


def analyze_terrain_d8(
    data: TerrainGridRequest,
) -> TerrainAnalysisResult:
    rows = len(data.elevations_m)
    cols = len(data.elevations_m[0])
    offsets = [
        (-1, -1), (-1, 0), (-1, 1),
        (0, -1),           (0, 1),
        (1, -1),  (1, 0), (1, 1),
    ]

    cells: list[TerrainCellResult] = []
    for row in range(rows):
        for col in range(cols):
            current = float(data.elevations_m[row][col])
            best_slope = 0.0
            best_target: tuple[int, int] | None = None

            for dr, dc in offsets:
                rr = row + dr
                cc = col + dc
                if rr < 0 or rr >= rows or cc < 0 or cc >= cols:
                    continue

                neighbor = float(data.elevations_m[rr][cc])
                drop = current - neighbor
                if drop <= 0:
                    continue

                distance = data.cell_size_m * (
                    math.sqrt(2.0)
                    if dr != 0 and dc != 0
                    else 1.0
                )
                slope = drop / distance

                if slope > best_slope + 1e-15:
                    best_slope = slope
                    best_target = (rr, cc)
                elif (
                    best_target is not None
                    and math.isclose(slope, best_slope, rel_tol=0.0, abs_tol=1e-15)
                    and (rr, cc) < best_target
                ):
                    # deterministic tie-break only, never changes the slope.
                    best_target = (rr, cc)

            cells.append(
                TerrainCellResult(
                    row=row,
                    col=col,
                    elevation_m=current,
                    slope_fraction=best_slope,
                    flow_to_row=None if best_target is None else best_target[0],
                    flow_to_col=None if best_target is None else best_target[1],
                    status="SINK_OR_FLAT" if best_target is None else "DRAINS",
                )
            )

    return TerrainAnalysisResult(
        terrain_id=data.terrain_id,
        rows=rows,
        cols=cols,
        cell_size_m=data.cell_size_m,
        cells=cells,
        limitations=[
            "D8 steepest-descent screening on cell centers only.",
            "No depression filling, breaching, multiple-flow-direction routing, channel geometry or hydraulic capacity is inferred.",
            "DEM/survey provenance and vertical datum remain external evidence requirements.",
        ],
        source_reference_ids=list(data.source_reference_ids),
    )


def rational_peak_flow(
    data: RationalDrainageRequest,
) -> RationalDrainageResult:
    intensity_m_per_s = (
        data.rainfall_intensity_mm_per_h / 1000.0 / 3600.0
    )
    flow = (
        data.runoff_coefficient
        * intensity_m_per_s
        * data.catchment_area_m2
    )

    return RationalDrainageResult(
        calculation_id=data.calculation_id,
        peak_flow_m3_s=flow,
        assumptions=[
            "Rainfall intensity is uniform over the catchment for the selected design duration.",
            "The supplied runoff coefficient is dimensionless and explicit.",
            "Catchment area is horizontal plan area.",
        ],
        limitations=[
            "No time-of-concentration, IDF selection, storage routing, inlet capacity, hydraulic capacity, pipe/channel sizing, surcharge or flood-level calculation is inferred.",
            "Rainfall intensity and runoff coefficient must come from an explicit design basis.",
        ],
        source_reference_ids=list(data.source_reference_ids),
    )
