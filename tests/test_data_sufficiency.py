from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.platform.data_sufficiency import StudyDataRequirement, StudyRequirementSet
from app.platform.technical_intake import TechnicalIntake, TechnicalIntakeItem
from app.services import data_sufficiency, data_sufficiency_storage


def _intake(*, ready=True, studies=None):
    provided = "PROVIDED" if ready else "MISSING"
    return TechnicalIntake(
        intake_id="tech-intake.1",
        project_id="project.1",
        source_request_id="req.1",
        project_intake_revision=1,
        revision=1,
        requested_studies=list(studies or []),
        items=[
            TechnicalIntakeItem(
                item_key="site_location",
                category="SITE",
                state=provided,
                blocking=True,
                source_reference="draft:site",
            ),
            TechnicalIntakeItem(
                item_key="energy_basis",
                category="ENERGY_BASIS",
                state=provided,
                blocking=True,
                source_reference="draft:energy",
            ),
            TechnicalIntakeItem(
                item_key="requirements",
                category="REQUIREMENTS",
                state=provided,
                blocking=True,
                source_reference="draft:requirements",
            ),
            TechnicalIntakeItem(
                item_key="equipment_preferences",
                category="EQUIPMENT",
                state="NOT_CHECKED",
                blocking=False,
            ),
        ],
        blockers=[] if ready else [
            "SITE_LOCATION_REQUIRED",
            "LOADS_OR_BILL_REQUIRED",
            "REQUIREMENTS_MISSING",
        ],
        readiness="READY_FOR_TRIAGE" if ready else "NEEDS_INFORMATION",
        required_completeness=1.0 if ready else 0.0,
        created_at=datetime(2026, 10, 5, tzinfo=timezone.utc),
    )


def _rule(study="PV_FEASIBILITY"):
    return StudyRequirementSet(
        study_type=study,
        version="1",
        source_reference="project-study-policy:v1",
        requirements=[
            StudyDataRequirement(
                requirement_key="site",
                intake_item_key="site_location",
            ),
            StudyDataRequirement(
                requirement_key="energy",
                intake_item_key="energy_basis",
            ),
            StudyDataRequirement(
                requirement_key="requirements",
                intake_item_key="requirements",
            ),
            StudyDataRequirement(
                requirement_key="equipment",
                intake_item_key="equipment_preferences",
                blocking=False,
            ),
        ],
    )


def test_no_study_selection_remains_not_checked():
    result = data_sufficiency.evaluate(_intake(), [_rule()])
    assert result.readiness == "NOT_CHECKED"
    assert result.blockers == ["STUDY_SELECTION_REQUIRED"]


def test_missing_requirement_definition_remains_not_checked():
    result = data_sufficiency.evaluate(
        _intake(studies=["PV_FEASIBILITY"]),
        [],
    )
    assert result.readiness == "NOT_CHECKED"
    assert result.blockers == [
        "STUDY_REQUIREMENTS_NOT_DEFINED:PV_FEASIBILITY"
    ]
    assert result.study_summaries[0].readiness == "NOT_CHECKED"


def test_ready_intake_with_explicit_rules_is_ready_for_orchestration():
    result = data_sufficiency.evaluate(
        _intake(studies=["PV_FEASIBILITY"]),
        [_rule()],
    )
    assert result.readiness == "READY_FOR_ORCHESTRATION"
    summary = result.study_summaries[0]
    assert summary.readiness == "READY"
    assert summary.required_total == 3
    assert summary.required_satisfied == 3
    assert summary.required_completeness == 1.0
    optional = next(
        item for item in result.checks
        if item.requirement_key == "equipment"
    )
    assert optional.state == "NOT_CHECKED"
    assert optional.blocking is False


def test_missing_required_data_is_explicit_and_blocking():
    result = data_sufficiency.evaluate(
        _intake(ready=False, studies=["PV_FEASIBILITY"]),
        [_rule()],
    )
    assert result.readiness == "NEEDS_INFORMATION"
    assert result.study_summaries[0].required_completeness == 0.0
    assert "DATA_REQUIRED:PV_FEASIBILITY:site" in result.blockers
    assert "DATA_REQUIRED:PV_FEASIBILITY:energy" in result.blockers
    assert "DATA_REQUIRED:PV_FEASIBILITY:requirements" in result.blockers


def test_unknown_intake_item_in_policy_fails_closed():
    broken = StudyRequirementSet(
        study_type="PV_FEASIBILITY",
        requirements=[
            StudyDataRequirement(
                requirement_key="mystery",
                intake_item_key="not-a-real-intake-item",
            )
        ],
    )
    with pytest.raises(ValueError, match="UNKNOWN_INTAKE_ITEM"):
        data_sufficiency.evaluate(
            _intake(studies=["PV_FEASIBILITY"]),
            [broken],
        )


def test_rule_order_does_not_change_assessment_identity():
    b = _rule()
    a = StudyRequirementSet(
        study_type=b.study_type,
        version=b.version,
        source_reference=b.source_reference,
        requirements=list(reversed(b.requirements)),
    )
    left = data_sufficiency.evaluate(
        _intake(studies=["PV_FEASIBILITY"]), [a]
    )
    right = data_sufficiency.evaluate(
        _intake(studies=["PV_FEASIBILITY"]), [b]
    )
    assert left.requirement_set_hash == right.requirement_set_hash
    assert left.assessment_id == right.assessment_id


def test_assessment_storage_is_idempotent(tmp_path):
    db = tmp_path / "data_sufficiency.sqlite3"
    result = data_sufficiency.evaluate(
        _intake(studies=["PV_FEASIBILITY"]), [_rule()]
    )
    saved = data_sufficiency_storage.save(db, result)
    replay = data_sufficiency_storage.save(db, result)
    assert saved == replay
    assert data_sufficiency_storage.get(db, result.assessment_id) == result


def test_schema_version_is_explicit(tmp_path):
    assert data_sufficiency_storage.initialize_store(
        tmp_path / "data_sufficiency.sqlite3"
    ) == {
        "state": "READY",
        "schema_version": "1.0",
        "migration_version": 1,
    }
