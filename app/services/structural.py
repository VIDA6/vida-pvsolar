"""Bounded deterministic structural calculations for golden validation."""
from __future__ import annotations

import math

from ..platform.structural import (
    PVTableUpliftRequest,
    PVTableUpliftResult,
    SectionPropertyRequest,
    SectionPropertyResult,
    SimplySupportedBeamUDLRequest,
    SimplySupportedBeamUDLResult,
    StabilityCheckRequest,
    StabilityCheckResult,
    ThermalExpansionRequest,
    ThermalExpansionResult,
)


def simply_supported_beam_udl(
    data: SimplySupportedBeamUDLRequest,
) -> SimplySupportedBeamUDLResult:
    w = data.uniform_load_n_per_m
    l = data.span_m
    e = data.elastic_modulus_pa
    i = data.second_moment_m4

    reaction = w * l / 2.0
    max_moment = w * l**2 / 8.0
    max_deflection = 5.0 * w * l**4 / (384.0 * e * i)

    return SimplySupportedBeamUDLResult(
        calculation_id=data.calculation_id,
        reaction_left_n=reaction,
        reaction_right_n=reaction,
        max_moment_nm=max_moment,
        max_deflection_m=max_deflection,
        assumptions=[
            "Prismatic Euler-Bernoulli beam.",
            "Simply supported ends.",
            "Uniform load over the full span.",
            "Linear elastic small-deflection behavior.",
        ],
        limitations=[
            "No shear deformation, local buckling, lateral-torsional buckling, connection flexibility or code check is included.",
            "This analytical result is not a construction approval.",
        ],
        source_reference_ids=list(data.source_reference_ids),
    )


def section_properties(
    data: SectionPropertyRequest,
) -> SectionPropertyResult:
    if data.kind == "RECTANGLE":
        b = float(data.width_m)
        h = float(data.height_m)
        area = b * h
        ix = b * h**3 / 12.0
        iy = h * b**3 / 12.0
        cx = b / 2.0
        cy = h / 2.0
        sx = ix / (h / 2.0)
        sy = iy / (b / 2.0)
    elif data.kind == "RHS":
        b = float(data.width_m)
        h = float(data.height_m)
        t = float(data.thickness_m)
        bi = b - 2.0 * t
        hi = h - 2.0 * t
        area = b * h - bi * hi
        ix = (b * h**3 - bi * hi**3) / 12.0
        iy = (h * b**3 - hi * bi**3) / 12.0
        cx = b / 2.0
        cy = h / 2.0
        sx = ix / (h / 2.0)
        sy = iy / (b / 2.0)
    elif data.kind == "CHS":
        d = float(data.diameter_m)
        t = float(data.thickness_m)
        di = d - 2.0 * t
        area = math.pi / 4.0 * (d**2 - di**2)
        ix = iy = math.pi / 64.0 * (d**4 - di**4)
        cx = cy = d / 2.0
        sx = sy = ix / (d / 2.0)
    else:
        b = float(data.flange_width_m)
        h = float(data.overall_height_m)
        tf = float(data.flange_thickness_m)
        tw = float(data.web_thickness_m)
        hw = h - 2.0 * tf

        area_flange = b * tf
        area_web = tw * hw
        area = 2.0 * area_flange + area_web

        flange_offset = h / 2.0 - tf / 2.0
        ix = (
            2.0 * (b * tf**3 / 12.0 + area_flange * flange_offset**2)
            + tw * hw**3 / 12.0
        )
        iy = 2.0 * (tf * b**3 / 12.0) + hw * tw**3 / 12.0
        cx = b / 2.0
        cy = h / 2.0
        sx = ix / (h / 2.0)
        sy = iy / (b / 2.0)

    return SectionPropertyResult(
        section_id=data.section_id,
        kind=data.kind,
        area_m2=area,
        centroid_x_m=cx,
        centroid_y_m=cy,
        ix_m4=ix,
        iy_m4=iy,
        section_modulus_x_m3=sx,
        section_modulus_y_m3=sy,
        radius_gyration_x_m=math.sqrt(ix / area),
        radius_gyration_y_m=math.sqrt(iy / area),
        limitations=[
            "Closed-form ideal geometry only; corner radii, fillets, holes and fabrication tolerances are not included.",
            "No material strength, buckling resistance or code capacity is inferred.",
        ],
        source_reference_ids=list(data.source_reference_ids),
    )


def pv_table_uniform_uplift(
    data: PVTableUpliftRequest,
) -> PVTableUpliftResult:
    area = data.table_width_m * data.table_length_m
    total = data.uplift_pressure_pa * area
    xbar = data.table_width_m / 2.0
    ybar = data.table_length_m / 2.0

    span = data.right_support_x_m - data.left_support_x_m
    right = total * (xbar - data.left_support_x_m) / span
    left = total - right

    return PVTableUpliftResult(
        calculation_id=data.calculation_id,
        area_m2=area,
        total_uplift_n=total,
        resultant_x_m=xbar,
        resultant_y_m=ybar,
        left_support_uplift_demand_n=left,
        right_support_uplift_demand_n=right,
        limitations=[
            "Uniform pressure over a rigid rectangular tributary area is assumed.",
            "Aerodynamic coefficients, pressure zoning, dynamic effects and member flexibility are not inferred.",
            "Support reactions are statics-only uplift demands, not connection capacities.",
        ],
        source_reference_ids=list(data.source_reference_ids),
    )


def stability_check(
    data: StabilityCheckRequest,
) -> StabilityCheckResult:
    friction = data.friction_coefficient * data.vertical_weight_n
    sliding_factor = (
        None
        if data.horizontal_force_n == 0
        else friction / data.horizontal_force_n
    )

    resisting_moment = data.vertical_weight_n * data.resisting_arm_m
    overturning_moment = data.horizontal_force_n * data.force_height_m
    overturning_factor = (
        None
        if overturning_moment == 0
        else resisting_moment / overturning_moment
    )

    if data.minimum_sliding_factor is None:
        sliding_status = "NOT_CHECKED"
    elif sliding_factor is None:
        sliding_status = "PASS"
    else:
        sliding_status = (
            "PASS"
            if sliding_factor >= data.minimum_sliding_factor
            else "FAIL"
        )

    if data.minimum_overturning_factor is None:
        overturning_status = "NOT_CHECKED"
    elif overturning_factor is None:
        overturning_status = "PASS"
    else:
        overturning_status = (
            "PASS"
            if overturning_factor >= data.minimum_overturning_factor
            else "FAIL"
        )

    return StabilityCheckResult(
        calculation_id=data.calculation_id,
        friction_resistance_n=friction,
        sliding_factor=sliding_factor,
        resisting_moment_nm=resisting_moment,
        overturning_moment_nm=overturning_moment,
        overturning_factor=overturning_factor,
        sliding_status=sliding_status,
        overturning_status=overturning_status,
        design_basis=data.design_basis,
        limitations=[
            "Static rigid-body screening only.",
            "No passive soil resistance, anchors, cohesion, uplift reduction, eccentric bearing or seismic/dynamic effect is inferred.",
            "PASS is returned only when the caller supplies the corresponding minimum factor.",
        ],
        source_reference_ids=list(data.source_reference_ids),
    )


def thermal_free_expansion(
    data: ThermalExpansionRequest,
) -> ThermalExpansionResult:
    delta_l = (
        data.thermal_expansion_per_k
        * data.length_m
        * data.delta_temperature_k
    )

    return ThermalExpansionResult(
        calculation_id=data.calculation_id,
        free_expansion_m=delta_l,
        thermal_force_n=None,
        status=(
            "FREE_EXPANSION_ONLY"
            if data.restraint_model == "FREE"
            else "RESTRAINT_REQUIRED_FOR_FORCE"
        ),
        limitations=[
            "Thermal force is intentionally not calculated without a restraint/stiffness model.",
            "Material alpha is caller-supplied and no grade-dependent value is inferred.",
        ],
        source_reference_ids=list(data.source_reference_ids),
    )
