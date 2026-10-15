"""Deterministic dependency-light SVG chart renderers for engineering reports.

Supported here:
LINE, BAR, STACKED_BAR, AREA, SCATTER, HISTOGRAM, HEATMAP, WATERFALL.

WIND_ROSE and SANKEY remain explicit foundation boundaries until dedicated
engineering semantics and validation tests are added. No chart calculation is
allowed to manufacture missing engineering values.
"""
from __future__ import annotations

from html import escape
from math import isfinite

from ..platform.reporting import ReportChart, VidaReportTheme


def _finite(values: list[float | None]) -> list[float]:
    return [float(v) for v in values if v is not None and isfinite(float(v))]


def _palette(theme: VidaReportTheme) -> list[str]:
    return [
        theme.primary,
        theme.accent,
        theme.secondary,
        theme.external_source,
        theme.measured,
        theme.warning,
        theme.danger,
    ]


def _bounded(width: int, height: int) -> None:
    if width < 320 or width > 2400 or height < 200 or height > 1600:
        raise ValueError("Chart dimensions outside bounded range")


def _base(
    chart: ReportChart,
    theme: VidaReportTheme,
    width: int,
    height: int,
) -> list[str]:
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{escape(chart.title)}">',
        f'<rect width="{width}" height="{height}" fill="{theme.surface}"/>',
        f'<text x="{width/2:.1f}" y="26" text-anchor="middle" '
        f'font-size="18" fill="{theme.text_primary}">{escape(chart.title)}</text>',
    ]


def _axes(
    parts: list[str],
    theme: VidaReportTheme,
    *,
    left: int,
    top: int,
    plot_w: int,
    plot_h: int,
) -> None:
    parts.extend([
        f'<line x1="{left}" y1="{top + plot_h}" x2="{left + plot_w}" y2="{top + plot_h}" '
        f'stroke="{theme.border}"/>',
        f'<line x1="{left}" y1="{top}" x2="{left}" y2="{top + plot_h}" '
        f'stroke="{theme.border}"/>',
    ])


def _scale(values: list[float], *, include_zero: bool = True) -> tuple[float, float]:
    if not values:
        raise ValueError("Chart has no finite values")
    low = min(values)
    high = max(values)
    if include_zero:
        low = min(0.0, low)
        high = max(0.0, high)
    if high == low:
        high = low + 1.0
    return low, high


def _category_labels(
    parts: list[str],
    chart: ReportChart,
    theme: VidaReportTheme,
    *,
    x_for,
    y: float,
) -> None:
    if not chart.categories or len(chart.categories) > 24:
        return
    for i, label in enumerate(chart.categories):
        parts.append(
            f'<text x="{x_for(i):.2f}" y="{y:.2f}" text-anchor="middle" '
            f'font-size="10" fill="{theme.text_secondary}">{escape(str(label))}</text>'
        )


def _legend(
    parts: list[str],
    chart: ReportChart,
    theme: VidaReportTheme,
    *,
    width: int,
    y: int,
) -> None:
    colors = _palette(theme)
    if len(chart.series) > 8:
        return
    x = 80
    for index, series in enumerate(chart.series):
        color = colors[index % len(colors)]
        parts.append(f'<rect x="{x}" y="{y - 9}" width="10" height="10" fill="{color}"/>')
        parts.append(
            f'<text x="{x + 15}" y="{y}" font-size="9" fill="{theme.text_secondary}">'
            f'{escape(series.label)}</text>'
        )
        x += min(150, max(70, len(series.label) * 7 + 32))
        if x > width - 160:
            break


def _render_line_area(
    chart: ReportChart,
    theme: VidaReportTheme,
    width: int,
    height: int,
    *,
    area: bool,
) -> str:
    values = _finite([v for series in chart.series for v in series.values])
    low, high = _scale(values)
    left, right, top, bottom = 72, 24, 54, 82
    plot_w = width - left - right
    plot_h = height - top - bottom
    n = len(chart.categories) if chart.categories else max(len(s.values) for s in chart.series)

    def x_for(i: int) -> float:
        return left + plot_w / 2 if n <= 1 else left + (i / (n - 1)) * plot_w

    def y_for(v: float) -> float:
        return top + plot_h * (1 - (v - low) / (high - low))

    parts = _base(chart, theme, width, height)
    _axes(parts, theme, left=left, top=top, plot_w=plot_w, plot_h=plot_h)
    colors = _palette(theme)
    zero_y = y_for(0.0)

    for s_index, series in enumerate(chart.series):
        color = colors[s_index % len(colors)]
        points: list[str] = []
        finite_points: list[tuple[float, float]] = []
        for i, value in enumerate(series.values):
            if value is None or not isfinite(float(value)):
                continue
            x, y = x_for(i), y_for(float(value))
            points.append(f"{x:.2f},{y:.2f}")
            finite_points.append((x, y))
        if not finite_points:
            continue
        if area:
            polygon = [(finite_points[0][0], zero_y)] + finite_points + [(finite_points[-1][0], zero_y)]
            polygon_text = " ".join(f"{x:.2f},{y:.2f}" for x, y in polygon)
            parts.append(
                f'<polygon points="{polygon_text}" fill="{color}" opacity="0.18"/>'
            )
        parts.append(
            f'<polyline fill="none" stroke="{color}" stroke-width="2.5" '
            f'points="{" ".join(points)}"/>'
        )
    _category_labels(parts, chart, theme, x_for=x_for, y=top + plot_h + 24)
    _legend(parts, chart, theme, width=width, y=height - 18)
    parts.append("</svg>")
    return "".join(parts)


def _render_bar(
    chart: ReportChart,
    theme: VidaReportTheme,
    width: int,
    height: int,
    *,
    stacked: bool,
) -> str:
    n = len(chart.categories) if chart.categories else max(len(s.values) for s in chart.series)
    if n < 1:
        raise ValueError("Chart has no points")

    if stacked:
        positive = [0.0] * n
        negative = [0.0] * n
        for series in chart.series:
            for i, value in enumerate(series.values):
                if i >= n or value is None or not isfinite(float(value)):
                    continue
                v = float(value)
                if v >= 0:
                    positive[i] += v
                else:
                    negative[i] += v
        low, high = _scale(positive + negative)
    else:
        values = _finite([v for series in chart.series for v in series.values])
        low, high = _scale(values)

    left, right, top, bottom = 72, 24, 54, 82
    plot_w = width - left - right
    plot_h = height - top - bottom
    group_w = plot_w / n

    def y_for(v: float) -> float:
        return top + plot_h * (1 - (v - low) / (high - low))

    def x_for(i: int) -> float:
        return left + (i + 0.5) * group_w

    parts = _base(chart, theme, width, height)
    _axes(parts, theme, left=left, top=top, plot_w=plot_w, plot_h=plot_h)
    colors = _palette(theme)
    zero_y = y_for(0.0)

    if stacked:
        pos_base = [0.0] * n
        neg_base = [0.0] * n
        bar_width = group_w * 0.62
        for s_index, series in enumerate(chart.series):
            color = colors[s_index % len(colors)]
            for i, value in enumerate(series.values):
                if i >= n or value is None or not isfinite(float(value)):
                    continue
                v = float(value)
                base = pos_base[i] if v >= 0 else neg_base[i]
                new = base + v
                y1, y2 = y_for(base), y_for(new)
                x = left + i * group_w + (group_w - bar_width) / 2
                parts.append(
                    f'<rect x="{x:.2f}" y="{min(y1,y2):.2f}" width="{bar_width:.2f}" '
                    f'height="{max(1.0, abs(y1-y2)):.2f}" fill="{color}"/>'
                )
                if v >= 0:
                    pos_base[i] = new
                else:
                    neg_base[i] = new
    else:
        bar_width = max(2.0, group_w * 0.72 / len(chart.series))
        for s_index, series in enumerate(chart.series):
            color = colors[s_index % len(colors)]
            for i, value in enumerate(series.values):
                if i >= n or value is None or not isfinite(float(value)):
                    continue
                value_y = y_for(float(value))
                x = left + i * group_w + group_w * 0.14 + s_index * bar_width
                parts.append(
                    f'<rect x="{x:.2f}" y="{min(zero_y,value_y):.2f}" width="{bar_width:.2f}" '
                    f'height="{max(1.0, abs(zero_y-value_y)):.2f}" fill="{color}"/>'
                )
    _category_labels(parts, chart, theme, x_for=x_for, y=top + plot_h + 24)
    _legend(parts, chart, theme, width=width, y=height - 18)
    parts.append("</svg>")
    return "".join(parts)


def _render_scatter(chart: ReportChart, theme: VidaReportTheme, width: int, height: int) -> str:
    if len(chart.series) < 2:
        raise ValueError("SCATTER requires x and y series")
    xs = chart.series[0].values
    ys = chart.series[1].values
    points = [
        (float(x), float(y))
        for x, y in zip(xs, ys)
        if x is not None and y is not None and isfinite(float(x)) and isfinite(float(y))
    ]
    if not points:
        raise ValueError("SCATTER has no finite point pairs")
    xlow, xhigh = _scale([p[0] for p in points], include_zero=False)
    ylow, yhigh = _scale([p[1] for p in points], include_zero=False)
    left, right, top, bottom = 72, 24, 54, 64
    plot_w = width - left - right
    plot_h = height - top - bottom

    def sx(x: float) -> float:
        return left + (x - xlow) / (xhigh - xlow) * plot_w

    def sy(y: float) -> float:
        return top + (1 - (y - ylow) / (yhigh - ylow)) * plot_h

    parts = _base(chart, theme, width, height)
    _axes(parts, theme, left=left, top=top, plot_w=plot_w, plot_h=plot_h)
    for x, y in points:
        parts.append(
            f'<circle cx="{sx(x):.2f}" cy="{sy(y):.2f}" r="3.5" fill="{theme.primary}"/>'
        )
    parts.append("</svg>")
    return "".join(parts)


def _render_histogram(chart: ReportChart, theme: VidaReportTheme, width: int, height: int) -> str:
    values = _finite(chart.series[0].values)
    if len(values) < 2:
        raise ValueError("HISTOGRAM requires at least two finite values")
    bins = min(20, max(4, round(len(values) ** 0.5)))
    low, high = min(values), max(values)
    if high == low:
        high = low + 1.0
    span = high - low
    counts = [0] * bins
    for value in values:
        index = min(bins - 1, int((value - low) / span * bins))
        counts[index] += 1
    labels = [
        f"{low + i * span / bins:.3g}"
        for i in range(bins)
    ]
    derived = chart.model_copy(
        update={
            "chart_type": "BAR",
            "categories": labels,
            "series": [chart.series[0].model_copy(update={"values": [float(v) for v in counts]})],
        }
    )
    return _render_bar(derived, theme, width, height, stacked=False)


def _render_heatmap(chart: ReportChart, theme: VidaReportTheme, width: int, height: int) -> str:
    if not chart.series:
        raise ValueError("HEATMAP requires series")
    matrix = [series.values for series in chart.series]
    cols = max(len(row) for row in matrix)
    rows = len(matrix)
    finite = _finite([v for row in matrix for v in row])
    low, high = _scale(finite, include_zero=False)
    left, right, top, bottom = 100, 28, 60, 70
    plot_w = width - left - right
    plot_h = height - top - bottom
    cell_w = plot_w / max(cols, 1)
    cell_h = plot_h / max(rows, 1)
    parts = _base(chart, theme, width, height)

    def shade(value: float) -> str:
        ratio = 0.5 if high == low else (value - low) / (high - low)
        ratio = max(0.0, min(1.0, ratio))
        r0, g0, b0 = (239, 247, 242)
        r1, g1, b1 = (18, 107, 77)
        r = round(r0 + (r1 - r0) * ratio)
        g = round(g0 + (g1 - g0) * ratio)
        b = round(b0 + (b1 - b0) * ratio)
        return f"#{r:02X}{g:02X}{b:02X}"

    for r_index, row in enumerate(matrix):
        parts.append(
            f'<text x="{left - 8}" y="{top + (r_index + 0.65)*cell_h:.2f}" '
            f'text-anchor="end" font-size="9" fill="{theme.text_secondary}">'
            f'{escape(chart.series[r_index].label)}</text>'
        )
        for c_index in range(cols):
            value = row[c_index] if c_index < len(row) else None
            fill = theme.background if value is None or not isfinite(float(value)) else shade(float(value))
            parts.append(
                f'<rect x="{left + c_index*cell_w:.2f}" y="{top + r_index*cell_h:.2f}" '
                f'width="{cell_w:.2f}" height="{cell_h:.2f}" fill="{fill}" '
                f'stroke="{theme.surface}" stroke-width="1"/>'
            )
    if chart.categories and len(chart.categories) <= 30:
        for i, label in enumerate(chart.categories[:cols]):
            parts.append(
                f'<text x="{left + (i + 0.5)*cell_w:.2f}" y="{top + plot_h + 18}" '
                f'text-anchor="middle" font-size="8.5" fill="{theme.text_secondary}">'
                f'{escape(str(label))}</text>'
            )
    parts.append("</svg>")
    return "".join(parts)


def _render_waterfall(chart: ReportChart, theme: VidaReportTheme, width: int, height: int) -> str:
    if len(chart.series) != 1:
        raise ValueError("WATERFALL currently supports one delta series")
    values = chart.series[0].values
    finite_values = [0.0 if v is None else float(v) for v in values]
    if any(not isfinite(v) for v in finite_values):
        raise ValueError("WATERFALL contains non-finite value")
    cumulative = [0.0]
    for value in finite_values:
        cumulative.append(cumulative[-1] + value)
    low, high = _scale(cumulative)
    left, right, top, bottom = 72, 24, 54, 82
    plot_w = width - left - right
    plot_h = height - top - bottom
    n = len(finite_values)
    group_w = plot_w / max(n, 1)
    bar_width = group_w * 0.62

    def y_for(v: float) -> float:
        return top + plot_h * (1 - (v - low) / (high - low))

    parts = _base(chart, theme, width, height)
    _axes(parts, theme, left=left, top=top, plot_w=plot_w, plot_h=plot_h)
    for i, delta in enumerate(finite_values):
        start, end = cumulative[i], cumulative[i + 1]
        y1, y2 = y_for(start), y_for(end)
        color = theme.success if delta >= 0 else theme.danger
        x = left + i * group_w + (group_w - bar_width) / 2
        parts.append(
            f'<rect x="{x:.2f}" y="{min(y1,y2):.2f}" width="{bar_width:.2f}" '
            f'height="{max(1.0,abs(y1-y2)):.2f}" fill="{color}"/>'
        )
        if i < n - 1:
            next_x = left + (i + 1) * group_w + (group_w - bar_width) / 2
            parts.append(
                f'<line x1="{x+bar_width:.2f}" y1="{y2:.2f}" x2="{next_x:.2f}" y2="{y2:.2f}" '
                f'stroke="{theme.text_secondary}" stroke-dasharray="3,3"/>'
            )
    def x_for(i: int) -> float:
        return left + (i + 0.5) * group_w
    _category_labels(parts, chart, theme, x_for=x_for, y=top + plot_h + 24)
    parts.append("</svg>")
    return "".join(parts)


def render_chart_svg(
    chart: ReportChart,
    *,
    theme: VidaReportTheme | None = None,
    width: int = 900,
    height: int = 420,
) -> str:
    _bounded(width, height)
    theme = theme or VidaReportTheme()
    chart_type = chart.chart_type

    if chart_type == "LINE":
        return _render_line_area(chart, theme, width, height, area=False)
    if chart_type == "AREA":
        return _render_line_area(chart, theme, width, height, area=True)
    if chart_type == "BAR":
        return _render_bar(chart, theme, width, height, stacked=False)
    if chart_type == "STACKED_BAR":
        return _render_bar(chart, theme, width, height, stacked=True)
    if chart_type == "SCATTER":
        return _render_scatter(chart, theme, width, height)
    if chart_type == "HISTOGRAM":
        return _render_histogram(chart, theme, width, height)
    if chart_type == "HEATMAP":
        return _render_heatmap(chart, theme, width, height)
    if chart_type == "WATERFALL":
        return _render_waterfall(chart, theme, width, height)
    if chart_type in {"WIND_ROSE", "SANKEY"}:
        raise ValueError(f"{chart_type} renderer is FOUNDATION_ONLY")
    raise ValueError(f"Unsupported chart type: {chart_type}")
