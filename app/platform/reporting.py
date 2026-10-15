"""Vida-owned professional engineering report presentation contracts.

These models are presentation-only. They never calculate engineering values and
must preserve NOT_CHECKED / evidence / validation semantics from canonical
engineering results.
"""
from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field, model_validator

from .models import Identifier, Model


HexColor = Annotated[str, Field(pattern=r"^#[0-9A-Fa-f]{6}$")]
FontFamily = Annotated[
    str,
    Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9 _-]+$"),
]
ReportStatus = Literal[
    "DRAFT",
    "FOR_REVIEW",
    "REVIEWED",
    "APPROVED",
    "ISSUED",
    "SUPERSEDED",
    "AS_BUILT",
]
ValidationStatus = Literal[
    "PASS",
    "FAIL",
    "WARNING",
    "NOT_CHECKED",
    "BLOCKED",
    "REVIEW_REQUIRED",
]
EvidenceOrigin = Literal[
    "MEASURED",
    "DERIVED",
    "ASSUMED",
    "USER_PROVIDED",
    "EXTERNAL_SOURCE",
    "NOT_CHECKED",
]
Scalar = str | int | float | bool | None


class FontRecord(Model):
    font_id: Identifier
    family: FontFamily
    style: Literal["NORMAL", "ITALIC"] = "NORMAL"
    weight: Annotated[int, Field(ge=100, le=900, strict=True)] = 400
    source: Annotated[str, Field(min_length=1, max_length=1024)]
    license: Annotated[str, Field(min_length=1, max_length=256)]
    license_reference: str | None = Field(default=None, max_length=2048)
    redistribution_allowed: bool
    embedding_allowed: bool
    file_hash: str | None = Field(
        default=None, pattern=r"^[0-9a-fA-F]{64}$"
    )
    asset_reference: str | None = Field(default=None, max_length=1024)
    glyph_test_status: Literal["NOT_TESTED", "PASS", "FAIL"] = "NOT_TESTED"
    enabled: bool = False
    reference_only: bool = False

    @model_validator(mode="after")
    def usable_font_has_verified_asset(self):
        if self.reference_only and self.enabled:
            raise ValueError("Reference-only font cannot be enabled")
        if self.enabled and not self.embedding_allowed:
            raise ValueError("Enabled report font must permit embedding")
        if self.enabled and not self.redistribution_allowed:
            raise ValueError("Enabled distributed report font must permit redistribution")
        if self.enabled and (self.asset_reference is None or self.file_hash is None):
            raise ValueError("Enabled report font requires managed asset reference and SHA-256")
        if self.enabled and self.glyph_test_status != "PASS":
            raise ValueError("Enabled report font requires passing glyph tests")
        return self


class FontRegistry(Model):
    fonts: list[FontRecord] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def unique_font_ids(self):
        ids = [font.font_id for font in self.fonts]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate font IDs")
        return self

    def get(self, font_id: str) -> FontRecord | None:
        return next((font for font in self.fonts if font.font_id == font_id), None)


class ReportTypography(Model):
    report_title_family: FontFamily = "Estedad"
    section_title_family: FontFamily = "Estedad"
    subsection_title_family: FontFamily = "Vazirmatn"
    body_family: FontFamily = "Vazirmatn"
    table_family: FontFamily = "Vazirmatn"
    caption_family: FontFamily = "Vazirmatn"
    numeric_family: FontFamily = "Vazirmatn"
    diagram_family: FontFamily = "Vazirmatn"
    fallback_families: list[FontFamily] = Field(
        default_factory=lambda: ["Tahoma", "Arial", "sans-serif"],
        min_length=1,
        max_length=10,
    )


class VidaReportTheme(Model):
    theme_id: Identifier = "vida.report.green.v1"
    primary: HexColor = "#126B4D"
    secondary: HexColor = "#24453A"
    accent: HexColor = "#2E8B65"
    background: HexColor = "#F7F9F8"
    surface: HexColor = "#FFFFFF"
    border: HexColor = "#D9E2DE"
    text_primary: HexColor = "#18211E"
    text_secondary: HexColor = "#5A6862"
    success: HexColor = "#176B43"
    warning: HexColor = "#946200"
    danger: HexColor = "#A72D2D"
    not_checked: HexColor = "#6C757D"
    measured: HexColor = "#245FA5"
    derived: HexColor = "#176B43"
    assumed: HexColor = "#946200"
    external_source: HexColor = "#6F42C1"
    typography: ReportTypography = Field(default_factory=ReportTypography)


class ReportMetadata(Model):
    report_id: Identifier
    project_id: Identifier
    study_id: Identifier | None = None
    site_id: Identifier | None = None
    customer_reference: str | None = Field(default=None, max_length=512)
    report_type: Annotated[str, Field(min_length=1, max_length=128)]
    title: Annotated[str, Field(min_length=1, max_length=512)]
    subtitle: str | None = Field(default=None, max_length=1024)
    revision: Annotated[int, Field(ge=1, strict=True)]
    supersedes_revision: Annotated[int, Field(ge=1, strict=True)] | None = None
    status: ReportStatus = "DRAFT"
    language: Literal["fa-IR", "en-US"] = "fa-IR"
    created_at: datetime
    issued_at: datetime | None = None
    prepared_by: str | None = Field(default=None, max_length=256)
    checked_by: str | None = Field(default=None, max_length=256)
    approved_by: str | None = Field(default=None, max_length=256)
    software_version: Annotated[str, Field(min_length=1, max_length=128)]
    study_manifest_reference: str | None = Field(default=None, max_length=1024)
    input_hash: str | None = Field(default=None, max_length=128)
    result_hash: str | None = Field(default=None, max_length=128)
    template_version: Annotated[str, Field(min_length=1, max_length=64)] = "1.0"

    @model_validator(mode="after")
    def revision_and_issue_state_are_consistent(self):
        if self.revision == 1 and self.supersedes_revision is not None:
            raise ValueError("FIRST_REPORT_REVISION_CANNOT_SUPERSEDE")
        if (
            self.supersedes_revision is not None
            and self.supersedes_revision != self.revision - 1
        ):
            raise ValueError("REPORT_MUST_SUPERSEDE_IMMEDIATE_PREDECESSOR")
        if self.status in {"ISSUED", "SUPERSEDED", "AS_BUILT"} and self.issued_at is None:
            raise ValueError("Issued/superseded/as-built report requires issued_at")
        return self


class ReportMetric(Model):
    metric_id: Identifier
    label: Annotated[str, Field(min_length=1, max_length=256)]
    value: Scalar = None
    unit: str | None = Field(default=None, max_length=64)
    evidence_origin: EvidenceOrigin = "NOT_CHECKED"
    validation_status: ValidationStatus = "NOT_CHECKED"
    engineering_reference: str | None = Field(default=None, max_length=1024)
    decimals: Annotated[int, Field(ge=0, le=8, strict=True)] | None = None

    @model_validator(mode="after")
    def unknown_value_stays_unknown(self):
        if self.value is None and self.validation_status in {"PASS", "FAIL"}:
            raise ValueError("Missing metric value cannot be PASS/FAIL")
        return self


class ReportParagraph(Model):
    paragraph_id: Identifier
    text: Annotated[str, Field(min_length=1, max_length=20000)]
    direction: Literal["AUTO", "RTL", "LTR"] = "AUTO"


class ReportTableColumn(Model):
    column_id: Identifier
    label: Annotated[str, Field(min_length=1, max_length=256)]
    unit: str | None = Field(default=None, max_length=64)
    align: Literal["AUTO", "RIGHT", "CENTER", "LEFT"] = "AUTO"
    technical: bool = False


class ReportTable(Model):
    table_id: Identifier
    title: str | None = Field(default=None, max_length=512)
    columns: list[ReportTableColumn] = Field(min_length=1, max_length=100)
    rows: list[list[Scalar]] = Field(default_factory=list, max_length=5000)
    source_reference: str | None = Field(default=None, max_length=1024)

    @model_validator(mode="after")
    def rectangular(self):
        width = len(self.columns)
        if any(len(row) != width for row in self.rows):
            raise ValueError("Report table rows must match column count")
        return self


class ReportChartSeries(Model):
    series_id: Identifier
    label: Annotated[str, Field(min_length=1, max_length=256)]
    values: list[float | None] = Field(min_length=1, max_length=100000)
    unit: str | None = Field(default=None, max_length=64)


class ReportChart(Model):
    chart_id: Identifier
    chart_type: Literal[
        "LINE",
        "BAR",
        "STACKED_BAR",
        "AREA",
        "SCATTER",
        "HISTOGRAM",
        "HEATMAP",
        "WIND_ROSE",
        "WATERFALL",
        "SANKEY",
    ]
    title: Annotated[str, Field(min_length=1, max_length=512)]
    categories: list[str] = Field(default_factory=list, max_length=100000)
    series: list[ReportChartSeries] = Field(min_length=1, max_length=100)
    caption: str | None = Field(default=None, max_length=1024)
    source_reference: str | None = Field(default=None, max_length=1024)

    @model_validator(mode="after")
    def aligned_series(self):
        if self.categories:
            expected = len(self.categories)
            if any(len(series.values) != expected for series in self.series):
                raise ValueError("Chart series length must match categories")
        return self


class ReportCallout(Model):
    callout_id: Identifier
    kind: Literal[
        "INFO",
        "SUCCESS",
        "WARNING",
        "DANGER",
        "NOT_CHECKED",
        "REVIEW_REQUIRED",
    ]
    title: Annotated[str, Field(min_length=1, max_length=256)]
    body: Annotated[str, Field(min_length=1, max_length=5000)]


class ReportArtifactReference(Model):
    artifact_id: Identifier
    label: Annotated[str, Field(min_length=1, max_length=256)]
    media_type: Annotated[str, Field(min_length=1, max_length=128)]
    source_reference: str | None = Field(default=None, max_length=1024)


class ReportSection(Model):
    section_id: Identifier
    title: Annotated[str, Field(min_length=1, max_length=512)]
    paragraphs: list[ReportParagraph] = Field(default_factory=list, max_length=1000)
    metrics: list[ReportMetric] = Field(default_factory=list, max_length=1000)
    tables: list[ReportTable] = Field(default_factory=list, max_length=100)
    charts: list[ReportChart] = Field(default_factory=list, max_length=100)
    callouts: list[ReportCallout] = Field(default_factory=list, max_length=100)
    artifacts: list[ReportArtifactReference] = Field(default_factory=list, max_length=100)
    page_break_before: bool = False


class EngineeringReport(Model):
    schema_version: Literal["1.0"] = "1.0"
    metadata: ReportMetadata
    theme: VidaReportTheme = Field(default_factory=VidaReportTheme)
    font_registry: FontRegistry = Field(default_factory=FontRegistry)
    sections: list[ReportSection] = Field(min_length=1, max_length=200)
    source_references: list[str] = Field(default_factory=list, max_length=2000)
    renderer_version: Annotated[str, Field(min_length=1, max_length=64)] = "vida-report-html-v1"

    @model_validator(mode="after")
    def unique_section_ids(self):
        ids = [section.section_id for section in self.sections]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate report section IDs")
        return self


class ReportRenderOptions(Model):
    page_format: Literal["A4", "A3"] = "A4"
    orientation: Literal["PORTRAIT", "LANDSCAPE"] = "PORTRAIT"
    digit_style: Literal["PERSIAN_DIGITS", "LATIN_DIGITS", "MIXED_ENGINEERING"] = "MIXED_ENGINEERING"
    date_style: Literal["JALALI", "GREGORIAN", "BOTH"] = "BOTH"
    include_toc: bool = True
    show_evidence_badges: bool = True


class ReportArtifact(Model):
    report_id: Identifier
    format: Literal["HTML", "PDF", "MARKDOWN", "JSON"]
    media_type: Annotated[str, Field(min_length=1, max_length=128)]
    content_sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    renderer_version: Annotated[str, Field(min_length=1, max_length=64)]
    template_version: Annotated[str, Field(min_length=1, max_length=64)]
    size_bytes: Annotated[int, Field(ge=0, strict=True)]
