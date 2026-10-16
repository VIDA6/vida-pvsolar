"""REST exposure for bounded 3D layout/shading, tracker and bifacial models."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from .platform.layout3d import (
    Layout3DProjectionRequest,
    project_layout_to_plane,
)
from .platform.shading3d import (
    FoundationSceneShadingRequest,
    ShadingSnapshotRequest,
    evaluate_direct_shading,
    evaluate_foundation_scene_shading,
)
from .platform.solar_geometry_3d import (
    ObstacleExtrusionRequest,
    Shading3DRequest,
    ShadingLayoutSelectionRequest,
)
from .platform.tracker_bifacial import (
    BifacialIrradianceInput,
    NearShadingAdjustmentInput,
    SingleAxisTrackerInput,
    TrackerBifacialInput,
)
from .services.shading_3d import (
    evaluate_shading,
    extrude_obstacle,
    select_layout,
)
from .services.tracker_bifacial import (
    apply_near_shading,
    bifacial_infinite_sheds,
    single_axis_tracker,
    tracker_bifacial,
)


router = APIRouter(tags=["shading-3d"])


def _error(exc: Exception) -> HTTPException:
    if isinstance(exc, (ValueError, TypeError)):
        return HTTPException(status_code=400, detail=str(exc))
    return HTTPException(
        status_code=500,
        detail="3D solar model could not be processed",
    )


@router.post("/v1/layout/project-3d")
def layout_project_3d(req: Layout3DProjectionRequest):
    try:
        return project_layout_to_plane(req)
    except Exception as exc:
        raise _error(exc) from None


@router.post("/v1/shading/direct")
def shading_direct(req: ShadingSnapshotRequest):
    try:
        return evaluate_direct_shading(req).model_dump(mode="json")
    except Exception as exc:
        raise _error(exc) from None


@router.post("/v1/shading/obstacle-scene")
def shading_obstacle_scene(req: FoundationSceneShadingRequest):
    try:
        return evaluate_foundation_scene_shading(req).model_dump(mode="json")
    except Exception as exc:
        raise _error(exc) from None


@router.post("/v1/tracker/orientation")
def tracker(req: SingleAxisTrackerInput):
    try:
        return single_axis_tracker(req)
    except Exception as exc:
        raise _error(exc) from None


@router.post("/v1/bifacial/infinite-sheds")
def bifacial(req: BifacialIrradianceInput):
    try:
        return bifacial_infinite_sheds(req)
    except Exception as exc:
        raise _error(exc) from None


@router.post("/v1/shading/series")
def shading_series(req: Shading3DRequest):
    """Evaluate direct near-shading for module surfaces over explicit sun samples."""
    try:
        return evaluate_shading(req)
    except Exception as exc:
        raise _error(exc) from None


@router.post("/v1/shading/select-layout")
def shading_select_layout(req: ShadingLayoutSelectionRequest):
    """Select supplied 3D module candidates by an explicit weighted shade threshold."""
    try:
        return select_layout(req)
    except Exception as exc:
        raise _error(exc) from None


@router.post("/v1/shading/obstacle/extrude")
def shading_extrude_obstacle(req: ObstacleExtrusionRequest):
    """Extrude one explicit local-metric obstacle footprint into a triangle mesh."""
    try:
        return extrude_obstacle(req).model_dump(mode="json")
    except Exception as exc:
        raise _error(exc) from None


@router.post("/v1/tracker/bifacial")
def tracker_bifacial_irradiance(req: TrackerBifacialInput):
    """Calculate tracker orientation then infinite-sheds bifacial irradiance."""
    try:
        return tracker_bifacial(req)
    except Exception as exc:
        raise _error(exc) from None


@router.post("/v1/bifacial/near-shading")
def bifacial_near_shading(req: NearShadingAdjustmentInput):
    """Apply external near-obstacle direct shading without reapplying row shade."""
    try:
        return apply_near_shading(req)
    except Exception as exc:
        raise _error(exc) from None
