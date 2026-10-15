"""Vida-native Technical Intake builder.

This layer references ProjectIntakeDraft truth and does not duplicate raw load/site payloads.
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone

from ..platform.integrations import ProjectIntakeDraft
from ..platform.technical_intake import TechnicalIntake, TechnicalIntakeItem


def _stable_intake_id(project_id: str) -> str:
    return "tech-intake." + hashlib.sha256(project_id.encode("utf-8")).hexdigest()[:24]


def _has_site_location(draft: ProjectIntakeDraft) -> bool:
    site = draft.site
    return (
        site.latitude_deg is not None
        or site.geometry is not None
        or bool(site.address)
        or bool(site.province and site.city)
    )


def _has_energy_basis(draft: ProjectIntakeDraft) -> bool:
    requirements = draft.requirements or {}
    return bool(
        draft.loads
        or draft.bill_record is not None
        or any(
            requirements.get(key) is not None
            for key in (
                "requested_capacity_kwp",
                "target_dc_kwp",
                "monthly_consumption_kwh",
                "peak_load_kw",
            )
        )
    )


def build_from_project_draft(
    draft: ProjectIntakeDraft,
    *,
    crm_lead_id: str | None = None,
    requested_studies: list[str] | None = None,
    revision: int | None = None,
) -> TechnicalIntake:
    studies = list(requested_studies or [])
    has_site = _has_site_location(draft)
    has_energy = _has_energy_basis(draft)
    has_requirements = bool(draft.requirements)

    items = [
        TechnicalIntakeItem(
            item_key="site_location",
            category="SITE",
            state="PROVIDED" if has_site else "MISSING",
            blocking=True,
            source_reference=f"ProjectIntakeDraft:{draft.request_id}:site",
        ),
        TechnicalIntakeItem(
            item_key="energy_basis",
            category="ENERGY_BASIS",
            state="PROVIDED" if has_energy else "MISSING",
            blocking=True,
            source_reference=f"ProjectIntakeDraft:{draft.request_id}:energy",
        ),
        TechnicalIntakeItem(
            item_key="requirements",
            category="REQUIREMENTS",
            state="PROVIDED" if has_requirements else "MISSING",
            blocking=True,
            source_reference=f"ProjectIntakeDraft:{draft.request_id}:requirements",
        ),
        TechnicalIntakeItem(
            item_key="equipment_preferences",
            category="EQUIPMENT",
            state="PROVIDED" if (
                draft.equipment_preferences or draft.unresolved_equipment_preferences
            ) else "NOT_CHECKED",
            blocking=False,
            source_reference=f"ProjectIntakeDraft:{draft.request_id}:equipment_preferences",
        ),
        TechnicalIntakeItem(
            item_key="requested_studies",
            category="STUDY_SELECTION",
            state="PROVIDED" if studies else "NOT_CHECKED",
            blocking=False,
            note=None if studies else "Study selection is a downstream triage/orchestration decision.",
        ),
    ]

    required = items[:3]
    completeness = sum(item.state == "PROVIDED" for item in required) / len(required)
    blockers = list(dict.fromkeys(draft.blockers))
    for item in required:
        if item.state == "MISSING":
            code = {
                "site_location": "SITE_LOCATION_REQUIRED",
                "energy_basis": "LOADS_OR_BILL_REQUIRED",
                "requirements": "REQUIREMENTS_MISSING",
            }[item.item_key]
            if code not in blockers:
                blockers.append(code)

    if draft.engineering_readiness == "INVALID":
        readiness = "INVALID"
    elif blockers or draft.engineering_readiness != "READY_FOR_ENGINEERING":
        readiness = "NEEDS_INFORMATION"
    else:
        readiness = "READY_FOR_TRIAGE"

    return TechnicalIntake(
        intake_id=_stable_intake_id(draft.project_id),
        project_id=draft.project_id,
        source_request_id=draft.source_request_id,
        correlation_id=draft.correlation_id,
        crm_lead_id=crm_lead_id,
        project_intake_revision=draft.revision,
        revision=revision or draft.revision,
        requested_studies=studies,
        items=items,
        blockers=blockers,
        readiness=readiness,
        required_completeness=completeness,
        source_references=[
            f"IntegrationRequest:{draft.request_id}",
            f"ProjectIntakeDraft:{draft.project_id}:r{draft.revision}",
        ],
        created_at=datetime.now(timezone.utc),
    )
