"""Vida-native lightweight Study Orchestrator.

Adapter selection is explicit. This module never dynamically imports an adapter,
never shells out from request data, and never invents retry policy.
"""
from __future__ import annotations

import hashlib
from collections.abc import Callable, Mapping
from datetime import datetime, timezone

from ..platform.data_sufficiency import DataSufficiencyAssessment
from ..platform.study_orchestrator import (
    StudyAdapterBinding,
    StudyExecutionOutcome,
    StudyOrchestration,
    StudyRun,
)


StudyAdapterCallable = Callable[[str], StudyExecutionOutcome]


def _stable_id(prefix: str, *parts: str) -> str:
    raw = "|".join(parts).encode("utf-8")
    return f"{prefix}.{hashlib.sha256(raw).hexdigest()[:24]}"


def _overall_state(runs: list[StudyRun]) -> str:
    states = {run.state for run in runs}
    if not runs:
        return "BLOCKED"
    if states == {"PLANNED"}:
        return "PLANNED"
    if "RUNNING" in states or "PLANNED" in states:
        return "RUNNING"
    if states == {"SUCCEEDED"}:
        return "SUCCEEDED"
    if states == {"FAILED"}:
        return "FAILED"
    if states == {"SUCCEEDED", "FAILED"}:
        return "PARTIAL"
    raise ValueError("INVALID_ORCHESTRATION_RUN_STATE")


def plan(
    *,
    project_id: str,
    assessment: DataSufficiencyAssessment,
    bindings: list[StudyAdapterBinding],
    revision: int = 1,
    now: datetime | None = None,
) -> StudyOrchestration:
    timestamp = now or datetime.now(timezone.utc)
    orchestration_id = _stable_id(
        "orchestration",
        project_id,
        assessment.intake_id,
        str(assessment.intake_revision),
        assessment.assessment_id,
    )
    blockers: list[str] = []

    if assessment.readiness != "READY_FOR_ORCHESTRATION":
        blockers.append(f"DATA_SUFFICIENCY_{assessment.readiness}")

    requested = list(assessment.requested_studies)
    binding_by_study: dict[str, StudyAdapterBinding] = {}
    for binding in bindings:
        if binding.study_type in binding_by_study:
            raise ValueError(f"DUPLICATE_ADAPTER_BINDING:{binding.study_type}")
        binding_by_study[binding.study_type] = binding

    requested_set = set(requested)
    extras = sorted(set(binding_by_study) - requested_set)
    if extras:
        raise ValueError("UNREQUESTED_ADAPTER_BINDING:" + ",".join(extras))

    for study_type in requested:
        if study_type not in binding_by_study:
            blockers.append(f"ADAPTER_BINDING_REQUIRED:{study_type}")

    runs = [
        StudyRun(
            run_id=_stable_id(
                "study-run",
                orchestration_id,
                study_type,
                binding_by_study[study_type].adapter_id,
                binding_by_study[study_type].adapter_version,
            ),
            study_type=study_type,
            adapter_id=binding_by_study[study_type].adapter_id,
            adapter_version=binding_by_study[study_type].adapter_version,
            input_reference=binding_by_study[study_type].input_reference,
            state="PLANNED",
        )
        for study_type in requested
        if study_type in binding_by_study
    ]

    if not requested:
        blockers.append("NO_REQUESTED_STUDIES")

    blockers = list(dict.fromkeys(blockers))
    return StudyOrchestration(
        orchestration_id=orchestration_id,
        project_id=project_id,
        intake_id=assessment.intake_id,
        assessment_id=assessment.assessment_id,
        revision=revision,
        state="BLOCKED" if blockers else "PLANNED",
        blockers=blockers,
        runs=runs,
        created_at=timestamp,
        updated_at=timestamp,
    )


def execute_study(
    orchestration: StudyOrchestration,
    study_type: str,
    adapters: Mapping[str, StudyAdapterCallable],
    *,
    now: datetime | None = None,
) -> StudyOrchestration:
    if orchestration.state == "BLOCKED":
        raise ValueError("BLOCKED_ORCHESTRATION_CANNOT_EXECUTE")

    timestamp = now or datetime.now(timezone.utc)
    target_index = next(
        (i for i, run in enumerate(orchestration.runs) if run.study_type == study_type),
        None,
    )
    if target_index is None:
        raise ValueError("STUDY_RUN_NOT_FOUND")

    target = orchestration.runs[target_index]
    if target.state != "PLANNED":
        raise ValueError("STUDY_RUN_NOT_PLANNED")

    adapter = adapters.get(target.adapter_id)
    if adapter is None:
        outcome = StudyExecutionOutcome(
            state="FAILED",
            error_code="ADAPTER_NOT_REGISTERED",
        )
    else:
        try:
            outcome = adapter(target.input_reference)
            if not isinstance(outcome, StudyExecutionOutcome):
                raise TypeError("Adapter must return StudyExecutionOutcome")
        except Exception:
            outcome = StudyExecutionOutcome(
                state="FAILED",
                error_code="ADAPTER_EXECUTION_ERROR",
            )

    running = target.model_copy(
        update={
            "state": "RUNNING",
            "attempt": target.attempt + 1,
            "started_at": timestamp,
        }
    )
    completed_at = datetime.now(timezone.utc)
    if outcome.state == "SUCCEEDED":
        finished = running.model_copy(
            update={
                "state": "SUCCEEDED",
                "result_reference": outcome.result_reference,
                "completed_at": completed_at,
            }
        )
    else:
        finished = running.model_copy(
            update={
                "state": "FAILED",
                "error_code": outcome.error_code,
                "completed_at": completed_at,
            }
        )

    runs = list(orchestration.runs)
    runs[target_index] = finished
    return orchestration.model_copy(
        update={
            "revision": orchestration.revision + 1,
            "runs": runs,
            "state": _overall_state(runs),
            "updated_at": completed_at,
        }
    )


def retry_failed_study(
    orchestration: StudyOrchestration,
    study_type: str,
    *,
    now: datetime | None = None,
) -> StudyOrchestration:
    """Explicitly re-plan one failed run. This function does not auto-execute it."""
    timestamp = now or datetime.now(timezone.utc)
    target_index = next(
        (i for i, run in enumerate(orchestration.runs) if run.study_type == study_type),
        None,
    )
    if target_index is None:
        raise ValueError("STUDY_RUN_NOT_FOUND")
    target = orchestration.runs[target_index]
    if target.state != "FAILED":
        raise ValueError("ONLY_FAILED_RUN_CAN_BE_RETRIED")

    replanned = target.model_copy(
        update={
            "state": "PLANNED",
            "result_reference": None,
            "error_code": None,
            "started_at": None,
            "completed_at": None,
        }
    )
    # Preserve attempt count as retry history. The next explicit execution increments it.
    runs = list(orchestration.runs)
    runs[target_index] = replanned
    return orchestration.model_copy(
        update={
            "revision": orchestration.revision + 1,
            "runs": runs,
            "state": _overall_state(runs),
            "updated_at": timestamp,
        }
    )
