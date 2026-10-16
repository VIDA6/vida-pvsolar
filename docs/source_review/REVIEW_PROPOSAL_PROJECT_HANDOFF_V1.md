# Review -> Proposal / Quote -> Project Handoff v1

Date: 2026-10-05

## Purpose

This bridge connects the completed Vida Study Orchestrator to existing professional-governance,
procurement and project-lifecycle concepts without duplicating them.

Primary files:
- app/platform/commercial_lifecycle.py
- app/services/commercial_lifecycle.py
- app/services/commercial_lifecycle_storage.py
- app/sql/commercial_lifecycle.sql
- app/platform/professional.py
- app/platform/foundations.py

Default local store:
- VIDA_COMMERCIAL_LIFECYCLE_DB_PATH
- data/commercial_lifecycle.sqlite3

## Engineering review gate

prepare_engineering_review combines:
- StudyOrchestration state
- existing professional.release_readiness(...)

READY_FOR_REVIEW requires:
- orchestration state = SUCCEEDED
- no professional release blockers

This does not mean approved, IFC, bankable, utility-approved or legally released.

Human decisions:
- APPROVED
- CHANGES_REQUIRED
- REJECTED

Every decision requires:
- reviewer_id
- decision evidence

No automatic approval exists.

## Proposal / quote bridge

A proposal draft can be created only after APPROVED engineering review.

Draft creation does not create a commercial value.

Issuance requires explicit caller-supplied:
- amount
- currency
- commercial source references
- issue evidence
- optional validity timestamp

The service does not:
- derive vendor prices
- infer markup
- infer FX
- infer tax
- calculate margin
- rank procurement quotes
- create legal contract terms

Existing ProcurementQuote remains the typed procurement reference contract.

## Proposal decision

Only an ISSUED proposal can be accepted/rejected.

Decision requires evidence.

Expired proposals cannot be accepted through this path.

## Project activation

Accepted proposal creates only a PENDING ProjectActivation record.

ACTIVE requires a second explicit acceptance-evidence gate.

Therefore:
simulation success -> review readiness -> human review -> explicit commercial proposal -> customer/commercial
acceptance -> project activation evidence

No step is silently skipped.

## Persistence

Review, Proposal and ProjectActivation records are stored as immutable revisions.

Same record/revision + same payload:
- idempotent replay

Same record/revision + changed payload:
- COMMERCIAL_LIFECYCLE_REVISION_CONFLICT

## Validation

Primary tests:
- tests/test_commercial_lifecycle.py
- tests/test_study_orchestrator.py
- tests/test_professional_maturity.py
- tests/test_lifecycle_records.py

Focused result:
- 58 passed
- 0 failed

## Remaining boundaries

- legal contract interpretation
- procurement ranking
- ERP/accounting integration
- invoice/payment lifecycle
- commissioning handoff linkage
- public REST/MCP
- record-level authorization

These remain separate.
