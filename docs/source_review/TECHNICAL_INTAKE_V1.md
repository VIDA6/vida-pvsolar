# Technical Intake v1

Date: 2026-10-05

## Purpose

Technical Intake is the Vida-native handoff between persisted Integration/CRM truth and downstream
Data Sufficiency / Study Orchestration.

It does not create a second load/site/project schema.

Primary files:
- app/platform/technical_intake.py
- app/services/technical_intake.py
- app/services/technical_intake_storage.py
- app/sql/technical_intake.sql
- app/platform/integrations.py

Default local store:
- VIDA_TECHNICAL_INTAKE_DB_PATH
- data/technical_intake.sqlite3

## Source of truth

Input is the canonical ProjectIntakeDraft.

Technical Intake stores references and readiness metadata rather than copying:
- raw site geometry;
- load arrays;
- bill payloads;
- equipment catalog objects.

Source references include the originating IntegrationRequest and ProjectIntakeDraft revision.

## Required intake checks

v1 evaluates three generic required dimensions:

1. site location
2. energy basis
3. requirements

Site is provided only when the draft contains explicit coordinates, geometry, address or
province+city evidence.

Energy basis is provided only when the draft contains loads, bill data, or an explicit supported
energy/capacity basis in requirements.

Requirements are provided only when the requirements object is non-empty.

Missing items retain explicit blockers:
- SITE_LOCATION_REQUIRED
- LOADS_OR_BILL_REQUIRED
- REQUIREMENTS_MISSING

## Study selection

requested_studies is caller supplied.

Technical Intake never infers:
- PV feasibility;
- BESS screening;
- finance study;
- grid study;
- any other engineering study.

If no study is selected, the intake may still be READY_FOR_TRIAGE when the generic technical intake
is complete. Study selection belongs to downstream triage/orchestration.

## Readiness states

- NEEDS_INFORMATION
- READY_FOR_TRIAGE
- INVALID

READY_FOR_TRIAGE requires:
- canonical draft READY_FOR_ENGINEERING;
- no blocking intake deficiencies.

Required completeness is calculated only from the three generic required dimensions and is not a
universal engineering-quality score.

## Revisions

Technical Intake storage is revisioned.

Primary key:
- intake_id
- revision

Rules:
- identical replay of an existing revision is idempotent;
- same intake_id+revision with different content fails with TECHNICAL_INTAKE_REVISION_CONFLICT;
- later revisions preserve prior revision history;
- latest revision is queryable without overwriting earlier payloads.

## CRM linkage

An explicit crm_lead_id may be attached.

No customer/lead lookup or identity inference is performed by Technical Intake.

## Validation

Primary tests:
- tests/test_technical_intake.py
- tests/test_crm_core.py
- tests/test_support_core.py

Focused result:
- 21 passed
- 0 failed

## Remaining boundaries

- Data Sufficiency rules by study type
- Study Orchestrator
- approval/review workflow
- public REST/MCP
- notification/task automation
- study-type inference

These are deliberately not promoted by Technical Intake v1.
