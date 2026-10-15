from __future__ import annotations
from html import escape
from typing import Any


def _coords_ring(coords):
    return " ".join(f"{float(x):.8f},{float(y):.8f},0" for x, y, *rest in coords)


def feature_collection_to_kml(name: str, fc: dict[str, Any]) -> str:
    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<kml xmlns="http://www.opengis.net/kml/2.2"><Document>',
        f'<name>{escape(name)}</name>'
    ]
    for i, f in enumerate(fc.get("features", []), start=1):
        props = f.get("properties", {}) or {}
        geom = f.get("geometry", {}) or {}
        gtype = geom.get("type")
        coords = geom.get("coordinates")
        title = str(props.get("name") or props.get("panel_id") or f"feature-{i}")
        desc = escape(str(props))
        parts.append(f'<Placemark><name>{escape(title)}</name><description>{desc}</description>')
        if gtype == "Point":
            x, y = coords[:2]
            parts.append(f'<Point><coordinates>{float(x):.8f},{float(y):.8f},0</coordinates></Point>')
        elif gtype == "LineString":
            parts.append(f'<LineString><coordinates>{_coords_ring(coords)}</coordinates></LineString>')
        elif gtype == "Polygon":
            outer = coords[0]
            parts.append('<Polygon><outerBoundaryIs><LinearRing><coordinates>')
            parts.append(_coords_ring(outer))
            parts.append('</coordinates></LinearRing></outerBoundaryIs>')
            for hole in coords[1:]:
                parts.append('<innerBoundaryIs><LinearRing><coordinates>')
                parts.append(_coords_ring(hole))
                parts.append('</coordinates></LinearRing></innerBoundaryIs>')
            parts.append('</Polygon>')
        parts.append('</Placemark>')
    parts.append('</Document></kml>')
    return "".join(parts)
