from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.platform.data_sufficiency import DataSufficiencyAssessment, StudySufficiencySummary
from app.platform.study_orchestrator import StudyAdapterBinding, StudyExecutionOutcome
from app.services import study_orchestrator, study_orchestrator_storage


NOW = datetime(2026, 10, 5, 13, 0, tzinfo=timezone.utc)


def _assessment(*, readiness="READY_FOR_ORCHESTRATION", studies=None):
    requested = list(studies or ["PV_FEASIBILITY"])
    return DataSufficiencyAssessment(
        assessment_id="data-sufficiency.1",
        intake_id="tech-intake.1",
        intake_revision=1,
        requirement_set_hash="a" * 64,
        requested_studies=requested,
        study_summaries=[
            StudySufficiencySummary(
                study_type=study,
                readiness="READY",
                required_total=1,
                required_satisfied=1,
                required_completeness=1.0,
            )
            for study in requested
        ],
        checks=[],
        blockers=[] if readiness == "READY_FOR_ORCHESTRATION" else ["DATA_REQUIRED:x:y"],
        readiness=readiness,
        created_at=NOW,
    )


def _binding(study="PV_FEASIBILITY", adapter="pv.screening"):
    return StudyAdapterBinding(
        study_type=study,
        adapter_id=adapter,
        adapter_version="1",
        input_reference=f"StudyInput:{study}:v1",
    )


def test_plan_requires_ready_data_sufficiency():
    blocked = study_orchestrator.plan(
        project_id="project.1",
        assessment=_assessment(readiness="NEEDS_INFORMATION"),
        bindings=[_binding()],
        now=NOW,
    )
    assert blocked.state == "BLOCKED"
    assert blocked.blockers == ["DATA_SUFFICIENCY_NEEDS_INFORMATION"]


def test_plan_requires_explicit_binding_for_every_requested_study():
    result = study_orchestrator.plan(
        project_id="project.1",
        assessment=_assessment(studies=["PV_FEASIBILITY", "BESS_SCREENING"]),
        bindings=[_binding()],
        now=NOW,
    )
    assert result.state == "BLOCKED"
    assert result.blockers == ["ADAPTER_BINDING_REQUIRED:BESS_SCREENING"]
    assert [run.study_type for run in result.runs] == ["PV_FEASIBILITY"]


def test_plan_rejects_unrequested_binding():
    with pytest.raises(ValueError, match="UNREQUESTED_ADAPTER_BINDING"):
        study_orchestrator.plan(
            project_id="project.1",
            assessment=_assessment(),
            bindings=[_binding(), _binding("BESS_SCREENING", "bess.screening")],
            now=NOW,
        )


def test_explicit_adapter_success_produces_result_reference():
    planned = study_orchestrator.plan(
        project_id="project.1",
        assessment=_assessment(),
        bindings=[_binding()],
        now=NOW,
    )

    def adapter(input_reference: str):
        assert input_reference == "StudyInput:PV_FEASIBILITY:v1"
        return StudyExecutionOutcome(
            state="SUCCEEDED",
            result_reference="StudyResult:pv-feasibility:1",
        )

    finished = study_orchestrator.execute_study(
        planned,
        "PV_FEASIBILITY",
        {"pv.screening": adapter},
        now=NOW,
    )
    assert finished.state == "SUCCEEDED"
    run = finished.runs[0]
    assert run.attempt == 1
    assert run.result_reference == "StudyResult:pv-feasibility:1"
    assert run.error_code is None


def test_missing_or_throwing_adapter_fails_closed():
    planned = study_orchestrator.plan(
        project_id="project.1",
        assessment=_assessment(),
        bindings=[_binding()],
        now=NOW,
    )
    missing = study_orchestrator.execute_study(
        planned,
        "PV_FEASIBILITY",
        {},
        now=NOW,
    )
    assert missing.state == "FAILED"
    assert missing.runs[0].error_code == "ADAPTER_NOT_REGISTERED"

    planned_again = study_orchestrator.plan(
        project_id="project.2",
        assessment=_assessment(),
        bindings=[_binding()],
        now=NOW,
    )

    def broken(_):
        raise RuntimeError("internal detail must not leak")

    failed = study_orchestrator.execute_study(
        planned_again,
        "PV_FEASIBILITY",
        {"pv.screening": broken},
        now=NOW,
    )
    assert failed.state == "FAILED"
    assert failed.runs[0].error_code == "ADAPTER_EXECUTION_ERROR"


def test_mixed_terminal_results_become_partial():
    planned = study_orchestrator.plan(
        project_id="project.1",
        assessment=_assessment(studies=["PV_FEASIBILITY", "BESS_SCREENING"]),
        bindings=[
            _binding(),
            _binding("BESS_SCREENING", "bess.screening"),
        ],
        now=NOW,
    )

    success = lambda _: StudyExecutionOutcome(
        state="SUCCEEDED", result_reference="result:pv"
    )
    fail = lambda _: StudyExecutionOutcome(
        state="FAILED", error_code="INPUT_REJECTED"
    )
    after_first = study_orchestrator.execute_study(
        planned, "PV_FEASIBILITY", {"pv.screening": success}, now=NOW
    )
    assert after_first.state == "RUNNING"
    final = study_orchestrator.execute_study(
        after_first,
        "BESS_SCREENING",
        {"bess.screening": fail},
        now=NOW,
    )
    assert final.state == "PARTIAL"


def test_retry_is_explicit_and_does_not_auto_execute():
    planned = study_orchestrator.plan(
        project_id="project.1",
        assessment=_assessment(),
        bindings=[_binding()],
        now=NOW,
    )
    failed = study_orchestrator.execute_study(
        planned, "PV_FEASIBILITY", {}, now=NOW
    )
    retried = study_orchestrator.retry_failed_study(
        failed, "PV_FEASIBILITY", now=NOW
    )
    assert retried.state == "PLANNED"
    assert retried.runs[0].state == "PLANNED"
    assert retried.runs[0].attempt == 1


def test_revision_storage_preserves_snapshots(tmp_path):
    db = tmp_path / "orchestrator.sqlite3"
    first = study_orchestrator.plan(
        project_id="project.1",
        assessment=_assessment(),
        bindings=[_binding()],
        revision=1,
        now=NOW,
    )
    study_orchestrator_storage.save_revision(db, first)
    assert study_orchestrator_storage.save_revision(db, first) == first

    second = first.model_copy(
        update={"revision": 2, "updated_at": datetime(2026, 10, 5, 14, 0, tzinfo=timezone.utc)}
    )
    study_orchestrator_storage.save_revision(db, second)
    assert [item.revision for item in study_orchestrator_storage.list_revisions(
        db, first.orchestration_id
    )] == [1, 2]
    assert study_orchestrator_storage.get_latest(db, first.orchestration_id).revision == 2


def test_same_revision_timestamp_replay_is_idempotent_but_semantic_change_conflicts(tmp_path):
    db = tmp_path / "orchestrator.sqlite3"
    first = study_orchestrator.plan(
        project_id="project.1",
        assessment=_assessment(),
        bindings=[_binding()],
        now=NOW,
    )
    stored = study_orchestrator_storage.save_revision(db, first)

    timestamp_only = first.model_copy(
        update={"updated_at": datetime(2026, 10, 5, 15, 0, tzinfo=timezone.utc)}
    )
    replay = study_orchestrator_storage.save_revision(db, timestamp_only)
    assert replay == stored
    assert replay.updated_at == first.updated_at

    changed_run = first.runs[0].model_copy(
        update={"input_reference": "StudyInput:PV_FEASIBILITY:changed"}
    )
    semantic_change = first.model_copy(update={"runs": [changed_run]})
    with pytest.raises(ValueError, match="STUDY_ORCHESTRATION_REVISION_CONFLICT"):
        study_orchestrator_storage.save_revision(db, semantic_change)


def test_schema_version_is_explicit(tmp_path):
    assert study_orchestrator_storage.initialize_store(
        tmp_path / "orchestrator.sqlite3"
    ) == {
        "state": "READY",
        "schema_version": "1.0",
        "migration_version": 1,
    }
