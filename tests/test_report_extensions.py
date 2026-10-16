import pytest

from app.platform.diagram import Diagram, DiagramEdge, DiagramMetadata, DiagramNode
from app.platform.reporting import ReportChart, ReportChartSeries
from app.services.report_charts import render_chart_svg
from app.services.report_diagrams import render_diagram_svg
from app.services.report_templates import (
    get_template,
    template_gap_report,
    template_registry,
)


def test_template_registry_is_bounded_and_gap_report_is_honest():
    rows = template_registry()
    assert len(rows) >= 5
    template = get_template("template.pv_detailed_engineering.v1")
    gap = template_gap_report(template, {"01_executive_summary"})
    assert gap["ready"] is False
    assert "02_design_basis" in gap["missing_required"]


@pytest.mark.parametrize(
    "chart_type",
    ["LINE", "BAR", "STACKED_BAR", "AREA", "HISTOGRAM", "HEATMAP", "WATERFALL"],
)
def test_supported_chart_types_render_svg(chart_type):
    if chart_type == "HEATMAP":
        chart = ReportChart(
            chart_id="chart.test",
            chart_type=chart_type,
            title="Test",
            categories=["A", "B", "C"],
            series=[
                ReportChartSeries(series_id="s1", label="row1", values=[1, 2, 3]),
                ReportChartSeries(series_id="s2", label="row2", values=[2, 3, 4]),
            ],
        )
    elif chart_type == "HISTOGRAM":
        chart = ReportChart(
            chart_id="chart.test",
            chart_type=chart_type,
            title="Test",
            series=[ReportChartSeries(series_id="s1", label="x", values=[1, 2, 2, 3, 4, 5])],
        )
    else:
        chart = ReportChart(
            chart_id="chart.test",
            chart_type=chart_type,
            title="Test",
            categories=["A", "B", "C"],
            series=[ReportChartSeries(series_id="s1", label="x", values=[1, -2, 3])],
        )
    svg = render_chart_svg(chart)
    assert svg.startswith("<svg")
    assert "Test" in svg


def test_scatter_requires_xy_and_renders_pairs():
    chart = ReportChart(
        chart_id="chart.scatter",
        chart_type="SCATTER",
        title="Scatter",
        series=[
            ReportChartSeries(series_id="x", label="x", values=[1, 2, 3]),
            ReportChartSeries(series_id="y", label="y", values=[3, 2, 1]),
        ],
    )
    svg = render_chart_svg(chart)
    assert "<circle" in svg


@pytest.mark.parametrize("chart_type", ["WIND_ROSE", "SANKEY"])
def test_unvalidated_complex_charts_remain_foundation_only(chart_type):
    chart = ReportChart(
        chart_id="chart.blocked",
        chart_type=chart_type,
        title="Blocked",
        series=[ReportChartSeries(series_id="s", label="s", values=[1, 2])],
    )
    with pytest.raises(ValueError, match="FOUNDATION_ONLY"):
        render_chart_svg(chart)


def test_diagram_svg_is_deterministic_and_does_not_invent_nodes():
    diagram = Diagram(
        diagram_id="diagram.demo",
        type="SLD",
        title="Demo SLD",
        metadata=DiagramMetadata(source_type="fixture", source_reference="fixture:1"),
        nodes=[
            DiagramNode(
                node_id="n.grid",
                type="GRID_SOURCE",
                label="Grid",
                engineering_reference="grid:1",
            ),
            DiagramNode(
                node_id="n.load",
                type="LOAD",
                label="Load",
                engineering_reference="load:1",
            ),
        ],
        edges=[
            DiagramEdge(
                edge_id="e.1",
                from_node="n.grid",
                to_node="n.load",
                type="ELECTRICAL_CONNECTION",
                label="feeder",
                engineering_reference="line:1",
            )
        ],
    )
    first = render_diagram_svg(diagram)
    second = render_diagram_svg(diagram)
    assert first == second
    assert first.count('data-node-id=') == 2
    assert "BREAKER" not in first
