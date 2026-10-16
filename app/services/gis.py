"""CRS-safe GIS engine for Vida PVSolar Phase 9."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Callable

from pyproj import CRS, Transformer
from shapely.geometry import Point, Polygon, mapping, shape
from shapely.geometry.base import BaseGeometry
from shapely.ops import transform, unary_union
from shapely.validation import make_valid

from ..config import settings
from ..platform.evidence import safe_tree
from ..platform.gis import (
    DistanceMeasureRequest,
    DistanceMeasureResult,
    GeocodeProvider,
    GeocodeResult,
    GeometryBinaryRequest,
    GeometryBufferRequest,
    GeometryMetrics,
    GeometryOperationResult,
    GeometryTransformRequest,
    GeometryValidationRequest,
    GeometryValidationResult,
    KMLExportRequest,
    LocalXYRequest,
    LocalXYResult,
    MapBBoxRequest,
    MapBBoxResult,
    RoofPolygonRequest,
    RoofPolygonResult,
    TrueScaleLayoutRequest,
    TrueScaleLayoutResult,
    UTMSelection,
    UsableAreaRequest,
    UsableAreaResult,
)

_ALLOWED_INPUT_TYPES = {
    "Point", "LineString", "Polygon", "MultiPolygon",
    "MultiPoint", "MultiLineString", "GeometryCollection",
}


@dataclass(frozen=True)
class _MetricContext:
    geometry: BaseGeometry
    back: Callable[[BaseGeometry], BaseGeometry]
    selection: UTMSelection


def _crs(value: str) -> CRS:
    try:
        return CRS.from_user_input(value)
    except Exception as exc:
        raise ValueError("UNSUPPORTED_CRS") from exc


def _coordinate_positions(value, depth: int = 0) -> int:
    if depth > 30:
        raise ValueError("GEOMETRY_NESTING_LIMIT_EXCEEDED")
    if not isinstance(value, (list, tuple)):
        return 0
    if (
        len(value) >= 2
        and isinstance(value[0], (int, float))
        and not isinstance(value[0], bool)
        and isinstance(value[1], (int, float))
        and not isinstance(value[1], bool)
    ):
        return 1
    return sum(_coordinate_positions(item, depth + 1) for item in value)


def _geometry_coordinate_count(value: dict, depth: int = 0) -> int:
    if depth > 30:
        raise ValueError("GEOMETRY_NESTING_LIMIT_EXCEEDED")
    total = 0
    coordinates = value.get("coordinates")
    if coordinates is not None:
        total += _coordinate_positions(coordinates, depth + 1)
    geometries = value.get("geometries")
    if isinstance(geometries, list):
        for geometry in geometries:
            if isinstance(geometry, dict):
                total += _geometry_coordinate_count(geometry, depth + 1)
    nested = value.get("geometry")
    if isinstance(nested, dict):
        total += _geometry_coordinate_count(nested, depth + 1)
    return total


def _shape(value: dict) -> BaseGeometry:
    try:
        safe_tree(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("UNSAFE_GEOMETRY_METADATA") from exc
    if _geometry_coordinate_count(value) > settings.gis_max_coordinates:
        raise ValueError("GEOMETRY_VERTEX_LIMIT_EXCEEDED")
    try:
        geom = shape(value)
    except Exception as exc:
        raise ValueError("INVALID_GEOMETRY") from exc
    if geom.is_empty:
        raise ValueError("SITE_GEOMETRY_EMPTY")
    if geom.geom_type not in _ALLOWED_INPUT_TYPES:
        raise ValueError(f"INVALID_GEOMETRY_TYPE:{geom.geom_type}")
    if not all(math.isfinite(float(v)) for v in geom.bounds):
        raise ValueError("INVALID_COORDINATE")
    return geom
def _validate_geographic_bounds(geom: BaseGeometry, crs: CRS) -> None:
    if not crs.is_geographic:
        return
    wgs = CRS.from_epsg(4326)
    if crs != wgs:
        fwd = Transformer.from_crs(crs, wgs, always_xy=True).transform
        geom = transform(fwd, geom)
    minx, miny, maxx, maxy = geom.bounds
    if minx < -180 or maxx > 180 or miny < -90 or maxy > 90:
        raise ValueError("INVALID_COORDINATE")


def validate_geometry(req: GeometryValidationRequest) -> GeometryValidationResult:
    original = req.geometry
    safe_original = original
    errors: list[str] = []
    warnings: list[str] = []
    normalized: dict | None = None
    repair_applied = False
    repair_method: str | None = None
    geometry_type: str | None = None
    try:
        safe_tree(original)
    except (TypeError, ValueError):
        return GeometryValidationResult(
            valid=False,
            geometry_type=None,
            original_geometry={},
            normalized_geometry=None,
            crs=req.crs,
            errors=["UNSAFE_GEOMETRY_METADATA"],
            warnings=[],
        )
    try:
        crs = _crs(req.crs)
        geom = _shape(original)
        geometry_type = geom.geom_type
        _validate_geographic_bounds(geom, crs)
        if not geom.is_valid:
            if not req.allow_safe_repair:
                errors.append("INVALID_GEOMETRY")
            else:
                repaired = make_valid(geom)
                if repaired.is_empty or not repaired.is_valid:
                    errors.append("GEOMETRY_REPAIR_FAILED")
                else:
                    geom = repaired
                    repair_applied = True
                    repair_method = "shapely.make_valid"
                    warnings.append("GEOMETRY_REPAIRED")
        if not errors:
            normalized = mapping(geom)
    except ValueError as exc:
        code = str(exc)
        errors.append(code)
        if code in {"GEOMETRY_VERTEX_LIMIT_EXCEEDED", "GEOMETRY_NESTING_LIMIT_EXCEEDED", "UNSAFE_GEOMETRY_METADATA"}:
            safe_original = {}
    return GeometryValidationResult(
        valid=not errors,
        geometry_type=geometry_type,
        original_geometry=safe_original,
        normalized_geometry=normalized,
        crs=req.crs,
        repair_applied=repair_applied,
        repair_method=repair_method,
        errors=errors,
        warnings=warnings,
    )


def _utm_zone(lon: float) -> int:
    return min(60, max(1, int((lon + 180.0) // 6.0) + 1))


def _to_wgs84(geom: BaseGeometry, source_crs: CRS) -> BaseGeometry:
    if source_crs == CRS.from_epsg(4326):
        return geom
    fwd = Transformer.from_crs(source_crs, "EPSG:4326", always_xy=True).transform
    return transform(fwd, geom)
def _metric_context(geom: BaseGeometry, crs_text: str) -> _MetricContext:
    source = _crs(crs_text)
    _validate_geographic_bounds(geom, source)

    if source.is_projected:
        unit_factors = [
            axis.unit_conversion_factor
            for axis in source.axis_info
            if axis.unit_conversion_factor is not None
        ]
        meter_units = bool(unit_factors) and all(
            math.isclose(float(x), 1.0, rel_tol=0, abs_tol=1e-12)
            for x in unit_factors[:2]
        )
        if meter_units:
            return _MetricContext(
                geometry=geom,
                back=lambda g: g,
                selection=UTMSelection(
                    epsg=source.to_epsg(),
                    crs=source.to_string(),
                    zone=None,
                    hemisphere=None,
                    crosses_utm_zone=False,
                    method="PROJECTED_INPUT",
                ),
            )

    wgs = _to_wgs84(geom, source)
    centroid = wgs.centroid
    lon, lat = float(centroid.x), float(centroid.y)
    minx, _, maxx, _ = wgs.bounds
    crosses = (
        maxx - minx > 180
        or _utm_zone(minx) != _utm_zone(maxx)
    )

    if -80 <= lat <= 84 and not crosses:
        zone = _utm_zone(lon)
        epsg = (32600 if lat >= 0 else 32700) + zone
        target = CRS.from_epsg(epsg)
        selection = UTMSelection(
            epsg=epsg,
            crs=f"EPSG:{epsg}",
            zone=zone,
            hemisphere="N" if lat >= 0 else "S",
            crosses_utm_zone=False,
            method="UTM",
        )
    else:
        target = CRS.from_proj4(
            f"+proj=aeqd +lat_0={lat:.12f} +lon_0={lon:.12f} "
            "+datum=WGS84 +units=m +no_defs"
        )
        selection = UTMSelection(
            epsg=None,
            crs=target.to_string(),
            zone=None,
            hemisphere="N" if lat >= 0 else "S",
            crosses_utm_zone=crosses,
            method="LOCAL_AEQD",
            warning="CROSS_UTM_ZONE_LOCAL_PROJECTION" if crosses else None,
        )

    fwd_wgs = Transformer.from_crs("EPSG:4326", target, always_xy=True).transform
    inv_wgs = Transformer.from_crs(target, "EPSG:4326", always_xy=True).transform
    if source == CRS.from_epsg(4326):
        back = lambda g: transform(inv_wgs, g)
    else:
        to_source = Transformer.from_crs("EPSG:4326", source, always_xy=True).transform
        back = lambda g: transform(to_source, transform(inv_wgs, g))
    return _MetricContext(
        geometry=transform(fwd_wgs, wgs),
        back=back,
        selection=selection,
    )
def geometry_metrics(geometry: dict, crs: str) -> GeometryMetrics:
    geom = _shape(geometry)
    ctx = _metric_context(geom, crs)
    metric = ctx.geometry
    centroid_metric = metric.centroid
    wgs_centroid = _to_wgs84(geom.centroid, _crs(crs))
    area = float(metric.area) if metric.geom_type in {"Polygon", "MultiPolygon"} else 0.0
    return GeometryMetrics(
        geometry_type=geom.geom_type,
        input_crs=crs,
        working_crs=ctx.selection.crs,
        area_m2=max(0.0, area),
        perimeter_m=max(0.0, float(metric.length)),
        centroid_longitude=float(wgs_centroid.x),
        centroid_latitude=float(wgs_centroid.y),
        centroid_x=float(centroid_metric.x),
        centroid_y=float(centroid_metric.y),
        bounds=tuple(float(x) for x in geom.bounds),
        crosses_utm_zone=ctx.selection.crosses_utm_zone,
        accuracy_note=(
            "Metric calculations use the supplied projected CRS when metre-based, "
            "otherwise a local UTM or azimuthal-equidistant projection. Accuracy is "
            "limited by input geometry and is not survey certification."
        ),
    )


def transform_geometry(req: GeometryTransformRequest) -> dict:
    geom = _shape(req.geometry)
    src = _crs(req.source_crs)
    dst = _crs(req.target_crs)
    try:
        fn = Transformer.from_crs(src, dst, always_xy=True).transform
        return mapping(transform(fn, geom))
    except Exception as exc:
        raise ValueError("CRS_TRANSFORM_FAILED") from exc


def buffer_geometry(req: GeometryBufferRequest) -> GeometryOperationResult:
    geom = _shape(req.geometry)
    ctx = _metric_context(geom, req.crs)
    out_metric = ctx.geometry.buffer(req.distance_m)
    return GeometryOperationResult(
        operation="BUFFER",
        geometry=mapping(ctx.back(out_metric)),
        value=float(out_metric.area) if out_metric.geom_type in {"Polygon", "MultiPolygon"} else None,
        unit="m2" if out_metric.geom_type in {"Polygon", "MultiPolygon"} else None,
        input_crs=req.crs,
        working_crs=ctx.selection.crs,
        warnings=[ctx.selection.warning] if ctx.selection.warning else [],
    )
def binary_operation(req: GeometryBinaryRequest) -> GeometryOperationResult:
    left = _shape(req.left)
    right = _shape(req.right)
    ctx = _metric_context(left, req.crs)
    source = _crs(req.crs)
    target = _crs(ctx.selection.crs)
    if source == target:
        right_metric = right
    else:
        fn = Transformer.from_crs(source, target, always_xy=True).transform
        right_metric = transform(fn, right)

    op = req.operation
    geometry = None
    value: float | bool | None = None
    unit: str | None = None
    if op == "INTERSECTION":
        geometry = mapping(ctx.back(ctx.geometry.intersection(right_metric)))
    elif op == "DIFFERENCE":
        geometry = mapping(ctx.back(ctx.geometry.difference(right_metric)))
    elif op == "UNION":
        geometry = mapping(ctx.back(ctx.geometry.union(right_metric)))
    elif op == "CONTAINS":
        value = bool(ctx.geometry.contains(right_metric))
    elif op == "INTERSECTS":
        value = bool(ctx.geometry.intersects(right_metric))
    elif op == "DISTANCE":
        value = max(0.0, float(ctx.geometry.distance(right_metric)))
        unit = "m"
    else:
        raise ValueError(f"UNSUPPORTED_GEOMETRY_OPERATION:{op}")

    return GeometryOperationResult(
        operation=op,
        geometry=geometry,
        value=value,
        unit=unit,
        input_crs=req.crs,
        working_crs=ctx.selection.crs,
        warnings=[ctx.selection.warning] if ctx.selection.warning else [],
    )


def _transform_between(
    geom: BaseGeometry, source_crs: str, target_crs: str
) -> BaseGeometry:
    src = _crs(source_crs)
    dst = _crs(target_crs)
    if src == dst:
        return geom
    fn = Transformer.from_crs(src, dst, always_xy=True).transform
    return transform(fn, geom)
def usable_area(req: UsableAreaRequest) -> UsableAreaResult:
    site = _shape(req.site_geometry)
    if site.geom_type not in {"Polygon", "MultiPolygon"}:
        raise ValueError("Usable area requires Polygon or MultiPolygon site geometry")
    ctx = _metric_context(site, req.site_crs)
    gross = ctx.geometry
    usable = gross.buffer(-req.boundary_setback_m) if req.boundary_setback_m else gross
    warnings: list[str] = []
    if ctx.selection.warning:
        warnings.append(ctx.selection.warning)
    hard_ids: list[str] = []
    hard_geoms: list[BaseGeometry] = []

    for item in req.exclusions:
        if item.hard_or_soft != "HARD":
            warnings.append(f"SOFT_EXCLUSION_NOT_SUBTRACTED:{item.exclusion_id}")
            continue
        ex = _shape(item.geometry)
        ex_metric = _transform_between(ex, item.crs, ctx.selection.crs)
        if item.buffer_distance_m:
            ex_metric = ex_metric.buffer(item.buffer_distance_m)
        hard_geoms.append(ex_metric)
        hard_ids.append(item.exclusion_id)

    if hard_geoms and not usable.is_empty:
        usable = usable.difference(unary_union(hard_geoms))
    if not usable.is_valid and not usable.is_empty:
        usable = make_valid(usable)
    gross_area = max(0.0, float(gross.area))
    usable_area_m2 = 0.0 if usable.is_empty else max(0.0, float(usable.area))
    excluded = max(0.0, gross_area - usable_area_m2)
    fraction = usable_area_m2 / gross_area if gross_area > 0 else 0.0

    return UsableAreaResult(
        gross_geometry=req.site_geometry,
        usable_geometry=None if usable.is_empty else mapping(ctx.back(usable)),
        site_crs=req.site_crs,
        working_crs=ctx.selection.crs,
        gross_area_m2=gross_area,
        excluded_area_m2=excluded,
        usable_area_m2=usable_area_m2,
        usable_fraction=min(1.0, max(0.0, fraction)),
        output_geometry_type=None if usable.is_empty else usable.geom_type,
        exclusion_ids=hard_ids,
        warnings=warnings,
    )


# Provider-neutral geocoding boundary. No provider is enabled by default.
_geocode_provider: GeocodeProvider | None = None


def configure_geocode_provider(provider: GeocodeProvider | None) -> None:
    global _geocode_provider
    _geocode_provider = provider


def geocode(query: str, provider: GeocodeProvider | None = None) -> GeocodeResult:
    normalized = query.strip()
    if not normalized or len(normalized) > 512:
        raise ValueError("Geocode query must contain 1 to 512 characters")
    selected = provider or _geocode_provider
    if selected is None:
        raise RuntimeError("GEOCODE_PROVIDER_UNCONFIGURED")
    result = selected.geocode(normalized)
    return GeocodeResult.model_validate(result)


def reverse_geocode(
    latitude: float,
    longitude: float,
    provider: GeocodeProvider | None = None,
) -> GeocodeResult:
    if not math.isfinite(latitude) or not math.isfinite(longitude):
        raise ValueError("Coordinates must be finite")
    if not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
        raise ValueError("INVALID_COORDINATE")
    selected = provider or _geocode_provider
    if selected is None:
        raise RuntimeError("GEOCODE_PROVIDER_UNCONFIGURED")
    result = selected.reverse_geocode(latitude, longitude)
    return GeocodeResult.model_validate(result)


def get_map_bbox(req: MapBBoxRequest) -> MapBBoxResult:
    if req.geometry is not None:
        geom = _shape(req.geometry)
        source = _crs(req.crs)
        _validate_geographic_bounds(geom, source)
        wgs = _to_wgs84(geom, source)
        min_lon, min_lat, max_lon, max_lat = map(float, wgs.bounds)
        return MapBBoxResult(
            min_longitude=min_lon,
            min_latitude=min_lat,
            max_longitude=max_lon,
            max_latitude=max_lat,
            source_crs=req.crs,
            working_crs="EPSG:4326",
        )

    point = Point(float(req.longitude), float(req.latitude))
    ctx = _metric_context(point, "EPSG:4326")
    buffered = ctx.geometry.buffer(float(req.radius_m))
    wgs = ctx.back(buffered)
    min_lon, min_lat, max_lon, max_lat = map(float, wgs.bounds)
    return MapBBoxResult(
        min_longitude=min_lon,
        min_latitude=min_lat,
        max_longitude=max_lon,
        max_latitude=max_lat,
        source_crs="EPSG:4326",
        working_crs=ctx.selection.crs,
    )


def roof_polygon_from_points(req: RoofPolygonRequest) -> RoofPolygonResult:
    coords = [(float(point.x), float(point.y)) for point in req.points]
    if len(set(coords)) < 3:
        raise ValueError("Roof polygon requires at least three distinct points")
    polygon = Polygon(coords)
    candidate = mapping(polygon)
    validation = validate_geometry(
        GeometryValidationRequest(
            geometry=candidate,
            crs=req.crs,
            allow_safe_repair=req.allow_safe_repair,
        )
    )
    if not validation.valid or validation.normalized_geometry is None:
        raise ValueError(";".join(validation.errors) or "INVALID_GEOMETRY")
    normalized = validation.normalized_geometry
    normalized_shape = _shape(normalized)
    if normalized_shape.geom_type != "Polygon":
        raise ValueError("Roof point sequence must resolve to one Polygon")
    metrics = geometry_metrics(normalized, req.crs)
    return RoofPolygonResult(
        geometry=normalized,
        crs=req.crs,
        area_m2=metrics.area_m2,
        perimeter_m=metrics.perimeter_m,
        centroid_longitude=metrics.centroid_longitude,
        centroid_latitude=metrics.centroid_latitude,
        working_crs=metrics.working_crs,
        source=req.source,
        accuracy_note=metrics.accuracy_note,
    )


def measure_polygon(geometry: dict, crs: str) -> GeometryMetrics:
    geom = _shape(geometry)
    if geom.geom_type not in {"Polygon", "MultiPolygon"}:
        raise ValueError("Polygon or MultiPolygon geometry required")
    return geometry_metrics(geometry, crs)


def measure_distance(req: DistanceMeasureRequest) -> DistanceMeasureResult:
    result = binary_operation(
        GeometryBinaryRequest(
            left=req.left,
            right=req.right,
            crs=req.crs,
            operation="DISTANCE",
        )
    )
    if not isinstance(result.value, (int, float)):
        raise RuntimeError("Distance calculation returned no numeric result")
    return DistanceMeasureResult(
        distance_m=max(0.0, float(result.value)),
        input_crs=req.crs,
        working_crs=result.working_crs,
        accuracy_note=(
            "Distance uses the supplied metre-based projected CRS when valid; otherwise "
            "Vida selects a local metric projection. Accuracy is limited by input geometry "
            "and is not survey certification."
        ),
    )


def coordinate_to_local_xy(req: LocalXYRequest) -> LocalXYResult:
    source = _crs(req.crs)
    coordinate = Point(req.coordinate.x, req.coordinate.y)
    origin = Point(req.origin.x, req.origin.y)
    _validate_geographic_bounds(coordinate, source)
    _validate_geographic_bounds(origin, source)

    to_wgs = Transformer.from_crs(source, "EPSG:4326", always_xy=True)
    lon, lat = to_wgs.transform(req.coordinate.x, req.coordinate.y)
    origin_lon, origin_lat = to_wgs.transform(req.origin.x, req.origin.y)
    if not all(math.isfinite(v) for v in (lon, lat, origin_lon, origin_lat)):
        raise ValueError("CRS_TRANSFORM_FAILED")

    local = CRS.from_proj4(
        f"+proj=aeqd +lat_0={origin_lat:.12f} +lon_0={origin_lon:.12f} "
        "+datum=WGS84 +units=m +no_defs"
    )
    to_local = Transformer.from_crs("EPSG:4326", local, always_xy=True)
    x, y = to_local.transform(lon, lat)
    x0, y0 = to_local.transform(origin_lon, origin_lat)
    return LocalXYResult(
        x_east_m=float(x - x0),
        y_north_m=float(y - y0),
        input_crs=req.crs,
        working_crs=local.to_string(),
        origin=req.origin,
        local_frame_definition=(
            "Local azimuthal-equidistant frame centered on the supplied origin; "
            "x is east-positive and y is north-positive."
        ),
    )


def _geometry_to_wgs84(geometry: dict, source_crs: str) -> dict:
    if _crs(source_crs) == CRS.from_epsg(4326):
        _shape(geometry)
        return geometry
    return transform_geometry(
        GeometryTransformRequest(
            geometry=geometry,
            source_crs=source_crs,
            target_crs="EPSG:4326",
        )
    )


def export_kml(req: KMLExportRequest) -> str:
    from . import kml as kml_service

    value = req.geometry
    kind = value.get("type") if isinstance(value, dict) else None
    if kind == "FeatureCollection":
        features = []
        for index, feature in enumerate(value.get("features", []), start=1):
            if not isinstance(feature, dict) or not isinstance(feature.get("geometry"), dict):
                raise ValueError(f"Invalid feature at index {index}")
            features.append({
                "type": "Feature",
                "properties": dict(feature.get("properties") or {}),
                "geometry": _geometry_to_wgs84(feature["geometry"], req.crs),
            })
        fc = {"type": "FeatureCollection", "features": features}
    elif kind == "Feature":
        if not isinstance(value.get("geometry"), dict):
            raise ValueError("Feature geometry is required")
        fc = {
            "type": "FeatureCollection",
            "features": [{
                "type": "Feature",
                "properties": dict(value.get("properties") or {}),
                "geometry": _geometry_to_wgs84(value["geometry"], req.crs),
            }],
        }
    else:
        fc = {
            "type": "FeatureCollection",
            "features": [{
                "type": "Feature",
                "properties": {},
                "geometry": _geometry_to_wgs84(value, req.crs),
            }],
        }
    return kml_service.feature_collection_to_kml(req.name, fc)


def true_scale_layout(req: TrueScaleLayoutRequest) -> TrueScaleLayoutResult:
    from . import roof as roof_service

    if not all(math.isfinite(v) for v in (
        req.module_width_m,
        req.module_height_m,
        req.orientation_deg,
        req.gap_x_m,
        req.gap_y_m,
        req.setback_m,
    )):
        raise ValueError("Layout quantities must be finite")

    boundary_validation = validate_geometry(
        GeometryValidationRequest(geometry=req.boundary, crs=req.crs)
    )
    if not boundary_validation.valid or boundary_validation.normalized_geometry is None:
        raise ValueError(";".join(boundary_validation.errors) or "INVALID_GEOMETRY")
    if _shape(boundary_validation.normalized_geometry).geom_type not in {"Polygon", "MultiPolygon"}:
        raise ValueError("Layout boundary must be Polygon or MultiPolygon")

    # Pack in the same canonical metric context used by the rest of the GIS
    # facade.  Converting projected input through WGS84 and then back into a
    # local UTM grid can move mathematically coincident edges by enough to
    # change deterministic panel containment at exact setback/exclusion
    # boundaries.  A single metric working frame avoids that round-trip while
    # still supporting geographic and non-metre projected inputs.
    boundary_geom = _shape(boundary_validation.normalized_geometry)
    ctx = _metric_context(boundary_geom, req.crs)
    boundary_metric = mapping(ctx.geometry)

    exclusions_metric: list[dict] = []
    for exclusion in req.exclusions:
        validation = validate_geometry(
            GeometryValidationRequest(geometry=exclusion, crs=req.crs)
        )
        if not validation.valid or validation.normalized_geometry is None:
            raise ValueError(";".join(validation.errors) or "INVALID_GEOMETRY")
        exclusion_geom = _shape(validation.normalized_geometry)
        exclusion_working = _transform_between(
            exclusion_geom,
            req.crs,
            ctx.selection.crs,
        )
        exclusions_metric.append(mapping(exclusion_working))

    raw = roof_service.pack_modules(
        boundary_metric,
        exclusions_metric,
        "metric",
        req.module_width_m,
        req.module_height_m,
        req.gap_x_m,
        req.gap_y_m,
        req.orientation_deg,
        req.setback_m,
        req.max_module_count,
    )
    module_polygons = [
        mapping(ctx.back(_shape(feature["geometry"])))
        for feature in raw["features"]
    ]

    gross_area = measure_polygon(boundary_validation.normalized_geometry, req.crs).area_m2
    usable_area = max(0.0, float(raw["summary"].get("usable_area_m2", 0.0)))
    packed_area = max(0.0, float(raw["summary"].get("packed_module_area_m2", 0.0)))
    coverage = packed_area / usable_area if usable_area > 0 else 0.0
    return TrueScaleLayoutResult(
        module_polygons=module_polygons,
        module_count=int(raw["summary"].get("panel_count", len(module_polygons))),
        gross_area_m2=gross_area,
        usable_area_m2=usable_area,
        packed_module_area_m2=packed_area,
        coverage_fraction=min(1.0, max(0.0, coverage)),
        orientation_deg=req.orientation_deg,
        input_crs=req.crs,
        working_crs=ctx.selection.crs,
        accuracy_note=(
            "True-scale packing reuses Vida's existing module-packing engine and CRS-safe "
            "projection path. It is engineering layout geometry, not survey certification."
        ),
    )
