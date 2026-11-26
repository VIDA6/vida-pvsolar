"""Private project views using stored site coordinates and VIDA's existing XYZ engine."""

from __future__ import annotations
import hashlib, json, math
from pydantic import ValidationError
from pyproj import Proj
from shapely.affinity import affine_transform
from shapely.errors import ShapelyError
from shapely.geometry import mapping, shape
from shapely.ops import transform
from app.services.roof import pack_modules
from app.services import google_solar
from app.platform.layout3d import Layout3DProjectionRequest, project_layout_to_plane
from app.services.cloud_3d_export import layout_to_obj
from . import records
from .db import read, transaction, iso
from .security import new_token
from .errors import PanelError


def basis(user_id, project):
    from .project_record import get_record

    snapshot = project.get("external_snapshot") or {}
    facts = [
        f
        for f in get_record(user_id, project["id"])["facts"]
        if f.get("section") in {"site", "system", "constraints"}
    ]
    return hashlib.sha256(
        json.dumps(
            {"snapshot": snapshot, "geometry_facts": facts}, sort_keys=True
        ).encode()
    ).hexdigest()


def get(user_id, project_id):
    p = records.get_project(user_id, project_id)
    one = ((p.get("external_snapshot") or {}).get("stages") or {}).get("step1") or {}
    site = None
    lat, lng = one.get("lat"), one.get("lng")
    if (
        all(
            isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
            for v in [lat, lng]
        )
        and -90 <= lat <= 90
        and -180 <= lng <= 180
    ):
        site = {
            "latitude": lat,
            "longitude": lng,
            "source": "solarsanj.stage1",
            "label": p.get("location_note") or p["name"],
        }
    with read() as c:
        row = c.execute(
            "SELECT * FROM project_visualizations WHERE user_id=? AND project_id=? ORDER BY created_at DESC,id DESC LIMIT 1",
            (user_id, project_id),
        ).fetchone()
    geometry = None
    if row:
        geometry = {
            "id": row["id"],
            "created_at": row["created_at"],
            "stale": row["source_hash"] != basis(user_id, p),
            "layout": json.loads(row["result_json"]),
        }
    return {
        "site": site,
        "geometry": geometry,
        "engine": "vida_roof_plane_projection_v1",
        "required_3d_inputs": [
            "local_metric_module_footprints",
            "roof_or_ground_plane",
        ],
        "limitations": [
            "geometry_only",
            "no_structural_approval",
            "no_shadow_or_energy_simulation",
        ],
    }


def _pack_confirmed_site(site, raw):
    """Pack flush-mounted modules in orthonormal coordinates on one confirmed surface."""
    if not site or raw.get("confirmed") is not True:
        raise ValueError()
    width, height, setback, gap, azimuth, pitch, elevation = (
        float(raw[key]) for key in (
            "module_width_m", "module_length_m", "setback_m", "gap_m",
            "downslope_azimuth_deg", "pitch_deg", "reference_height_m",
        )
    )
    if not all(math.isfinite(n) for n in (width, height, setback, gap, azimuth, pitch, elevation)):
        raise ValueError()
    if not (0.1 <= min(width, height) <= max(width, height) <= 10 and
            0 <= pitch < 80 and 0 <= azimuth <= 360 and 0 <= min(setback, gap)):
        raise ValueError()
    direction = math.radians(azimuth)
    east, north = math.sin(direction), math.cos(direction)
    stretch = 1 / math.cos(math.radians(pitch))
    projection = Proj(proj="aeqd", lat_0=site["latitude"], lon_0=site["longitude"], datum="WGS84")
    def to_surface(raw_polygon):
        polygon = shape(raw_polygon)
        if polygon.geom_type != "Polygon" or polygon.is_empty or not polygon.is_valid or polygon.has_z:
            raise ValueError()
        local = transform(projection, polygon)
        if not all(math.isfinite(n) and abs(n) <= 5000 for n in local.bounds):
            raise ValueError()
        return mapping(affine_transform(local, [north, -east, east*stretch, north*stretch, 0, 0]))

    boundary = to_surface(raw["boundary"])
    exclusions = [to_surface(polygon) for polygon in raw["exclusions"]]
    orientation = raw.get("orientation")
    if orientation == "landscape":
        width, height = height, width
    elif orientation != "portrait":
        raise ValueError()
    packed = pack_modules(boundary, exclusions, "metric", width, height, gap, gap, 0, setback, 2001)
    if len(packed["features"]) > 2000:
        raise ValueError()
    for i, feature in enumerate(packed["features"], 1):
        horizontal = affine_transform(shape(feature["geometry"]), [north, east/stretch, -east, north/stretch, 0, 0])
        feature["geometry"] = mapping(horizontal)
        feature["properties"] = {"panel_id": f"panel-{i}"}
    slope = math.tan(math.radians(pitch))
    return {"input_crs": "metric", "feature_collection": packed,
            "plane": {"a": -east*slope, "b": -north*slope, "c": elevation}}


def save(user_id, project_id, raw):
    project = records.get_project(user_id, project_id)
    try:
        if len(json.dumps(raw, allow_nan=False).encode()) > 1_000_000:
            raise ValueError()
        if raw.get("input_crs") == "EPSG:4326":
            raw = _pack_confirmed_site(get(user_id, project_id)["site"], raw)
        if raw.get("input_crs") not in {"metric", "LOCAL_METRIC"}:
            raise ValueError()
        if not isinstance(raw.get("feature_collection"), dict) or raw[
            "feature_collection"
        ].get("crs"):
            raise ValueError()
        req = Layout3DProjectionRequest.model_validate(raw)
        features = req.feature_collection["features"]
        if not 1 <= len(features) <= 2000:
            raise ValueError()
        seen = set()
        for index, f in enumerate(features, 1):
            ring = f["geometry"]["coordinates"][0]
            if not 4 <= len(ring) <= 16:
                raise ValueError()
            for pt in ring:
                if len(pt) != 2 or any(
                    isinstance(n, bool)
                    or not isinstance(n, (int, float))
                    or not math.isfinite(n)
                    or abs(n) > 1e6
                    for n in pt
                ):
                    raise ValueError()
            if f.get("properties") is not None and not isinstance(
                f["properties"], dict
            ):
                raise ValueError()
            pid = (f.get("properties") or {}).get("panel_id") or f"panel-{index}"
            if pid is not None and (
                not isinstance(pid, str)
                or not pid
                or len(pid) > 80
                or any(ord(ch) < 32 for ch in pid)
                or pid in seen
            ):
                raise ValueError()
            if pid:
                seen.add(pid)
        result = project_layout_to_plane(req)
        for f in result["features"]:
            if any(
                not math.isfinite(n) or abs(n) > 1e6
                for pt in f["geometry"]["coordinates"][0]
                for n in pt
            ):
                raise ValueError()
        # Keep the engine output and export identical; never create illustrative panels.
        layout_to_obj(result)
    except (
        ValidationError,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        OverflowError,
        ShapelyError,
    ):
        raise PanelError(
            422,
            "LAYOUT_GEOMETRY_INVALID",
            "جانمایی معتبر متریک و صفحهٔ بام یا زمین لازم است؛ مختصات جغرافیایی را به‌جای متر وارد نکنید.",
        ) from None
    encoded = json.dumps(
        req.model_dump(mode="json"), sort_keys=True, separators=(",", ":")
    )
    source_hash = basis(user_id, project)
    digest = hashlib.sha256((source_hash + encoded).encode()).hexdigest()
    with transaction() as c:
        records._own_project(c, user_id, project_id)
        c.execute(
            "INSERT OR IGNORE INTO project_visualizations (id,user_id,project_id,content_hash,source_hash,inputs_json,result_json,created_at) VALUES (?,?,?,?,?,?,?,?)",
            (
                new_token(),
                user_id,
                project_id,
                digest,
                source_hash,
                encoded,
                json.dumps(result),
                iso(),
            ),
        )
    return get(user_id, project_id)


def obj(user_id, project_id):
    view = get(user_id, project_id)
    if not view["geometry"]:
        raise PanelError(
            404, "LAYOUT_NOT_FOUND", "برای این پروژه هنوز جانمایی سه‌بعدی ثبت نشده است."
        )
    if view["geometry"]["stale"]:
        raise PanelError(
            409,
            "LAYOUT_STALE",
            "دادهٔ مبنای پروژه تغییر کرده است؛ جانمایی را بازبینی کنید.",
        )
    return layout_to_obj(view["geometry"]["layout"])

async def preview(user_id, project_id):
    site = get(user_id, project_id)["site"]
    if not site:
        return {"status": "missing_coordinates"}
    if not google_solar.status()["configured"]:
        return {"status": "provider_unconfigured"}
    try:
        response = await google_solar.building_insights(site["latitude"], site["longitude"], "HIGH")
    except RuntimeError:
        return {"status": "provider_unavailable"}
    try:
        projection = Proj(proj="aeqd", lat_0=site["latitude"], lon_0=site["longitude"], datum="WGS84")
        bb = response["boundingBox"]
        if not (bb["sw"]["latitude"] <= site["latitude"] <= bb["ne"]["latitude"]
                and bb["sw"]["longitude"] <= site["longitude"] <= bb["ne"]["longitude"]):
            return {"status": "point_outside_building"}
        faces = []
        for segment in response["solarPotential"]["roofSegmentStats"][:100]:
            sw, ne = segment["boundingBox"]["sw"], segment["boundingBox"]["ne"]
            x0, y0 = projection(sw["longitude"], sw["latitude"])
            x1, y1 = projection(ne["longitude"], ne["latitude"])
            center = segment["center"]
            cx, cy = projection(center["longitude"], center["latitude"])
            pitch = math.radians(segment["pitchDegrees"])
            azimuth = math.radians(segment["azimuthDegrees"])
            height = segment["planeHeightAtCenterMeters"]
            ring = [[x, y, height - math.tan(pitch) * (
                (x-cx)*math.sin(azimuth) + (y-cy)*math.cos(azimuth)
            )] for x, y in [(x0,y0),(x1,y0),(x1,y1),(x0,y1),(x0,y0)]]
            if all(math.isfinite(value) and abs(value) < 10000 for point in ring for value in point):
                faces.append({"geometry": {"coordinates": [ring]}})
        return {"status": "preview" if faces else "missing_geometry", "features": faces}
    except (KeyError, TypeError, ValueError, OverflowError):
        return {"status": "missing_geometry"}
