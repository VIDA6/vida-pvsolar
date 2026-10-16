from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.platform.integrations import IntegrationCustomer, IntegrationSite, ProjectIntakeDraft
from app.services import technical_intake, technical_intake_storage


def _draft(*, ready=True):
    return ProjectIntakeDraft(
        project_id="project.tech-1",
        request_id="intake.req-1",
        source="PARS_ENERGY",
        source_request_id="req-1",
        correlation_id="corr-1",
        revision=1,
        customer=IntegrationCustomer(full_name="Technical Intake Customer"),
        site=IntegrationSite(
            site_id="site.tech-1",
            latitude_deg=35.7 if ready else None,
            longitude_deg=51.4 if ready else None,
        ),
        loads=[],
        bill_record={"monthly_kwh": 1000} if ready else None,
        requirements={"project_type": "ROOFTOP"} if ready else {},
        equipment_preferences=[],
        unresolved_equipment_preferences=[],
        blockers=[] if ready else [
            "SITE_LOCATION_REQUIRED",
            "LOADS_OR_BILL_REQUIRED",
            "REQUIREMENTS_MISSING",
        ],
        engineering_readiness="READY_FOR_ENGINEERING" if ready else "NEEDS_INFORMATION",
        created_at=datetime(2026, 10, 5, tzinfo=timezone.utc),
    )


def test_ready_draft_becomes_ready_for_triage_without_study_inference():
    result = technical_intake.build_from_project_draft(
        _draft(ready=True), crm_lead_id="lead.1"
    )
    assert result.readiness == "READY_FOR_TRIAGE"
    assert result.required_completeness == 1.0
    assert result.requested_studies == []
    study = next(item for item in result.items if item.item_key == "requested_studies")
    assert study.state == "NOT_CHECKED"
    assert study.blocking is False
    assert result.crm_lead_id == "lead.1"


def test_missing_draft_preserves_explicit_blockers():
    result = technical_intake.build_from_project_draft(_draft(ready=False))
    assert result.readiness == "NEEDS_INFORMATION"
    assert result.required_completeness == 0.0
    assert result.blockers == [
        "SITE_LOCATION_REQUIRED",
        "LOADS_OR_BILL_REQUIRED",
        "REQUIREMENTS_MISSING",
    ]
    assert all(item.state == "MISSING" for item in result.items[:3])


def test_requested_studies_are_only_explicit_caller_input():
    result = technical_intake.build_from_project_draft(
        _draft(),
        requested_studies=["PV_FEASIBILITY", "BESS_SCREENING"],
    )
    assert result.requested_studies == ["PV_FEASIBILITY", "BESS_SCREENING"]
    study = next(item for item in result.items if item.item_key == "requested_studies")
    assert study.state == "PROVIDED"


def test_intake_does_not_duplicate_raw_site_or_load_payloads():
    result = technical_intake.build_from_project_draft(_draft())
    payload = result.model_dump(mode="json")
    assert "site" not in payload
    assert "loads" not in payload
    assert "bill_record" not in payload
    assert any(ref.startswith("ProjectIntakeDraft:") for ref in result.source_references)


def test_revision_storage_is_idempotent_and_conflict_safe(tmp_path):
    db = tmp_path / "technical_intake.sqlite3"
    first = technical_intake.build_from_project_draft(_draft())
    saved = technical_intake_storage.save_revision(db, first)
    replay = technical_intake_storage.save_revision(db, first)
    assert saved == replay
    assert technical_intake_storage.get_latest(db, first.intake_id) == first

    changed = first.model_copy(update={"requested_studies": ["PV_FEASIBILITY"]})
    with pytest.raises(ValueError, match="TECHNICAL_INTAKE_REVISION_CONFLICT"):
        technical_intake_storage.save_revision(db, changed)


def test_new_revision_preserves_history(tmp_path):
    db = tmp_path / "technical_intake.sqlite3"
    first = technical_intake.build_from_project_draft(_draft(), revision=1)
    second = technical_intake.build_from_project_draft(
        _draft(), revision=2, requested_studies=["PV_FEASIBILITY"]
    )
    technical_intake_storage.save_revision(db, first)
    technical_intake_storage.save_revision(db, second)
    revisions = technical_intake_storage.list_revisions(db, first.intake_id)
    assert [item.revision for item in revisions] == [1, 2]
    assert technical_intake_storage.get_latest(db, first.intake_id).revision == 2


def test_schema_version_is_explicit(tmp_path):
    assert technical_intake_storage.initialize_store(
        tmp_path / "technical_intake.sqlite3"
    ) == {
        "state": "READY",
        "schema_version": "1.0",
        "migration_version": 1,
    }
