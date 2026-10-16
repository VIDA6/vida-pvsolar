"""Vida-native Study Orchestrator state contracts.

Prefect and Temporal are architecture references only. Vida owns this lightweight
state machine and does not require either runtime.
"""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field, model_validator

from .models import Identifier, Model


class StudyAdapterBinding(Model):
    study_type: str = Field(
        min_length=1, max_length=128, pattern=r"^[A-Za-z][A-Za-z0-9_.-]*$"
    )
    adapter_id: str = Field(
        min_length=1, max_length=128, pattern=r"^[A-Za-z][A-Za-z0-9_.-]*$"
    )
    adapter_version: str = Field(min_length=1, max_length=64)
    input_reference: str = Field(min_length=1, max_length=1024)


class StudyExecutionOutcome(Model):
    state: Literal["SUCCEEDED", "FAILED"]
    result_reference: str | None = Field(default=None, max_length=2048)
    error_code: str | None = Field(
        default=None, max_length=128, pattern=r"^[A-Z][A-Z0-9_.:-]*$"
    )

    @model_validator(mode="after")
    def consistent(self):
        if self.state == "SUCCEEDED":
            if not self.result_reference or self.error_code is not None:
                raise ValueError("SUCCEEDED_OUTCOME_REQUIRES_RESULT_REFERENCE")
        if self.state == "FAILED":
            if not self.error_code or self.result_reference is not None:
                raise ValueError("FAILED_OUTCOME_REQUIRES_ERROR_CODE")
        return self


class StudyRun(Model):
    run_id: Identifier
    study_type: str
    adapter_id: str
    adapter_version: str
    input_reference: str
    state: Literal["PLANNED", "RUNNING", "SUCCEEDED", "FAILED"]
    attempt: int = Field(default=0, ge=0, le=100, strict=True)
    result_reference: str | None = Field(default=None, max_length=2048)
    error_code: str | None = Field(
        default=None, max_length=128, pattern=r"^[A-Z][A-Z0-9_.:-]*$"
    )
    started_at: datetime | None = None
    completed_at: datetime | None = None

    @model_validator(mode="after")
    def terminal_consistency(self):
        if self.state == "PLANNED":
            # attempt counts completed/started prior attempts. A manually
            # re-planned failed run may therefore be PLANNED with attempt > 0.
            if self.started_at is not None or self.completed_at is not None:
                raise ValueError("PLANNED_RUN_CANNOT_HAVE_EXECUTION_TIMESTAMPS")
            if self.result_reference is not None or self.error_code is not None:
                raise ValueError("PLANNED_RUN_CANNOT_HAVE_RESULT_OR_ERROR")
        elif self.state == "RUNNING":
            if self.attempt < 1 or self.started_at is None or self.completed_at is not None:
                raise ValueError("RUNNING_RUN_REQUIRES_STARTED_ATTEMPT")
            if self.result_reference is not None or self.error_code is not None:
                raise ValueError("RUNNING_RUN_CANNOT_HAVE_RESULT_OR_ERROR")
        elif self.state == "SUCCEEDED":
            if self.attempt < 1 or self.started_at is None or self.completed_at is None:
                raise ValueError("SUCCEEDED_RUN_REQUIRES_TIMESTAMPS")
            if not self.result_reference or self.error_code is not None:
                raise ValueError("SUCCEEDED_RUN_REQUIRES_RESULT_REFERENCE")
        elif self.state == "FAILED":
            if self.attempt < 1 or self.started_at is None or self.completed_at is None:
                raise ValueError("FAILED_RUN_REQUIRES_TIMESTAMPS")
            if not self.error_code or self.result_reference is not None:
                raise ValueError("FAILED_RUN_REQUIRES_ERROR_CODE")
        return self


class StudyOrchestration(Model):
    orchestration_id: Identifier
    project_id: Identifier
    intake_id: Identifier
    assessment_id: Identifier
    revision: int = Field(ge=1, strict=True)
    state: Literal[
        "BLOCKED", "PLANNED", "RUNNING", "PARTIAL", "SUCCEEDED", "FAILED"
    ]
    blockers: list[str] = Field(default_factory=list, max_length=200)
    runs: list[StudyRun] = Field(default_factory=list, max_length=100)
    created_at: datetime
    updated_at: datetime

    @model_validator(mode="after")
    def consistent(self):
        ids = [run.run_id for run in self.runs]
        studies = [run.study_type for run in self.runs]
        if len(ids) != len(set(ids)):
            raise ValueError("DUPLICATE_STUDY_RUN_ID")
        if len(studies) != len(set(studies)):
            raise ValueError("DUPLICATE_STUDY_RUN_TYPE")
        if self.state == "BLOCKED":
            if not self.blockers:
                raise ValueError("BLOCKED_ORCHESTRATION_REQUIRES_BLOCKER")
            if any(run.state != "PLANNED" for run in self.runs):
                raise ValueError("BLOCKED_ORCHESTRATION_CANNOT_HAVE_EXECUTED_RUNS")
        elif self.blockers:
            raise ValueError("NONBLOCKED_ORCHESTRATION_CANNOT_HAVE_BLOCKERS")
        if self.state == "PLANNED" and any(run.state != "PLANNED" for run in self.runs):
            raise ValueError("PLANNED_ORCHESTRATION_REQUIRES_PLANNED_RUNS")
        if self.state == "SUCCEEDED" and (
            not self.runs or any(run.state != "SUCCEEDED" for run in self.runs)
        ):
            raise ValueError("SUCCEEDED_ORCHESTRATION_REQUIRES_ALL_SUCCEEDED")
        if self.state == "FAILED" and (
            not self.runs or any(run.state != "FAILED" for run in self.runs)
        ):
            raise ValueError("FAILED_ORCHESTRATION_REQUIRES_ALL_FAILED")
        if self.state == "PARTIAL":
            states = {run.state for run in self.runs}
            if not ({"SUCCEEDED", "FAILED"} <= states):
                raise ValueError("PARTIAL_ORCHESTRATION_REQUIRES_SUCCESS_AND_FAILURE")
        return self
