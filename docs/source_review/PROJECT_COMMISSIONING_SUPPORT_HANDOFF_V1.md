# Project -> Commissioning -> Support Handoff v1

Date: 2026-10-05

## Purpose

This bridge closes the typed business/project flow from evidence-gated ProjectActivation to an
explicit commissioning gate, accepted handover and support-ready project reference.

It reuses:
- ProjectActivation from the commercial lifecycle bridge
- CommissioningCheck from existing foundations
- HandoverRecord from lifecycle records
- PROJECT subject linkage from Support Core

It does not replace physical commissioning or field acceptance.

Primary files:
- app/platform/project_delivery.py
- app/services/project_delivery.py
- app/services/project_delivery_storage.py
- app/sql/project_delivery.sql
- app/platform/foundations.py
- app/platform/lifecycle_records.py
- app/platform/support.py

Default local store:
- VIDA_PROJECT_DELIVERY_DB_PATH
- data/project_delivery.sqlite3

## Commissioning policy

Every CommissioningPolicy is explicit and caller/project supplied.

Each requirement declares:
- check_id
- acceptable_statuses: PASS and/or WARNING
- whether evidence is required

Vida does not infer whether WARNING is acceptable.

Vida does not infer which checks are mandatory.

Policy source_reference is required.

Requirement order is normalized for deterministic policy hashing.

## Commissioning gate

Input:
- ProjectActivation
- explicit CommissioningCheck records
- explicit CommissioningPolicy

Blockers include:
- PROJECT_NOT_ACTIVE
- COMMISSIONING_CHECK_MISSING:<id>
- COMMISSIONING_STATUS_UNACCEPTABLE:<id>:<status>
- COMMISSIONING_EVIDENCE_REQUIRED:<id>

Duplicate supplied check IDs fail closed.

READY_FOR_HANDOVER means only that the supplied checks satisfy the supplied policy.

It is not field certification, utility acceptance or legal commissioning approval.

## Handover gate

Support handoff requires:
- ACTIVE ProjectActivation
- matching READY_FOR_HANDOVER assessment
- accepted HandoverRecord
- handover acceptance evidence

The existing HandoverRecord already rejects accepted handover with open critical punch items and
requires acceptance evidence.

## Support handoff

The output is SupportHandoffRecord:
- project ID
- project activation reference
- commissioning assessment reference
- handover reference
- support subject = PROJECT

The bridge does not auto-create:
- support ticket
- message
- SLA
- inbox routing
- notification

A human/system caller may explicitly open a support ticket against the project using Support Core.

## Persistence

Commissioning assessments and support handoffs are immutable/idempotent by deterministic IDs.

Conflicting content under the same ID fails closed.

## Validation

Primary tests:
- tests/test_project_delivery.py
- tests/test_commercial_lifecycle.py
- tests/test_lifecycle_records.py
- tests/test_support_core.py

Focused result:
- 29 passed
- 0 failed

## Maturity boundary

The existing procurement_commissioning capability remains FOUNDATION_ONLY for physical/contractual
commissioning functionality.

This new capability is IMPLEMENTED only as an evidence/workflow handoff.

No field measurement, commissioning procedure execution, contractual acceptance or external approval
is fabricated.
