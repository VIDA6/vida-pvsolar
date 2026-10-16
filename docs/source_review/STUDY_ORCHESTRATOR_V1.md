# Study Orchestrator v1

Date: 2026-10-05

## Purpose

Study Orchestrator v1 is a lightweight Vida-native state machine between Data Sufficiency and
engineering study adapters.

It deliberately does not embed Prefect or Temporal.

References:
- Prefect commit 2338265f658845a9bef8ce7baf07519b89846dc8 — Apache-2.0
- Temporal commit aaa291ba3e4a2d2ed71db0fa6fda4554fb81512e — MIT

Both are architecture references only. No donor code or runtime dependency is copied into Vida.

Primary files:
- app/platform/study_orchestrator.py
- app/services/study_orchestrator.py
- app/services/study_orchestrator_storage.py
- app/sql/study_orchestrator.sql

Default local store:
- VIDA_STUDY_ORCHESTRATOR_DB_PATH
- data/study_orchestrator.sqlite3

## Entry gate

A plan is executable only when:
- Data Sufficiency state is READY_FOR_ORCHESTRATION;
- requested studies are explicit;
- each requested study has exactly one explicit StudyAdapterBinding.

A binding contains:
- study_type
- adapter_id
- adapter_version
- input_reference

No engine/adapter is selected from study type by hidden convention.

Extra bindings for unrequested studies fail closed.

Missing bindings block the plan.

## Run states

Study run:
- PLANNED
- RUNNING
- SUCCEEDED
- FAILED

Orchestration:
- BLOCKED
- PLANNED
- RUNNING
- PARTIAL
- SUCCEEDED
- FAILED

SUCCEEDED runs require a result_reference.

FAILED runs require an error_code.

Result and error references are mutually exclusive.

## Adapter execution

Runtime execution receives an explicit in-process adapter registry.

Vida does not:
- dynamically import a module from request data;
- execute a shell command from request data;
- discover an adapter automatically;
- infer an engine version;
- create an automatic retry policy.

Missing adapter:
- ADAPTER_NOT_REGISTERED

Unexpected adapter exception:
- ADAPTER_EXECUTION_ERROR

The internal exception text is not propagated into the orchestration result.

An adapter must return StudyExecutionOutcome.

## Retry

Retry is explicit.

retry_failed_study:
- accepts only FAILED run;
- re-plans the run;
- preserves attempt history;
- does not execute automatically.

The next explicit execute call increments the attempt counter.

## Multi-study state

If some runs are terminal and others remain planned/running:
- orchestration remains RUNNING.

All succeeded:
- SUCCEEDED.

All failed:
- FAILED.

Mix of succeeded and failed terminal runs:
- PARTIAL.

## Persistence

Orchestration snapshots are revisioned by:
- orchestration_id
- revision

Identical replay is idempotent.

Conflicting payload under the same revision fails with:
- STUDY_ORCHESTRATION_REVISION_CONFLICT

Later revisions preserve prior snapshots.

## Relationship to existing StudyRequest / StudyResult

The legacy StudyRequest/StudyResult contract in app/platform/foundations.py covers a bounded set of
specific engineering study domains.

Study Orchestrator is intentionally generic and reference-based. It does not widen or falsify the
legacy domain enum merely to accommodate new workflows.

Concrete adapters may translate canonical input references to the appropriate existing or future
study contract.

## Validation

Primary tests:
- tests/test_study_orchestrator.py
- tests/test_data_sufficiency.py
- tests/test_technical_intake.py

Focused result:
- 25 passed
- 0 failed

## Remaining boundaries

- public REST/MCP
- distributed durable workers
- queue/scheduler deployment
- automatic retries
- long-running job heartbeat/timeouts
- approval/review lifecycle
- Proposal/Quote handoff

These remain separate.
