"""Deterministic SVG renderer for Vida canonical Diagram objects.

The renderer is presentation-only. It does not infer missing devices, edges,
protection, coordinates, ratings, or engineering topology.
"""
from __future__ import annotations

from html import escape
from math import ceil, sqrt

from ..platform.diagram import Diagram
from ..platform.reporting import VidaReportTheme


NODE_WIDTH = 170
NODE_HEIGHT = 62
GAP_X = 54
GAP_Y = 48
MARGIN = 42


def _node_fill(node_type: str, theme: VidaReportTheme) -> str:
    if node_type in {"GRID_SOURCE", "TRANSFORMER", "BUS", "MV_BOARD", "LV_BOARD"}:
        return theme.background
    if node_type in {"PV_ARRAY", "INVERTER", "BESS", "GENERATOR"}:
        return "#EEF7F2"
    if node_type in {"LOAD"}:
        return "#F7F4EC"
    if node_type in {"BREAKER", "SWITCH", "METER"}:
        return "#F4F5F5"
    return theme.surface


def _positions(diagram: Diagram) -> dict[str, tuple[float, float]]:
    ordered = sorted(diagram.nodes, key=lambda node: (node.group_id or "", node.node_id))
    if not ordered:
        return {}
    cols = max(1, ceil(sqrt(len(ordered))))
    positions: dict[str, tuple[float, float]] = {}
    for index, node in enumerate(ordered):
        row = index // cols
        col = index % cols
        positions[node.node_id] = (
            MARGIN + col * (NODE_WIDTH + GAP_X),
            MARGIN + row * (NODE_HEIGHT + GAP_Y),
        )
    return positions


def render_diagram_svg(
    diagram: Diagram,
    *,
    theme: VidaReportTheme | None = None,
    title: str | None = None,
) -> str:
    theme = theme or VidaReportTheme()
    positions = _positions(diagram)
    cols = max(1, ceil(sqrt(max(1, len(diagram.nodes)))))
    rows = max(1, ceil(max(1, len(diagram.nodes)) / cols))
    width = MARGIN * 2 + cols * NODE_WIDTH + max(0, cols - 1) * GAP_X
    height = MARGIN * 2 + rows * NODE_HEIGHT + max(0, rows - 1) * GAP_Y + 54

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{escape(title or diagram.title)}">',
        '<defs><marker id="arrow" markerWidth="8" markerHeight="8" refX="7" refY="3.5" '
        'orient="auto" markerUnits="strokeWidth"><path d="M0,0 L0,7 L7,3.5 z" fill="#5A6862"/></marker></defs>',
        f'<rect width="{width}" height="{height}" fill="{theme.surface}"/>',
        f'<text x="{width/2:.1f}" y="24" text-anchor="middle" font-size="16" '
        f'fill="{theme.text_primary}">{escape(title or diagram.title)}</text>',
    ]

    for edge in sorted(diagram.edges, key=lambda item: item.edge_id):
        if edge.from_node not in positions or edge.to_node not in positions:
            continue
        fx, fy = positions[edge.from_node]
        tx, ty = positions[edge.to_node]
        x1, y1 = fx + NODE_WIDTH / 2, fy + NODE_HEIGHT / 2
        x2, y2 = tx + NODE_WIDTH / 2, ty + NODE_HEIGHT / 2
        marker = ' marker-end="url(#arrow)"' if edge.direction == "FORWARD" else ""
        if edge.direction == "REVERSE":
            marker = ' marker-start="url(#arrow)"'
        if edge.direction == "BIDIRECTIONAL":
            marker = ' marker-start="url(#arrow)" marker-end="url(#arrow)"'
        parts.append(
            f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
            f'stroke="{theme.text_secondary}" stroke-width="1.8"{marker}/>'
        )
        if edge.label:
            mx, my = (x1 + x2) / 2, (y1 + y2) / 2
            parts.append(
                f'<text x="{mx:.1f}" y="{my - 5:.1f}" text-anchor="middle" font-size="9" '
                f'fill="{theme.text_secondary}">{escape(edge.label)}</text>'
            )

    for node in sorted(diagram.nodes, key=lambda item: item.node_id):
        x, y = positions[node.node_id]
        fill = _node_fill(node.type, theme)
        status = escape(node.status or "")
        parts.extend([
            f'<g data-node-id="{escape(node.node_id)}">',
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{NODE_WIDTH}" height="{NODE_HEIGHT}" '
            f'rx="7" fill="{fill}" stroke="{theme.primary}" stroke-width="1.4"/>',
            f'<text x="{x + NODE_WIDTH/2:.1f}" y="{y + 25:.1f}" text-anchor="middle" '
            f'font-size="11" fill="{theme.text_primary}">{escape(node.label)}</text>',
            f'<text x="{x + NODE_WIDTH/2:.1f}" y="{y + 43:.1f}" text-anchor="middle" '
            f'font-size="8.5" fill="{theme.text_secondary}">{escape(node.type)}</text>',
        ])
        if status:
            parts.append(
                f'<text x="{x + NODE_WIDTH/2:.1f}" y="{y + 56:.1f}" text-anchor="middle" '
                f'font-size="7.5" fill="{theme.text_secondary}">{status}</text>'
            )
        parts.append("</g>")

    for limitation in diagram.metadata.limitations:
        parts.append(
            f'<!-- limitation: {escape(limitation)} -->'
        )
    parts.append("</svg>")
    return "".join(parts)
