from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from app.platform.foundations import Topology
from app.platform.graph import KnowledgeGraph
from app.platform.models import Evidence
from app.platform.package import EngineeringPackage
from app.platform.reporting import (
    FontRecord,
    ReportChart,
    ReportChartSeries,
    ReportMetric,
    ReportRenderOptions,
)
from app.services.report_charts import render_chart_svg
from app.services.report_fonts import (
    activate_managed_font,
    reviewed_persian_font_registry,
)
from app.services.report_studio import (
    build_engineering_report,
    pdf_renderer_status,
    render_report_html,
    report_html_artifact,
)


def _package() -> EngineeringPackage:
    return EngineeringPackage(
        project_id="project.report.demo",
        revision=2,
        software_version="test-1",
        generated_at=datetime(2026, 10, 5, 12, 0, tzinfo=timezone.utc),
        input_hash="a" * 64,
        normalized_inputs={"site": "demo"},
        status="PARTIAL",
        sections={
            "01_executive_summary": {
                "dc_capacity_kwp": 121.52,
                "ac_capacity_kw": 100.0,
                "unknown_metric": None,
            },
            "03_assumptions": ["ÙØ±Ø¶ Ú©Ù†ØªØ±Ù„ Ø´Ø¯Ù‡", "No invented value"],
            "21_financial_analysis": {
                "npv": None,
                "currency": "IRR",
            },
        },
        calculation_register=[],
        evidence=[
            Evidence(
                evidence_id="evidence.site",
                type="USER_INPUT",
                source="caller",
                source_reference="fixture:site",
                revision=1,
                quality="UNVERIFIED",
            )
        ],
        graph=KnowledgeGraph(nodes=[], edges=[]),
        topology=Topology(components=[], connections=[]),
        qa=[{"category": "structural_approval", "status": "NOT_CHECKED"}],
        blockers=[],
        limitations=["Ù†ÛŒØ§Ø²Ù…Ù†Ø¯ Ø¨Ø§Ø²Ø¨ÛŒÙ†ÛŒ Ù…Ù‡Ù†Ø¯Ø³ÛŒ"],
        construction_ready=False,
    )


def test_reviewed_font_registry_keeps_b_nazanin_reference_only():
    registry = reviewed_persian_font_registry()
    assert len(registry.fonts) == 10
    b_nazanin = registry.get("font.b_nazanin.reference")
    assert b_nazanin is not None
    assert b_nazanin.reference_only is True
    assert b_nazanin.enabled is False
    assert b_nazanin.embedding_allowed is False


def test_reference_only_font_cannot_be_activated():
    registry = reviewed_persian_font_registry()
    with pytest.raises(ValidationError):
        activate_managed_font(
            registry,
            font_id="font.b_nazanin.reference",
            asset_reference="font-assets:b-nazanin",
            file_hash="b" * 64,
        )


def test_font_enablement_requires_verified_managed_asset():
    with pytest.raises(ValidationError):
        FontRecord(
            font_id="font.bad",
            family="Vazirmatn",
            source="fixture",
            license="OFL",
            redistribution_allowed=True,
            embedding_allowed=True,
            enabled=True,
        )


def test_missing_metric_cannot_be_presented_as_pass():
    with pytest.raises(ValidationError):
        ReportMetric(
            metric_id="metric.missing",
            label="missing",
            value=None,
            validation_status="PASS",
        )


def test_report_normalization_preserves_not_checked_and_mixed_technical_text():
    report = build_engineering_report(
        _package(),
        title="Ú¯Ø²Ø§Ø±Ø´ Ù¾Ø±ÙˆÚ˜Ù‡ PV Ùˆ BESS - Ø§ÛŒÙ†ÙˆØ±ØªØ± Sungrow SG125CX-P2",
    )
    html = render_report_html(
        report,
        options=ReportRenderOptions(
            digit_style="MIXED_ENGINEERING",
            date_style="BOTH",
        ),
    )
    assert 'lang="fa-IR"' in html
    assert 'dir="rtl"' in html
    assert "SG125CX-P2" in html
    assert "NOT_CHECKED" in html
    executive = next(section for section in report.sections if section.section_id == "section.01_executive_summary")
    unknown = next(metric for metric in executive.metrics if metric.metric_id.endswith("unknown_metric"))
    assert unknown.value is None
    assert unknown.validation_status == "NOT_CHECKED"
    assert "fixture:site" in html
    assert "Ù†ÛŒØ§Ø²Ù…Ù†Ø¯ Ø¨Ø§Ø²Ø¨ÛŒÙ†ÛŒ Ù…Ù‡Ù†Ø¯Ø³ÛŒ" in html


def test_report_html_is_deterministic_and_source_data_is_escaped():
    package = _package()
    package.sections["02_design_basis"] = {
        "unsafe": "<script>alert(1)</script>",
    }
    first = render_report_html(build_engineering_report(package))
    second = render_report_html(build_engineering_report(package))
    assert first == second
    assert "<script>alert(1)</script>" not in first
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in first

    artifact, payload = report_html_artifact(build_engineering_report(package))
    assert artifact.format == "HTML"
    assert artifact.size_bytes == len(payload)
    assert len(artifact.content_sha256) == 64


def test_chart_svg_escapes_text_and_rejects_unimplemented_type():
    chart = ReportChart(
        chart_id="chart.energy",
        chart_type="LINE",
        title="<script>energy</script>",
        categories=["1", "2"],
        series=[
            ReportChartSeries(
                series_id="series.pv",
                label="PV",
                values=[1.0, 2.0],
                unit="kWh",
            )
        ],
    )
    svg = render_chart_svg(chart)
    assert "<script>" not in svg
    assert "&lt;script&gt;energy&lt;/script&gt;" in svg

    blocked = chart.model_copy(update={"chart_type": "SANKEY"})
    with pytest.raises(ValueError, match="FOUNDATION_ONLY"):
        render_chart_svg(blocked)


def test_pdf_renderer_is_not_falsely_promoted():
    status = pdf_renderer_status()
    assert status["capability_status"] == "FOUNDATION_ONLY"
    assert isinstance(status["runtime_available"], bool)

