"""Phase 9 GIS, solar-resource, site-intelligence and suitability API."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from .platform.gis import (
    DistanceMeasureRequest,
    GeocodeRequest,
    GeometryBinaryRequest,
    GeometryBufferRequest,
    GeometryTransformRequest,
    GeometryValidationRequest,
    KMLExportRequest,
    LocalXYRequest,
    MapBBoxRequest,
    ReverseGeocodeRequest,
    RoofPolygonRequest,
    TrueScaleLayoutRequest,
    UsableAreaRequest,
)
from .platform.site_intelligence import (
    SiteIntelligenceRequest,
    SiteSuitabilityRequest,
)
from .platform.solar_resource import SolarResourceQuery
from .services import gis, site_intelligence, solar_resource
from .security import safe_public_error_detail

router = APIRouter(tags=["site-intelligence"])


def _bad_request(exc: Exception) -> HTTPException:
    status = 503 if isinstance(exc, RuntimeError) else 400
    detail = safe_public_error_detail(
        exc,
        "Site provider unavailable" if status == 503 else "Invalid site request",
    )
    return HTTPException(status_code=status, detail=detail)


@router.post("/v1/gis/geometry/validate")
def geometry_validate(req: GeometryValidationRequest):
    return gis.validate_geometry(req).model_dump(mode="json")


@router.post("/v1/gis/geometry/metrics")
def geometry_metrics(req: GeometryValidationRequest):
    result = gis.validate_geometry(req)
    if not result.valid or result.normalized_geometry is None:
        raise HTTPException(status_code=400, detail=result.errors)
    try:
        return gis.geometry_metrics(
            result.normalized_geometry, req.crs
        ).model_dump(mode="json")
    except Exception as exc:
        raise _bad_request(exc) from None


@router.post("/v1/gis/geocode")
def geocode(req: GeocodeRequest):
    try:
        return gis.geocode(req.query).model_dump(mode="json")
    except Exception as exc:
        raise _bad_request(exc) from None


@router.post("/v1/gis/reverse-geocode")
def reverse_geocode(req: ReverseGeocodeRequest):
    try:
        return gis.reverse_geocode(req.latitude, req.longitude).model_dump(mode="json")
    except Exception as exc:
        raise _bad_request(exc) from None


@router.post("/v1/gis/map-bbox")
def map_bbox(req: MapBBoxRequest):
    try:
        return gis.get_map_bbox(req).model_dump(mode="json")
    except Exception as exc:
        raise _bad_request(exc) from None


@router.post("/v1/gis/roof-polygon")
def roof_polygon(req: RoofPolygonRequest):
    try:
        return gis.roof_polygon_from_points(req).model_dump(mode="json")
    except Exception as exc:
        raise _bad_request(exc) from None


@router.post("/v1/gis/measure-polygon")
def measure_polygon(req: GeometryValidationRequest):
    result = gis.validate_geometry(req)
    if not result.valid or result.normalized_geometry is None:
        raise HTTPException(status_code=400, detail=result.errors)
    try:
        return gis.measure_polygon(result.normalized_geometry, req.crs).model_dump(mode="json")
    except Exception as exc:
        raise _bad_request(exc) from None


@router.post("/v1/gis/measure-distance")
def measure_distance(req: DistanceMeasureRequest):
    try:
        return gis.measure_distance(req).model_dump(mode="json")
    except Exception as exc:
        raise _bad_request(exc) from None


@router.post("/v1/gis/local-xy")
def local_xy(req: LocalXYRequest):
    try:
        return gis.coordinate_to_local_xy(req).model_dump(mode="json")
    except Exception as exc:
        raise _bad_request(exc) from None


@router.post("/v1/gis/export-kml")
def export_kml(req: KMLExportRequest):
    try:
        return {"kml": gis.export_kml(req), "crs": "EPSG:4326"}
    except Exception as exc:
        raise _bad_request(exc) from None


@router.post("/v1/gis/true-scale-layout")
def true_scale_layout(req: TrueScaleLayoutRequest):
    try:
        return gis.true_scale_layout(req).model_dump(mode="json")
    except Exception as exc:
        raise _bad_request(exc) from None


@router.post("/v1/gis/geometry/transform")
def geometry_transform(req: GeometryTransformRequest):
    try:
        return {
            "geometry": gis.transform_geometry(req),
            "source_crs": req.source_crs,
            "target_crs": req.target_crs,
        }
    except Exception as exc:
        raise _bad_request(exc) from None


@router.post("/v1/gis/geometry/buffer")
def geometry_buffer(req: GeometryBufferRequest):
    try:
        return gis.buffer_geometry(req).model_dump(mode="json")
    except Exception as exc:
        raise _bad_request(exc) from None


@router.post("/v1/gis/geometry/operate")
def geometry_operate(req: GeometryBinaryRequest):
    try:
        return gis.binary_operation(req).model_dump(mode="json")
    except Exception as exc:
        raise _bad_request(exc) from None


@router.post("/v1/site/usable-area")
def site_usable_area(req: UsableAreaRequest):
    try:
        return gis.usable_area(req).model_dump(mode="json")
    except Exception as exc:
        raise _bad_request(exc) from None
@router.post("/v1/solar-resource/query")
async def solar_resource_query(req: SolarResourceQuery):
    try:
        return (
            await solar_resource.query_resource(req)
        ).model_dump(mode="json")
    except Exception as exc:
        raise _bad_request(exc) from None


@router.get("/v1/site/providers/status")
def site_providers_status():
    return solar_resource.provider_status().model_dump(mode="json")


@router.post("/v1/site/intelligence")
def site_intelligence_build(req: SiteIntelligenceRequest):
    try:
        return site_intelligence.build_site_intelligence(
            req
        ).model_dump(mode="json")
    except Exception as exc:
        raise _bad_request(exc) from None


@router.post("/v1/site/suitability")
def site_suitability(req: SiteSuitabilityRequest):
    try:
        return site_intelligence.evaluate_suitability(
            req
        ).model_dump(mode="json")
    except Exception as exc:
        raise _bad_request(exc) from None


from .services.commercial_imagery import ImagerySearchRequest, search_imagery, provider_status as imagery_provider_status

@router.get("/v1/site/imagery/providers")
def commercial_imagery_status():
    return imagery_provider_status()

@router.post("/v1/site/imagery/search")
async def commercial_imagery_search(req: ImagerySearchRequest):
    return await search_imagery(req)
