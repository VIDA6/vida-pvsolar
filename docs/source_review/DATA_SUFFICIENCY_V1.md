# Data Sufficiency v1

Date: 2026-10-05

## Purpose

Data Sufficiency evaluates whether an already revisioned Technical Intake contains the explicitly
required data for explicitly requested studies.

It does not infer:
- study type;
- universal requirement matrices;
- engineering defaults;
- missing data values.

Primary files:
- app/platform/data_sufficiency.py
- app/services/data_sufficiency.py
- app/services/data_sufficiency_storage.py
- app/sql/data_sufficiency.sql
- app/platform/technical_intake.py

Default local store:
- VIDA_DATA_SUFFICIENCY_DB_PATH
- data/data_sufficiency.sqlite3

## Study requirement sets

Every StudyRequirementSet is caller/orchestrator supplied and versioned by content/provenance.

A requirement contains:
- requirement key;
- Technical Intake item key;
- blocking/nonblocking flag;
- optional description.

Requirement-set identity includes provenance. Reordering requirements does not change the normalized
requirement-set hash, but changing source/version/provenance does.

Duplicate requirement keys fail closed.

## Evaluation rules

No requested studies:
- assessment readiness = NOT_CHECKED
- blocker = STUDY_SELECTION_REQUIRED

Requested study with no requirement set:
- study readiness = NOT_CHECKED
- global readiness = NOT_CHECKED
- blocker = STUDY_REQUIREMENTS_NOT_DEFINED:<study>

Unknown referenced Technical Intake item:
- fail closed with UNKNOWN_INTAKE_ITEM:<item>

Blocking requirement:
- intake item PROVIDED -> SATISFIED
- otherwise -> MISSING
- missing blocking requirement emits DATA_REQUIRED:<study>:<requirement>

Nonblocking requirement:
- PROVIDED -> SATISFIED
- otherwise -> NOT_CHECKED
- does not block orchestration

## Readiness

Global states:
- READY_FOR_ORCHESTRATION
- NEEDS_INFORMATION
- NOT_CHECKED
- INVALID

READY_FOR_ORCHESTRATION requires:
- valid Technical Intake;
- explicit requested studies;
- explicit requirement sets for all requested studies;
- every blocking requirement satisfied.

The per-study required completeness ratio is only a ratio over caller-declared blocking requirements.
It is not a universal engineering-quality score.

## Determinism

The requirement-set hash normalizes:
- study ordering;
- requirement ordering;
- full typed rule payload including source/version metadata.

Assessment ID depends on:
- intake ID;
- intake revision;
- normalized requirement-set hash;
- requested study set.

No raw site/load/bill payload is copied into the assessment.

## Persistence

Assessments are immutable/idempotent by assessment_id.

Identical replay returns the stored assessment.

Conflicting content under the same deterministic assessment ID fails closed.

## Validation

Primary tests:
- tests/test_data_sufficiency.py
- tests/test_technical_intake.py
- tests/test_crm_core.py
- tests/test_support_core.py

Focused result:
- 29 passed
- 0 failed

One test-fixture issue was corrected during validation: a requirement-order invariance test originally
changed source_reference at the same time as requirement order. Provenance remains intentionally part
of the hash; the test now changes ordering only.

## Remaining boundaries

- Study Orchestrator
- study execution adapter registry
- retry/state-machine orchestration
- review/approval workflow
- public REST/MCP
- universal study requirement policy

These remain separate and must not be inferred from Data Sufficiency v1.
