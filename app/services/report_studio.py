"""Professional Persian-first engineering report normalizer and HTML renderer.

The module performs presentation normalization only. It never recalculates or
fills missing engineering values. HTML is the canonical visual-preview layer.
PDF remains a separate renderer boundary until a deployment-safe RTL renderer
is installed and visually validated.
"""
from __future__ import annotations

import hashlib
import html
import importlib.util
import re
from datetime import datetime
from typing import Any

import jdatetime

from ..platform.evidence import canonical_json
from ..platform.package import EngineeringPackage
from ..platform.reporting import (
    EngineeringReport,
    ReportArtifact,
    ReportArtifactReference,
    ReportCallout,
    ReportChart,
    ReportMetadata,
    ReportMetric,
    ReportParagraph,
    ReportRenderOptions,
    ReportSection,
    ReportTable,
    ReportTableColumn,
    ValidationStatus,
    VidaReportTheme,
)
from ..platform.reproducibility import sha256_structured
from .report_charts import render_chart_svg
from .report_fonts import preferred_persian_typography, reviewed_persian_font_registry


SECTION_TITLES_FA = {
    "01_executive_summary": "خلاصه اجرایی",
    "02_design_basis": "مبنای طراحی",
    "03_assumptions": "فرضیات طراحی",
    "04_solar_resource": "منبع خورشیدی",
    "06_geometry_layout": "هندسه و جانمایی",
    "07_module_selection": "انتخاب پنل",
    "08_inverter_selection": "انتخاب اینورتر",
    "09_string_design": "طراحی استرینگ",
    "10_mppt_assignment": "تخصیص MPPT",
    "13_loss_analysis": "تحلیل تلفات",
    "14_pv_physics": "مدل فیزیکی PV",
    "15_hourly_simulation": "شبیه سازی ساعتی",
    "16_energy_flow": "تراز و جریان انرژی",
    "18_yield": "تولید انرژی",
    "19_reliability": "قابلیت اطمینان",
    "20_resilience": "تاب آوری",
    "21_financial_analysis": "تحلیل مالی",
    "25_candidate_comparison": "مقایسه گزینه ها",
    "27_qa_validation": "کنترل کیفیت و اعتبارسنجی",
    "28_blockers": "موانع و داده های مسدودکننده",
    "29_not_checked_domains": "موارد بررسی نشده",
    "30_bom": "فهرست تجهیزات",
    "31_boq": "مقادیر اجرایی",
}

STATUS_FA = {
    "PASS": "تأیید",
    "FAIL": "رد",
    "WARNING": "هشدار",
    "NOT_CHECKED": "بررسی نشده",
    "BLOCKED": "مسدود",
    "REVIEW_REQUIRED": "نیازمند بازبینی",
}

ORIGIN_FA = {
    "MEASURED": "اندازه گیری شده",
    "DERIVED": "محاسبه شده",
    "ASSUMED": "فرض شده",
    "USER_PROVIDED": "ارائه شده توسط کاربر",
    "EXTERNAL_SOURCE": "منبع خارجی",
    "NOT_CHECKED": "بررسی نشده",
}

EVIDENCE_TYPE_TO_ORIGIN = {
    "USER_INPUT": "USER_PROVIDED",
    "MANUFACTURER_DATASHEET": "EXTERNAL_SOURCE",
    "MEASURED_DATA": "MEASURED",
    "EXTERNAL_PROVIDER": "EXTERNAL_SOURCE",
    "SIMULATION": "DERIVED",
    "CALCULATION": "DERIVED",
    "STANDARD": "EXTERNAL_SOURCE",
    "CONTRACTUAL_INPUT": "EXTERNAL_SOURCE",
    "ASSUMPTION": "ASSUMED",
    "DERIVED_VALUE": "DERIVED",
}


def _slug(value: str, *, fallback: str = "item") -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.:-]+", "_", str(value)).strip("_.:-")
    return (cleaned or fallback)[:120]


def _section_title(section_id: str) -> str:
    return SECTION_TITLES_FA.get(section_id, section_id.replace("_", " "))


def _to_cell(value: Any) -> str | int | float | bool | None:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return canonical_json(value)


def _status(value: Any) -> ValidationStatus:
    text = str(value or "NOT_CHECKED").upper()
    if text in {"PASS", "FAIL", "WARNING", "NOT_CHECKED", "BLOCKED", "REVIEW_REQUIRED"}:
        return text  # type: ignore[return-value]
    if text in {"SUCCESS", "EXECUTED", "GENERATED"}:
        return "PASS"
    if text in {"PARTIAL"}:
        return "WARNING"
    return "NOT_CHECKED"


def _dict_table(section_id: str, payload: dict[str, Any]) -> ReportTable:
    return ReportTable(
        table_id=_slug(f"table.{section_id}"),
        columns=[
            ReportTableColumn(column_id="parameter", label="پارامتر"),
            ReportTableColumn(column_id="value", label="مقدار", technical=True),
        ],
        rows=[[str(key), _to_cell(payload[key])] for key in sorted(payload)],
    )


def _rows_table(section_id: str, payload: list[dict[str, Any]]) -> ReportTable:
    keys = sorted({str(key) for row in payload for key in row})
    if not keys:
        keys = ["value"]
    return ReportTable(
        table_id=_slug(f"table.{section_id}"),
        columns=[
            ReportTableColumn(
                column_id=_slug(key, fallback=f"c{i}"),
                label=key,
                technical=True,
            )
            for i, key in enumerate(keys)
        ],
        rows=[[_to_cell(row.get(key)) for key in keys] for row in payload],
    )


def _metrics(section_id: str, payload: dict[str, Any]) -> tuple[list[ReportMetric], dict[str, Any]]:
    metrics: list[ReportMetric] = []
    remainder: dict[str, Any] = {}
    for key in sorted(payload):
        value = payload[key]
        if value is None or isinstance(value, (str, int, float, bool)):
            metrics.append(
                ReportMetric(
                    metric_id=_slug(f"{section_id}.{key}"),
                    label=str(key),
                    value=value,
                    evidence_origin="DERIVED" if value is not None else "NOT_CHECKED",
                    validation_status="PASS" if value is not None else "NOT_CHECKED",
                    engineering_reference=f"EngineeringPackage.sections.{section_id}.{key}",
                )
            )
        else:
            remainder[key] = value
    return metrics, remainder


def _normalize_package_section(section_id: str, payload: Any) -> ReportSection:
    section = ReportSection(
        section_id=_slug(f"section.{section_id}"),
        title=_section_title(section_id),
    )
    if section_id == "01_executive_summary" and isinstance(payload, dict):
        metric_rows, remainder = _metrics(section_id, payload)
        section.metrics.extend(metric_rows)
        if remainder:
            section.tables.append(_dict_table(section_id, remainder))
        return section

    if isinstance(payload, dict):
        section.tables.append(_dict_table(section_id, payload))
    elif isinstance(payload, list) and all(isinstance(row, dict) for row in payload):
        section.tables.append(_rows_table(section_id, payload))
    elif isinstance(payload, list):
        section.paragraphs.append(
            ReportParagraph(
                paragraph_id=_slug(f"paragraph.{section_id}"),
                text="\n".join("NOT_CHECKED" if item is None else str(item) for item in payload),
            )
        )
    else:
        section.paragraphs.append(
            ReportParagraph(
                paragraph_id=_slug(f"paragraph.{section_id}"),
                text="NOT_CHECKED" if payload is None else str(payload),
            )
        )
    return section


def build_engineering_report(
    package: EngineeringPackage | dict[str, Any],
    *,
    title: str | None = None,
    document_status: str = "DRAFT",
    report_type: str = "PV_DETAILED_ENGINEERING_REPORT",
    theme: VidaReportTheme | None = None,
    study_id: str | None = None,
    site_id: str | None = None,
    study_manifest_reference: str | None = None,
    artifact_references: list[ReportArtifactReference] | None = None,
    source_references: list[str] | None = None,
) -> EngineeringReport:
    value = (
        package
        if isinstance(package, EngineeringPackage)
        else EngineeringPackage.model_validate(package)
    )
    value.safe()

    registry = reviewed_persian_font_registry()
    theme_value = theme or VidaReportTheme(
        typography=preferred_persian_typography()
    )
    artifacts = list(artifact_references or [])
    artifact_ids = [item.artifact_id for item in artifacts]
    if len(artifact_ids) != len(set(artifact_ids)):
        raise ValueError("DUPLICATE_REPORT_ARTIFACT_REFERENCE")

    metadata = ReportMetadata(
        report_id=_slug(f"report.{value.project_id}.r{value.revision}"),
        project_id=value.project_id,
        study_id=study_id,
        site_id=site_id,
        report_type=report_type,
        title=title or f"گزارش مهندسی پروژه {value.project_id}",
        revision=value.revision,
        status=document_status,
        language="fa-IR",
        created_at=value.generated_at,
        software_version=value.software_version,
        study_manifest_reference=study_manifest_reference,
        input_hash=value.input_hash,
        result_hash=sha256_structured(value),
        template_version="1.0",
    )

    sections = [
        _normalize_package_section(section_id, value.sections[section_id])
        for section_id in sorted(value.sections)
    ]

    if value.qa:
        sections.append(
            ReportSection(
                section_id="section.qa_validation",
                title="وضعیت اعتبارسنجی و کیفیت داده ها",
                tables=[_rows_table("qa_validation", value.qa)],
            )
        )
    else:
        sections.append(
            ReportSection(
                section_id="section.qa_validation",
                title="وضعیت اعتبارسنجی و کیفیت داده ها",
                callouts=[
                    ReportCallout(
                        callout_id="callout.qa.not_checked",
                        kind="NOT_CHECKED",
                        title="اعتبارسنجی",
                        body="NOT_CHECKED",
                    )
                ],
            )
        )

    if value.blockers:
        blocker_rows = [
            item if isinstance(item, dict) else {"blocker": str(item)}
            for item in value.blockers
        ]
        sections.append(
            ReportSection(
                section_id="section.blockers",
                title="موانع و موارد مسدودکننده",
                tables=[_rows_table("blockers", blocker_rows)],
            )
        )

    if value.limitations:
        sections.append(
            ReportSection(
                section_id="section.limitations",
                title="محدودیت ها و موارد بررسی نشده",
                callouts=[
                    ReportCallout(
                        callout_id=_slug(f"limitation.{i}"),
                        kind="WARNING",
                        title=f"محدودیت {i + 1}",
                        body=text,
                    )
                    for i, text in enumerate(value.limitations)
                ],
            )
        )

    evidence_rows = []
    collected_source_references: list[str] = list(source_references or [])
    if study_manifest_reference:
        collected_source_references.append(study_manifest_reference)
    for artifact in artifacts:
        collected_source_references.append(artifact.artifact_id)
        if artifact.source_reference:
            collected_source_references.append(artifact.source_reference)
    for record in value.evidence:
        origin = EVIDENCE_TYPE_TO_ORIGIN.get(record.type, "NOT_CHECKED")
        evidence_rows.append(
            {
                "evidence_id": record.evidence_id,
                "origin": origin,
                "type": record.type,
                "source": record.source,
                "source_reference": record.source_reference,
                "quality": record.quality,
                "revision": record.revision,
            }
        )
        if record.source_reference:
            collected_source_references.append(record.source_reference)

    if evidence_rows:
        sections.append(
            ReportSection(
                section_id="section.evidence",
                title="ثبت شواهد و منابع",
                tables=[_rows_table("evidence", evidence_rows)],
            )
        )

    sections.append(
        ReportSection(
            section_id="section.provenance",
            title="ردیابی و شناسنامه محاسبات",
            artifacts=artifacts,
            metrics=[
                ReportMetric(
                    metric_id="provenance.evidence_count",
                    label="تعداد شواهد",
                    value=len(value.evidence),
                    validation_status="PASS",
                    evidence_origin="DERIVED",
                ),
                ReportMetric(
                    metric_id="provenance.calculation_count",
                    label="تعداد رکوردهای محاسبات",
                    value=len(value.calculation_register),
                    validation_status="PASS",
                    evidence_origin="DERIVED",
                ),
                ReportMetric(
                    metric_id="provenance.topology_count",
                    label="تعداد اجزای توپولوژی",
                    value=len(value.topology.components),
                    validation_status="PASS",
                    evidence_origin="DERIVED",
                ),
            ],
            callouts=[
                ReportCallout(
                    callout_id="callout.construction_ready",
                    kind="NOT_CHECKED" if not value.construction_ready else "SUCCESS",
                    title="وضعیت آماده سازی برای ساخت",
                    body=(
                        "این بسته به صورت خودکار مجوز ساخت یا تأیید حرفه ای ایجاد نمی کند."
                        if not value.construction_ready
                        else "وضعیت construction_ready از بسته مهندسی دریافت شده است."
                    ),
                )
            ],
        )
    )

    return EngineeringReport(
        metadata=metadata,
        theme=theme_value,
        font_registry=registry,
        sections=sections,
        source_references=sorted(set(collected_source_references)),
    )


_PERSIAN_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def _digits(text: str, options: ReportRenderOptions, *, engineering: bool = False) -> str:
    if options.digit_style == "PERSIAN_DIGITS":
        return text.translate(_PERSIAN_DIGITS)
    if options.digit_style == "MIXED_ENGINEERING" and not engineering:
        return text.translate(_PERSIAN_DIGITS)
    return text


def _format_number(value: float | int, decimals: int | None = None) -> str:
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, int):
        return f"{value:,}"
    if decimals is not None:
        return f"{value:,.{decimals}f}"
    return f"{value:,.6g}"


def _format_scalar(
    value: Any,
    options: ReportRenderOptions,
    *,
    decimals: int | None = None,
    engineering: bool = True,
) -> str:
    if value is None:
        return "NOT_CHECKED"
    if isinstance(value, bool):
        return "بله" if value else "خیر"
    if isinstance(value, (int, float)):
        return _digits(_format_number(value, decimals), options, engineering=engineering)
    return _digits(str(value), options, engineering=engineering)


def _format_date(value: datetime, options: ReportRenderOptions) -> str:
    greg = value.date().isoformat()
    jalali = jdatetime.date.fromgregorian(date=value.date()).strftime("%Y/%m/%d")
    if options.date_style == "JALALI":
        return _digits(jalali, options)
    if options.date_style == "GREGORIAN":
        return _digits(greg, options, engineering=True)
    return f"{_digits(jalali, options)} / {_digits(greg, options, engineering=True)}"


def _looks_technical(text: str) -> bool:
    if not text:
        return False
    ascii_count = sum(ord(char) < 128 for char in text)
    return ascii_count / len(text) > 0.75 and (
        any(char.isdigit() for char in text)
        or any(char.isupper() for char in text)
        or any(token in text for token in ("kW", "kWh", "MW", "PV", "BESS", "IEC", "EN "))
    )


def _safe_text(value: Any, options: ReportRenderOptions, *, engineering: bool = False) -> str:
    rendered = _format_scalar(value, options, engineering=engineering)
    escaped = html.escape(rendered)
    if _looks_technical(rendered):
        return f'<bdi dir="ltr" class="technical">{escaped}</bdi>'
    return escaped


def _font_stack(primary: str, fallbacks: list[str]) -> str:
    names = [primary] + [name for name in fallbacks if name != primary]
    return ", ".join(f'"{name}"' if " " in name else name for name in names)


def _report_css(report: EngineeringReport, options: ReportRenderOptions) -> str:
    theme = report.theme
    typo = theme.typography
    page = options.page_format
    orientation = options.orientation.lower()
    body_stack = _font_stack(typo.body_family, typo.fallback_families)
    title_stack = _font_stack(typo.report_title_family, typo.fallback_families)
    section_stack = _font_stack(typo.section_title_family, typo.fallback_families)
    table_stack = _font_stack(typo.table_family, typo.fallback_families)
    return f"""
@page {{ size: {page} {orientation}; margin: 18mm 16mm 20mm 16mm; }}
* {{ box-sizing: border-box; }}
html {{ background: {theme.background}; }}
body {{
  margin: 0; background: {theme.surface}; color: {theme.text_primary};
  font-family: {body_stack}; font-size: 11pt; line-height: 1.75;
  direction: rtl; text-align: right;
}}
main {{ max-width: 1080px; margin: 0 auto; padding: 22px 28px 48px; }}
.cover {{ min-height: 78vh; display: flex; flex-direction: column; justify-content: center;
  border-bottom: 5px solid {theme.primary}; page-break-after: always; }}
.cover h1 {{ font-family: {title_stack}; font-size: 28pt; margin: 0 0 12px; color: {theme.primary}; }}
.cover .meta {{ color: {theme.text_secondary}; margin-top: 24px; }}
h2 {{ font-family: {section_stack}; color: {theme.primary}; border-bottom: 1px solid {theme.border};
  padding-bottom: 6px; margin-top: 32px; }}
h3 {{ font-family: {section_stack}; color: {theme.secondary}; }}
.toc {{ page-break-after: always; }}
.toc ol {{ padding-right: 24px; }}
.section.page-break {{ page-break-before: always; }}
.metrics {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; }}
.metric {{ border: 1px solid {theme.border}; border-radius: 8px; padding: 12px;
  background: {theme.background}; break-inside: avoid; }}
.metric .label {{ color: {theme.text_secondary}; font-size: 9.5pt; }}
.metric .value {{ direction: ltr; unicode-bidi: isolate; font-size: 16pt; font-weight: 700; margin-top: 5px; }}
.badge {{ display: inline-block; border: 1px solid {theme.border}; border-radius: 999px;
  padding: 1px 7px; font-size: 8.5pt; margin-inline-start: 5px; }}
.status-PASS {{ color: {theme.success}; border-color: {theme.success}; }}
.status-FAIL {{ color: {theme.danger}; border-color: {theme.danger}; }}
.status-WARNING {{ color: {theme.warning}; border-color: {theme.warning}; }}
.status-NOT_CHECKED {{ color: {theme.not_checked}; border-color: {theme.not_checked}; }}
.status-BLOCKED {{ color: {theme.danger}; border-color: {theme.danger}; }}
.status-REVIEW_REQUIRED {{ color: {theme.warning}; border-color: {theme.warning}; }}
table {{ width: 100%; border-collapse: collapse; margin: 12px 0 18px;
  font-family: {table_stack}; font-size: 9.5pt; break-inside: auto; }}
thead {{ display: table-header-group; }}
th, td {{ border: 1px solid {theme.border}; padding: 6px 8px; vertical-align: top; }}
th {{ background: {theme.background}; color: {theme.secondary}; }}
td.technical, .technical {{ direction: ltr; unicode-bidi: isolate; text-align: left; }}
.callout {{ border-right: 4px solid {theme.border}; background: {theme.background};
  padding: 10px 12px; margin: 10px 0; break-inside: avoid; }}
.callout.WARNING, .callout.REVIEW_REQUIRED {{ border-color: {theme.warning}; }}
.callout.DANGER {{ border-color: {theme.danger}; }}
.callout.NOT_CHECKED {{ border-color: {theme.not_checked}; }}
.callout.SUCCESS {{ border-color: {theme.success}; }}
.chart {{ margin: 18px 0; break-inside: avoid; overflow: hidden; }}
.caption {{ color: {theme.text_secondary}; font-size: 9pt; margin-top: 5px; }}
.document-control {{ width: auto; min-width: 55%; }}
.footer-note {{ color: {theme.text_secondary}; font-size: 8.5pt; margin-top: 30px; }}
@media print {{
  html, body {{ background: white; }}
  main {{ max-width: none; padding: 0; }}
  a {{ color: inherit; text-decoration: none; }}
}}
"""


def _render_metric(metric: ReportMetric, options: ReportRenderOptions) -> str:
    unit = f" {html.escape(metric.unit)}" if metric.unit else ""
    value = _format_scalar(metric.value, options, decimals=metric.decimals, engineering=True)
    validation = STATUS_FA.get(metric.validation_status, metric.validation_status)
    origin = ORIGIN_FA.get(metric.evidence_origin, metric.evidence_origin)
    badges = ""
    if options.show_evidence_badges:
        badges = (
            f'<span class="badge status-{metric.validation_status}">{html.escape(validation)}</span>'
            f'<span class="badge">{html.escape(origin)}</span>'
        )
    return (
        '<div class="metric">'
        f'<div class="label">{html.escape(metric.label)}{badges}</div>'
        f'<div class="value"><bdi dir="ltr">{html.escape(value)}{unit}</bdi></div>'
        '</div>'
    )


def _render_table(table: ReportTable, options: ReportRenderOptions) -> str:
    title = f"<h3>{html.escape(table.title)}</h3>" if table.title else ""
    head = "".join(
        f"<th>{html.escape(column.label)}"
        + (f" ({html.escape(column.unit)})" if column.unit else "")
        + "</th>"
        for column in table.columns
    )
    body_rows = []
    for row in table.rows:
        cells = []
        for column, value in zip(table.columns, row):
            rendered = _safe_text(value, options, engineering=column.technical)
            klass = ' class="technical"' if column.technical or isinstance(value, (int, float)) else ""
            cells.append(f"<td{klass}>{rendered}</td>")
        body_rows.append("<tr>" + "".join(cells) + "</tr>")
    return title + "<table><thead><tr>" + head + "</tr></thead><tbody>" + "".join(body_rows) + "</tbody></table>"


def render_report_html(
    report: EngineeringReport,
    *,
    options: ReportRenderOptions | None = None,
) -> str:
    options = options or ReportRenderOptions()
    metadata = report.metadata
    css = _report_css(report, options)

    toc = ""
    if options.include_toc:
        toc_items = "".join(
            f'<li><a href="#{html.escape(section.section_id)}">{html.escape(section.title)}</a></li>'
            for section in report.sections
        )
        toc = f'<section class="toc"><h2>فهرست مطالب</h2><ol>{toc_items}</ol></section>'

    sections = []
    for section in report.sections:
        chunks = [
            f'<section id="{html.escape(section.section_id)}" class="section{" page-break" if section.page_break_before else ""}">',
            f"<h2>{html.escape(section.title)}</h2>",
        ]
        for paragraph in section.paragraphs:
            direction = "rtl" if paragraph.direction == "RTL" else "ltr" if paragraph.direction == "LTR" else "auto"
            chunks.append(f'<p dir="{direction}">{html.escape(paragraph.text)}</p>')
        if section.metrics:
            chunks.append('<div class="metrics">')
            chunks.extend(_render_metric(metric, options) for metric in section.metrics)
            chunks.append("</div>")
        chunks.extend(_render_table(table, options) for table in section.tables)
        for chart in section.charts:
            try:
                svg = render_chart_svg(chart, theme=report.theme)
                chunks.append(f'<figure class="chart">{svg}')
                if chart.caption:
                    chunks.append(f'<figcaption class="caption">{html.escape(chart.caption)}</figcaption>')
                chunks.append("</figure>")
            except ValueError:
                chunks.append(
                    '<div class="callout NOT_CHECKED"><strong>نمودار بررسی نشده</strong>'
                    f'<div>{html.escape(chart.title)} - NOT_CHECKED</div></div>'
                )
        for callout in section.callouts:
            chunks.append(
                f'<div class="callout {callout.kind}"><strong>{html.escape(callout.title)}</strong>'
                f'<div>{html.escape(callout.body)}</div></div>'
            )
        chunks.append("</section>")
        sections.append("".join(chunks))

    control_rows = [
        ("شماره گزارش", metadata.report_id),
        ("ویرایش", str(metadata.revision)),
        ("وضعیت", metadata.status),
        ("تاریخ", _format_date(metadata.created_at, options)),
        ("نسخه نرم افزار", metadata.software_version),
    ]
    control = "".join(
        f"<tr><th>{html.escape(label)}</th><td class=\"technical\">{html.escape(value)}</td></tr>"
        for label, value in control_rows
    )

    csp = "default-src 'none'; img-src data:; style-src 'unsafe-inline'; font-src data:; base-uri 'none'; form-action 'none'"
    return (
        "<!doctype html><html lang=\"fa-IR\" dir=\"rtl\"><head>"
        '<meta charset="utf-8">'
        f'<meta http-equiv="Content-Security-Policy" content="{html.escape(csp)}">'
        f"<title>{html.escape(metadata.title)}</title>"
        f"<style>{css}</style></head><body><main>"
        '<section class="cover">'
        f"<h1>{html.escape(metadata.title)}</h1>"
        + (f"<p>{html.escape(metadata.subtitle)}</p>" if metadata.subtitle else "")
        + f'<div class="meta"><table class="document-control">{control}</table></div>'
        '<p class="footer-note">این گزارش فقط بازنمایی نتایج مهندسی ثبت شده است و مقدار مهندسی جدیدی محاسبه یا اختراع نمی کند.</p>'
        "</section>"
        + toc
        + "".join(sections)
        + "</main></body></html>"
    )


def report_html_artifact(
    report: EngineeringReport,
    *,
    options: ReportRenderOptions | None = None,
) -> tuple[ReportArtifact, bytes]:
    payload = render_report_html(report, options=options).encode("utf-8")
    artifact = ReportArtifact(
        report_id=report.metadata.report_id,
        format="HTML",
        media_type="text/html; charset=utf-8",
        content_sha256=hashlib.sha256(payload).hexdigest(),
        renderer_version=report.renderer_version,
        template_version=report.metadata.template_version,
        size_bytes=len(payload),
    )
    return artifact, payload


def pdf_renderer_status() -> dict[str, str | bool]:
    available = importlib.util.find_spec("weasyprint") is not None
    return {
        "capability_status": "FOUNDATION_ONLY",
        "runtime_available": available,
        "renderer": "WEASYPRINT" if available else "NONE",
        "reason": (
            "Renderer import is available but Persian RTL visual QA is still required."
            if available
            else "No deployment-validated PDF renderer is installed in the Vida runtime."
        ),
    }


def render_report_pdf(
    report: EngineeringReport,
    *,
    options: ReportRenderOptions | None = None,
) -> bytes:
    if importlib.util.find_spec("weasyprint") is None:
        raise RuntimeError("PDF_RENDERER_UNAVAILABLE")
    from weasyprint import HTML

    def no_external_fetch(url: str, *args, **kwargs):
        if url.startswith("data:"):
            from weasyprint import default_url_fetcher
            return default_url_fetcher(url, *args, **kwargs)
        raise ValueError("External report asset fetch is disabled")

    html_text = render_report_html(report, options=options)
    return HTML(string=html_text, url_fetcher=no_external_fetch).write_pdf()
