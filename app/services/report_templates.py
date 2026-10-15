"""Vida report template registry.

Templates define presentation structure only. They never calculate engineering
values and never manufacture missing sections.
"""
from __future__ import annotations

from typing import Literal

from pydantic import Field

from ..platform.models import Identifier, Model
from ..platform.reporting import EngineeringReport


class ReportTemplateSection(Model):
    section_key: Identifier
    title_fa: str
    title_en: str
    required: bool = False
    page_break_before: bool = False


class ReportTemplate(Model):
    template_id: Identifier
    report_type: str
    title_fa: str
    title_en: str
    default_language: Literal["fa-IR", "en-US"] = "fa-IR"
    sections: list[ReportTemplateSection] = Field(min_length=1, max_length=100)
    limitations: list[str] = Field(default_factory=list, max_length=50)


def _s(key: str, fa: str, en: str, *, required: bool = False, page: bool = False) -> ReportTemplateSection:
    return ReportTemplateSection(
        section_key=key,
        title_fa=fa,
        title_en=en,
        required=required,
        page_break_before=page,
    )


TEMPLATES = [
    ReportTemplate(
        template_id="template.pv_detailed_engineering.v1",
        report_type="PV_DETAILED_ENGINEERING_REPORT",
        title_fa="گزارش مهندسی تفصیلی نیروگاه خورشیدی",
        title_en="PV Detailed Engineering Report",
        sections=[
            _s("01_executive_summary", "خلاصه اجرایی", "Executive Summary", required=True),
            _s("02_design_basis", "مبنای طراحی", "Design Basis", required=True),
            _s("03_assumptions", "فرضیات", "Assumptions"),
            _s("04_solar_resource", "منبع خورشیدی", "Solar Resource"),
            _s("06_geometry_layout", "هندسه و جانمایی", "Geometry and Layout", page=True),
            _s("07_module_selection", "انتخاب پنل", "Module Selection"),
            _s("08_inverter_selection", "انتخاب اینورتر", "Inverter Selection"),
            _s("09_string_design", "طراحی استرینگ", "String Design"),
            _s("10_mppt_assignment", "تخصیص MPPT", "MPPT Assignment"),
            _s("13_loss_analysis", "تحلیل تلفات", "Loss Analysis"),
            _s("14_pv_physics", "مدل فیزیکی PV", "PV Physics"),
            _s("15_hourly_simulation", "شبیه سازی ساعتی", "Hourly Simulation", page=True),
            _s("16_energy_flow", "تراز انرژی", "Energy Flow"),
            _s("18_yield", "تولید انرژی", "Energy Yield"),
            _s("19_reliability", "قابلیت اطمینان", "Reliability"),
            _s("20_resilience", "تاب آوری", "Resilience"),
            _s("21_financial_analysis", "تحلیل مالی", "Financial Analysis", page=True),
            _s("27_qa_validation", "کنترل کیفیت و اعتبارسنجی", "QA and Validation"),
            _s("30_bom", "فهرست تجهیزات", "BOM"),
            _s("31_boq", "مقادیر اجرایی", "BOQ"),
        ],
        limitations=[
            "Template structure does not imply that every section is available.",
            "Missing engineering data must remain NOT_CHECKED or omitted.",
        ],
    ),
    ReportTemplate(
        template_id="template.feasibility.v1",
        report_type="FEASIBILITY_REPORT",
        title_fa="گزارش امکان سنجی فنی و اقتصادی",
        title_en="Technical and Economic Feasibility Report",
        sections=[
            _s("01_executive_summary", "خلاصه مدیریتی", "Executive Summary", required=True),
            _s("02_design_basis", "مبنای مطالعه", "Study Basis", required=True),
            _s("04_solar_resource", "منبع انرژی", "Energy Resource"),
            _s("18_yield", "برآورد تولید", "Yield Estimate"),
            _s("21_financial_analysis", "تحلیل مالی", "Financial Analysis"),
            _s("25_candidate_comparison", "مقایسه گزینه ها", "Candidate Comparison"),
            _s("27_qa_validation", "اعتبارسنجی", "Validation"),
        ],
    ),
    ReportTemplate(
        template_id="template.site_assessment.v1",
        report_type="SITE_ASSESSMENT_REPORT",
        title_fa="گزارش ارزیابی سایت",
        title_en="Site Assessment Report",
        sections=[
            _s("02_design_basis", "اطلاعات پایه سایت", "Site Basis", required=True),
            _s("04_solar_resource", "منبع خورشیدی", "Solar Resource"),
            _s("06_geometry_layout", "هندسه و جانمایی", "Geometry and Layout"),
            _s("27_qa_validation", "کنترل کیفیت داده ها", "Data QA"),
        ],
    ),
    ReportTemplate(
        template_id="template.electrical_design.v1",
        report_type="ELECTRICAL_DESIGN_REPORT",
        title_fa="گزارش طراحی الکتریکی",
        title_en="Electrical Design Report",
        sections=[
            _s("01_executive_summary", "خلاصه طراحی", "Design Summary", required=True),
            _s("02_design_basis", "مبنای طراحی", "Design Basis", required=True),
            _s("08_inverter_selection", "انتخاب اینورتر", "Inverter Selection"),
            _s("09_string_design", "طراحی استرینگ", "String Design"),
            _s("10_mppt_assignment", "تخصیص MPPT", "MPPT Assignment"),
            _s("27_qa_validation", "کنترل ها و اعتبارسنجی", "Checks and Validation"),
            _s("30_bom", "فهرست تجهیزات", "BOM"),
            _s("31_boq", "مقادیر اجرایی", "BOQ"),
        ],
    ),
    ReportTemplate(
        template_id="template.structural_screening.v1",
        report_type="STRUCTURAL_SCREENING_REPORT",
        title_fa="گزارش غربالگری سازه و فونداسیون",
        title_en="Structural and Foundation Screening Report",
        sections=[
            _s("02_design_basis", "مبنای طراحی", "Design Basis", required=True),
            _s("03_assumptions", "فرضیات", "Assumptions"),
            _s("27_qa_validation", "کنترل ها و اعتبارسنجی", "Checks and Validation"),
        ],
        limitations=[
            "Template does not constitute structural approval or professional sign-off."
        ],
    ),
    ReportTemplate(
        template_id="template.performance_review.v1",
        report_type="PERFORMANCE_REVIEW_REPORT",
        title_fa="گزارش بازبینی عملکرد",
        title_en="Performance Review Report",
        sections=[
            _s("01_executive_summary", "خلاصه عملکرد", "Performance Summary", required=True),
            _s("15_hourly_simulation", "پروفایل زمانی", "Time Series"),
            _s("16_energy_flow", "تراز انرژی", "Energy Flow"),
            _s("18_yield", "تولید انرژی", "Energy Yield"),
            _s("19_reliability", "قابلیت اطمینان", "Reliability"),
            _s("27_qa_validation", "اعتبارسنجی", "Validation"),
        ],
    ),
]


def template_registry() -> list[dict]:
    return [template.model_dump(mode="json") for template in TEMPLATES]


def get_template(template_id: str) -> ReportTemplate:
    for template in TEMPLATES:
        if template.template_id == template_id:
            return template
    raise ValueError("Unknown report template")


def get_template_for_report_type(report_type: str) -> ReportTemplate | None:
    return next((template for template in TEMPLATES if template.report_type == report_type), None)


def template_gap_report(template: ReportTemplate, available_section_keys: set[str]) -> dict:
    required = [section.section_key for section in template.sections if section.required]
    missing_required = sorted(key for key in required if key not in available_section_keys)
    missing_optional = sorted(
        section.section_key
        for section in template.sections
        if not section.required and section.section_key not in available_section_keys
    )
    return {
        "template_id": template.template_id,
        "missing_required": missing_required,
        "missing_optional": missing_optional,
        "ready": not missing_required,
    }

def apply_template_to_report(
    report: EngineeringReport,
    template_id: str,
) -> EngineeringReport:
    """Apply presentation ordering/titles without creating missing engineering data."""
    template = get_template(template_id)
    available = {
        section.section_id.removeprefix("section."): section
        for section in report.sections
    }
    ordered = []
    for spec in template.sections:
        section = available.pop(spec.section_key, None)
        if section is None:
            continue
        title = spec.title_fa if report.metadata.language == "fa-IR" else spec.title_en
        ordered.append(
            section.model_copy(
                update={
                    "title": title,
                    "page_break_before": spec.page_break_before,
                }
            )
        )
    for section in report.sections:
        key = section.section_id.removeprefix("section.")
        if key in available:
            ordered.append(section)
            available.pop(key, None)
    return report.model_copy(
        update={
            "metadata": report.metadata.model_copy(
                update={"report_type": template.report_type}
            ),
            "sections": ordered,
        }
    )
