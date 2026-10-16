"""Rooftop Intelligence v2 orchestration over existing Vida GIS/roof/catalog primitives."""
from __future__ import annotations

from ..platform.evidence import (
    CanonicalEvidence,
    canonical_from_equipment_provenance,
    canonical_from_geometry_source,
)
from ..platform.gis import (
    ExclusionZone,
    GeometryValidationRequest,
    TrueScaleLayoutRequest,
    UsableAreaRequest,
)
from ..platform.rooftop import (
    RoofPlaneAssessment,
    RooftopEvidenceSummary,
    RooftopLayoutOption,
    RooftopStudyRequest,
    RooftopStudyResult,
)
from . import gis, roof


def _plane(req: RooftopStudyRequest) -> RoofPlaneAssessment:
    if req.plane_points is None:
        return RoofPlaneAssessment(
            status="NOT_CHECKED",
            note="Roof plane was not inferred because no explicit 3D/elevation points were supplied.",
        )
    result = roof.fit_plane([point.model_dump() for point in req.plane_points])
    return RoofPlaneAssessment(
        status="PASS",
        a=result["a"],
        b=result["b"],
        c=result["c"],
        tilt_deg=result["tilt_deg"],
        azimuth_deg=result["downslope_azimuth_deg"],
        rmse_z=result["rmse_z"],
        point_count=result["point_count"],
        convention=result["convention"],
        source=req.plane_source,
        note="Plane fitted from explicitly supplied local metric XYZ points.",
    )


def _module_basis(req: RooftopStudyRequest):
    if req.module_record is not None:
        module = req.module_record
        return (
            module.width_m,
            module.height_m,
            module.pmax_w,
            RooftopEvidenceSummary(
                roof_geometry_source=req.roof_source,
                plane_source=req.plane_source,
                module_catalog_id=module.catalog_id,
                module_revision=module.revision,
                module_verification_status=module.verification_status,
                module_confidence=module.confidence,
                obstacle_sources=[item.source for item in req.obstacles],
            ),
        )

    module = req.explicit_module
    assert module is not None
    return (
        module.width_m,
        module.height_m,
        module.pmax_w,
        RooftopEvidenceSummary(
            roof_geometry_source=req.roof_source,
            plane_source=req.plane_source,
            module_confidence=module.confidence,
            explicit_module_source=module.source,
            obstacle_sources=[item.source for item in req.obstacles],
        ),
    )


def _layout_option(
    req: RooftopStudyRequest,
    usable_geometry: dict,
    orientation: str,
    long_side_m: float,
    short_side_m: float,
    pmax_w: float | None,
) -> RooftopLayoutOption:
    long_axis = (
        req.layout_reference_deg
        if orientation == "PORTRAIT"
        else (req.layout_reference_deg + 90.0) % 360.0
    )
    layout = gis.true_scale_layout(
        TrueScaleLayoutRequest(
            boundary=usable_geometry,
            crs=req.roof_crs,
            exclusions=[],
            module_width_m=long_side_m,
            module_height_m=short_side_m,
            orientation_deg=long_axis,
            gap_x_m=req.gap_x_m,
            gap_y_m=req.gap_y_m,
            setback_m=0.0,
            max_module_count=req.max_module_count,
        )
    )
    dc = None if pmax_w is None else layout.module_count * pmax_w / 1000.0
    return RooftopLayoutOption(
        orientation=orientation,
        module_count=layout.module_count,
        dc_capacity_kw=dc,
        dc_capacity_status="NOT_CHECKED" if pmax_w is None else "CALCULATED",
        coverage_fraction=layout.coverage_fraction,
        footprint_long_axis_deg=long_axis,
        layout=layout,
    )


def _choose(
    portrait: RooftopLayoutOption,
    landscape: RooftopLayoutOption,
) -> tuple[RooftopLayoutOption, str]:
    if portrait.module_count > landscape.module_count:
        return portrait, (
            "PORTRAIT selected because it fits more modules "
            f"({portrait.module_count} > {landscape.module_count})."
        )
    if landscape.module_count > portrait.module_count:
        return landscape, (
            "LANDSCAPE selected because it fits more modules "
            f"({landscape.module_count} > {portrait.module_count})."
        )
    if portrait.coverage_fraction > landscape.coverage_fraction + 1e-12:
        return portrait, (
            "PORTRAIT selected on higher packed-area coverage after equal module count."
        )
    if landscape.coverage_fraction > portrait.coverage_fraction + 1e-12:
        return landscape, (
            "LANDSCAPE selected on higher packed-area coverage after equal module count."
        )
    return portrait, (
        "PORTRAIT selected by deterministic tie-break after equal module count and coverage."
    )


def analyze_rooftop(req: RooftopStudyRequest) -> RooftopStudyResult:
    validation = gis.validate_geometry(
        GeometryValidationRequest(
            geometry=req.roof_geometry,
            crs=req.roof_crs,
            allow_safe_repair=False,
        )
    )
    if not validation.valid or validation.normalized_geometry is None:
        raise ValueError(";".join(validation.errors) or "INVALID_ROOF_GEOMETRY")

    normalized_roof = validation.normalized_geometry
    metrics = gis.measure_polygon(normalized_roof, req.roof_crs)
    plane = _plane(req)
    width_m, height_m, pmax_w, evidence = _module_basis(req)

    all_exclusions = list(req.exclusions)
    for obstacle in req.obstacles:
        all_exclusions.append(
            ExclusionZone(
                exclusion_id=f"obstacle.{obstacle.obstacle_id}",
                geometry=obstacle.footprint,
                crs=obstacle.crs,
                reason="ROOFTOP_OBSTACLE",
                source=obstacle.source,
                hard_or_soft="HARD" if obstacle.hard_exclusion else "SOFT",
                buffer_distance_m=obstacle.exclusion_buffer_m,
                confidence=obstacle.source.confidence,
            )
        )

    usable = gis.usable_area(
        UsableAreaRequest(
            site_geometry=normalized_roof,
            site_crs=req.roof_crs,
            exclusions=all_exclusions,
            boundary_setback_m=req.edge_setback_m,
        )
    )

    blockers: list[str] = []
    warnings: list[str] = list(usable.warnings)
    if plane.status == "NOT_CHECKED":
        warnings.append("ROOF_PLANE_NOT_CHECKED_NO_3D_POINTS")

    if width_m is None or height_m is None:
        blockers.append("MODULE_DIMENSIONS_REQUIRED")
        return RooftopStudyResult(
            rooftop_study_id=req.rooftop_study_id,
            state="BLOCKED",
            roof_geometry=normalized_roof,
            roof_crs=req.roof_crs,
            gross_area_m2=metrics.area_m2,
            usable_area_m2=usable.usable_area_m2,
            edge_setback_m=req.edge_setback_m,
            obstacle_count=len(req.obstacles),
            exclusion_count=len(req.exclusions),
            plane=plane,
            dc_capacity_status="NOT_CHECKED",
            blockers=blockers,
            warnings=warnings,
            evidence=evidence,
            canonical_evidence=_canonical_records(
                req, gross_area_m2=metrics.area_m2,
                usable_area_m2=usable.usable_area_m2, plane=plane,
            ),
            limitations=[
                "Module dimensions are required for physical packing.",
                "Automatic satellite/LiDAR roof or obstacle extraction is not implemented.",
                "Rooftop geometry is not survey certification.",
            ],
        )

    if usable.usable_geometry is None or usable.usable_area_m2 <= 0:
        blockers.append("NO_USABLE_ROOF_AREA")
        return RooftopStudyResult(
            rooftop_study_id=req.rooftop_study_id,
            state="BLOCKED",
            roof_geometry=normalized_roof,
            roof_crs=req.roof_crs,
            gross_area_m2=metrics.area_m2,
            usable_area_m2=usable.usable_area_m2,
            edge_setback_m=req.edge_setback_m,
            obstacle_count=len(req.obstacles),
            exclusion_count=len(req.exclusions),
            plane=plane,
            dc_capacity_status="NOT_CHECKED" if pmax_w is None else "CALCULATED",
            blockers=blockers,
            warnings=warnings,
            evidence=evidence,
            canonical_evidence=_canonical_records(
                req, gross_area_m2=metrics.area_m2,
                usable_area_m2=usable.usable_area_m2, plane=plane,
            ),
            limitations=[
                "No usable geometry remains after explicit setbacks/exclusions.",
                "Automatic satellite/LiDAR roof or obstacle extraction is not implemented.",
                "Rooftop geometry is not survey certification.",
            ],
        )

    long_side = max(float(width_m), float(height_m))
    short_side = min(float(width_m), float(height_m))
    portrait = _layout_option(
        req, usable.usable_geometry, "PORTRAIT", long_side, short_side, pmax_w
    )
    landscape = _layout_option(
        req, usable.usable_geometry, "LANDSCAPE", long_side, short_side, pmax_w
    )
    selected, reason = _choose(portrait, landscape)

    if pmax_w is None:
        blockers.append("MODULE_PMAX_REQUIRED_FOR_DC_CAPACITY")

    state = "READY"
    if plane.status == "NOT_CHECKED" or pmax_w is None:
        state = "PARTIAL"

    return RooftopStudyResult(
        rooftop_study_id=req.rooftop_study_id,
        state=state,
        roof_geometry=normalized_roof,
        roof_crs=req.roof_crs,
        gross_area_m2=metrics.area_m2,
        usable_area_m2=usable.usable_area_m2,
        edge_setback_m=req.edge_setback_m,
        obstacle_count=len(req.obstacles),
        exclusion_count=len(req.exclusions),
        plane=plane,
        portrait=portrait,
        landscape=landscape,
        selected_orientation=selected.orientation,
        selected_layout=selected.layout,
        selected_module_count=selected.module_count,
        selected_dc_capacity_kw=selected.dc_capacity_kw,
        dc_capacity_status=selected.dc_capacity_status,
        selection_reason=reason,
        blockers=blockers,
        warnings=warnings,
        evidence=evidence,
        canonical_evidence=_canonical_records(
            req, gross_area_m2=metrics.area_m2,
            usable_area_m2=usable.usable_area_m2, plane=plane,
            selected_dc_capacity_kw=selected.dc_capacity_kw,
        ),
        limitations=[
            "Portrait/landscape are deterministic parameterizations of the same Vida packing engine.",
            "Layout selection optimizes module count, then coverage, with an explicit deterministic tie-break.",
            "Only explicitly supplied obstacle/exclusion geometry is used; automatic obstacle detection is not claimed.",
            "Obstacle height is preserved as evidence but this rooftop orchestration does not invent a 3D shading result.",
            "Rooftop geometry/layout is engineering support and not survey or structural certification.",
        ],
    )


def _canonical_records(
    req: RooftopStudyRequest,
    *,
    gross_area_m2: float,
    usable_area_m2: float,
    plane: RoofPlaneAssessment,
    selected_dc_capacity_kw: float | None = None,
) -> list[CanonicalEvidence]:
    records: list[CanonicalEvidence] = [
        canonical_from_geometry_source(
            req.roof_source,
            value={"gross_area_m2": gross_area_m2},
            method="Vida CRS-safe roof geometry metrics_v2",
            limitations=["Engineering geometry; not survey certification."],
        ),
        CanonicalEvidence(
            origin="DERIVED",
            evidence_type="CALCULATION",
            source="Vida GIS usable-area engine",
            source_reference=req.rooftop_study_id,
            value=usable_area_m2,
            unit="m2",
            method="gross roof minus explicit setbacks/hard exclusions_v1",
            limitations=["Uses only explicitly supplied setbacks/exclusion geometry."],
        ),
    ]
    if plane.source is not None and plane.status == "PASS":
        records.append(
            canonical_from_geometry_source(
                plane.source,
                value={
                    "tilt_deg": plane.tilt_deg,
                    "azimuth_deg": plane.azimuth_deg,
                    "rmse_z": plane.rmse_z,
                    "point_count": plane.point_count,
                },
                method="least-squares roof-plane fit_v1",
                limitations=["Plane fit quality is limited by supplied XYZ/elevation points."],
            )
        )
    if req.module_record is not None:
        for source in req.module_record.sources:
            records.append(
                canonical_from_equipment_provenance(
                    source,
                    value={
                        "catalog_id": req.module_record.catalog_id,
                        "revision": req.module_record.revision,
                        "pmax_w": req.module_record.pmax_w,
                        "width_m": req.module_record.width_m,
                        "height_m": req.module_record.height_m,
                    },
                    method="selected PV module catalog record",
                )
            )
    elif req.explicit_module is not None:
        records.append(
            canonical_from_geometry_source(
                req.explicit_module.source,
                value={
                    "width_m": req.explicit_module.width_m,
                    "height_m": req.explicit_module.height_m,
                    "pmax_w": req.explicit_module.pmax_w,
                },
                method="explicit rooftop module input",
            )
        )
    for obstacle in req.obstacles:
        records.append(
            canonical_from_geometry_source(
                obstacle.source,
                value={
                    "obstacle_id": obstacle.obstacle_id,
                    "height_m": obstacle.height_m,
                    "hard_exclusion": obstacle.hard_exclusion,
                },
                method="explicit rooftop obstacle geometry",
                limitations=["Obstacle geometry is not automatically detected or inferred."],
            )
        )
    if selected_dc_capacity_kw is not None:
        records.append(
            CanonicalEvidence(
                origin="DERIVED",
                evidence_type="CALCULATION",
                source="Vida Rooftop Intelligence v2",
                source_reference=req.rooftop_study_id,
                value=selected_dc_capacity_kw,
                unit="kW",
                method="DC_kW = selected_module_count * module_pmax_w / 1000",
                limitations=["Requires evidenced module Pmax and deterministic selected layout."],
            )
        )
    return records
