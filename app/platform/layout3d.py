"""Project a metric 2D module layout onto a fitted roof plane.

This bridge turns the existing pack_modules output into explicit XYZ module
footprints and deterministic shade-sampling points. It is geometric projection,
not structural/BIM certification.
"""
from __future__ import annotations

import math
from typing import Annotated, Literal

from pydantic import Field, model_validator
from shapely.geometry import Polygon, shape

from .models import Model
from .shading3d import Point3D, ShadeSample


FiniteFloat = Annotated[float, Field(allow_inf_nan=False)]


class PlaneEquation(Model):
    a: FiniteFloat
    b: FiniteFloat
    c: FiniteFloat

    def z(self, x: float, y: float) -> float:
        return float(self.a * x + self.b * y + self.c)


class Layout3DProjectionRequest(Model):
    feature_collection: dict
    plane: PlaneEquation
    input_crs: Literal["metric", "LOCAL_METRIC"] = "metric"
    sample_mode: Literal["CENTROID", "CENTROID_AND_VERTICES"] = (
        "CENTROID_AND_VERTICES"
    )
    sample_clearance_m: Annotated[float, Field(ge=0, le=1)] = 0.01

    @model_validator(mode="after")
    def validate_collection(self):
        collection = self.feature_collection
        if collection.get("type") != "FeatureCollection":
            raise ValueError("feature_collection must be a FeatureCollection")
        features = collection.get("features")
        if not isinstance(features, list):
            raise ValueError("FeatureCollection.features must be a list")
        if len(features) > 50000:
            raise ValueError("3D layout is limited to 50,000 module features")
        return self


def _xyz(plane: PlaneEquation, x: float, y: float) -> list[float]:
    x = float(x)
    y = float(y)
    if not math.isfinite(x) or not math.isfinite(y):
        raise ValueError("Module coordinates must be finite")
    return [x, y, plane.z(x, y)]


def project_layout_to_plane(req: Layout3DProjectionRequest) -> dict:
    features_out: list[dict] = []
    samples: list[ShadeSample] = []
    z_values: list[float] = []

    for index, feature in enumerate(
        req.feature_collection.get("features", []),
        start=1,
    ):
        if not isinstance(feature, dict) or feature.get("type") != "Feature":
            raise ValueError("Every layout item must be a GeoJSON Feature")
        geometry = feature.get("geometry")
        polygon = shape(geometry)
        if not isinstance(polygon, Polygon) or polygon.is_empty:
            raise ValueError("Every module footprint must be a nonempty Polygon")
        if not polygon.is_valid:
            raise ValueError("Module footprint polygons must be valid")
        if polygon.interiors:
            raise ValueError("Module footprint polygons cannot contain holes")

        exterior_xy = [
            (float(x), float(y))
            for x, y, *_ in polygon.exterior.coords
        ]
        exterior_xyz = [
            _xyz(req.plane, x, y)
            for x, y in exterior_xy
        ]
        z_values.extend(point[2] for point in exterior_xyz)

        properties = dict(feature.get("properties") or {})
        panel_id = str(properties.get("panel_id") or f"panel-{index}")
        properties["panel_id"] = panel_id
        properties["geometry_mode"] = "ROOF_PLANE_XYZ"
        properties["plane_equation"] = {
            "a": req.plane.a,
            "b": req.plane.b,
            "c": req.plane.c,
        }

        features_out.append(
            {
                "type": "Feature",
                "properties": properties,
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [exterior_xyz],
                },
            }
        )

        centroid = polygon.centroid
        centroid_point = Point3D(
            x_m=float(centroid.x),
            y_m=float(centroid.y),
            z_m=req.plane.z(float(centroid.x), float(centroid.y))
            + req.sample_clearance_m,
        )
        samples.append(
            ShadeSample(
                sample_id=f"{panel_id}.centroid",
                surface_id=panel_id,
                point=centroid_point,
            )
        )

        if req.sample_mode == "CENTROID_AND_VERTICES":
            unique_vertices = exterior_xy[:-1] if exterior_xy[:1] == exterior_xy[-1:] else exterior_xy
            for vertex_index, (x, y) in enumerate(unique_vertices, start=1):
                samples.append(
                    ShadeSample(
                        sample_id=f"{panel_id}.vertex.{vertex_index}",
                        surface_id=panel_id,
                        point=Point3D(
                            x_m=x,
                            y_m=y,
                            z_m=req.plane.z(x, y) + req.sample_clearance_m,
                        ),
                    )
                )

    return {
        "type": "FeatureCollection",
        "features": features_out,
        "summary": {
            "module_count": len(features_out),
            "sample_count": len(samples),
            "z_min_m": min(z_values) if z_values else None,
            "z_max_m": max(z_values) if z_values else None,
            "input_crs": req.input_crs,
            "working_crs": "LOCAL_METRIC_XYZ",
            "method": "vida_roof_plane_projection_v1",
            "limitations": [
                "Input layout coordinates must already be local metric coordinates.",
                "The fitted plane is treated as authoritative geometry for projection.",
                "Projection does not validate roof structure, module mounting, survey accuracy or constructability.",
            ],
        },
        "shade_samples": [
            sample.model_dump(mode="json")
            for sample in samples
        ],
    }
