"""Dependency-light SVG preview for canonical CAD documents."""
from __future__ import annotations

from html import escape

from ..platform.cad import CADCircle, CADDocument, CADLine, CADPolygon, CADPolyline, CADText


def render_svg_preview(
    document: CADDocument,
    *,
    width: int = 1200,
    height: int = 800,
) -> str:
    if width < 200 or width > 5000 or height < 200 or height > 5000:
        raise ValueError("SVG_PREVIEW_DIMENSIONS_OUT_OF_RANGE")

    points = []
    for entity in document.entities:
        if isinstance(entity, CADLine):
            points.extend([entity.start, entity.end])
        elif isinstance(entity, (CADPolyline, CADPolygon)):
            points.extend(entity.points)
        elif isinstance(entity, CADCircle):
            points.append(entity.center)
        elif isinstance(entity, CADText):
            points.append(entity.insert)

    if not points:
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" '
            f'width="{width}" height="{height}"></svg>'
        )

    min_x = min(point.x for point in points)
    max_x = max(point.x for point in points)
    min_y = min(point.y for point in points)
    max_y = max(point.y for point in points)
    span_x = max(max_x - min_x, 1e-9)
    span_y = max(max_y - min_y, 1e-9)
    margin = 30

    def xy(point):
        x = margin + (point.x - min_x) / span_x * (width - 2 * margin)
        y = height - margin - (point.y - min_y) / span_y * (height - 2 * margin)
        return x, y

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'width="{width}" height="{height}" viewBox="0 0 {width} {height}">'
    ]

    for entity in sorted(document.entities, key=lambda row: row.entity_id):
        attr = (
            f'data-entity-id="{escape(entity.entity_id)}" '
            f'data-layer="{escape(entity.layer)}"'
        )
        if isinstance(entity, CADLine):
            x1, y1 = xy(entity.start)
            x2, y2 = xy(entity.end)
            parts.append(
                f'<line {attr} x1="{x1:.3f}" y1="{y1:.3f}" '
                f'x2="{x2:.3f}" y2="{y2:.3f}" stroke="currentColor"/>'
            )
        elif isinstance(entity, (CADPolyline, CADPolygon)):
            pts = " ".join(
                f"{xy(point)[0]:.3f},{xy(point)[1]:.3f}"
                for point in entity.points
            )
            tag = "polygon" if isinstance(entity, CADPolygon) or entity.closed else "polyline"
            parts.append(
                f'<{tag} {attr} points="{pts}" fill="none" stroke="currentColor"/>'
            )
        elif isinstance(entity, CADCircle):
            cx, cy = xy(entity.center)
            radius = entity.radius / span_x * (width - 2 * margin)
            parts.append(
                f'<circle {attr} cx="{cx:.3f}" cy="{cy:.3f}" '
                f'r="{max(radius, 1):.3f}" fill="none" stroke="currentColor"/>'
            )
        elif isinstance(entity, CADText):
            x, y = xy(entity.insert)
            parts.append(
                f'<text {attr} x="{x:.3f}" y="{y:.3f}">'
                f'{escape(entity.text)}</text>'
            )

    parts.append("</svg>")
    return "".join(parts)
