# Vida Business Workflow Integration Batch

Date: 2026-10-05
Device: DESKTOP-NG4L7BJ

## Status

COMPLETE

This batch extends the already-complete Phase 0–22 backend gap-closure snapshot with a Vida-native
business/project lifecycle from canonical integration intake through support readiness.

No push, merge, deploy, plugin publish, production DB mutation, secret rotation or destructive git
operation was performed.

## Workstation continuity

The copied Windows virtual environments referenced the previous desktop user profile.

Local pyvenv.cfg bindings were repaired to:
C:\Users\PAVILION PLUS\AppData\Local\Programs\Python\Python312\python.exe

Both environments report Python 3.12.10.

Dependency health:
- main: No broken requirements found
- pandapipes: No broken requirements found

This was workstation-local environment repair only. Source dependency truth did not change.

## Implemented workflow layers

### 1. CRM Core v1

Files:
- app/platform/crm.py
- app/services/crm_storage.py
- app/services/crm_service.py
- app/sql/crm.sql

Implemented:
- Customer
- Company
- Lead
- Opportunity
- ProjectReference
- FollowUp
- CRMActivity
- CRMTask
- CRMCustomField
- CRMOwnership
- SQLite persistence
- append-only audit hashes
- idempotent Integration Core -> CRM handoff

Identity safety:
- explicit external customer_id is preserved
- matching name/email/phone never triggers speculative cross-request merge

Reference:
- Corteza commit 3835dfc4ac8bd89381753f09042ad147a4502576
- Apache-2.0
- architecture reference only
- no donor runtime/code copied

### 2. Support / Ticket Core v1

Files:
- app/platform/support.py
- app/services/support_storage.py
- app/services/support_service.py
- app/sql/support.sql

Implemented:
- canonical CRM-linked Ticket
- conversation messages
- inbox metadata
- templates
- assignment/status workflow
- explicit-deadline SLA evaluation
- audit history

Safety:
- OUTBOUND means stored conversation direction only
- no email/chat/SMS delivery claim
- no SLA target inference

Reference:
- Chatwoot OSS commit 351c96a213d6015d69efc306ad86422aee41e176
- MIT OSS subset only; enterprise excluded
- architecture reference only

### 3. Technical Intake v1

Files:
- app/platform/technical_intake.py
- app/services/technical_intake.py
- app/services/technical_intake_storage.py
- app/sql/technical_intake.sql

Implemented:
- revisioned ProjectIntakeDraft -> TechnicalIntake handoff
- explicit site / energy-basis / requirements readiness
- source-reference preservation
- caller-only requested study selection
- immutable/idempotent revision storage

Raw site/load/bill payloads are not duplicated.

### 4. Data Sufficiency v1

Files:
- app/platform/data_sufficiency.py
- app/services/data_sufficiency.py
- app/services/data_sufficiency_storage.py
- app/sql/data_sufficiency.sql

Implemented:
- explicit StudyRequirementSet
- study-specific blocking/nonblocking checks
- SATISFIED / MISSING / NOT_CHECKED
- READY_FOR_ORCHESTRATION / NEEDS_INFORMATION / NOT_CHECKED / INVALID
- provenance-aware deterministic requirement-set hash

Vida does not infer study type or universal requirement matrices.

### 5. Study Orchestrator v1

Files:
- app/platform/study_orchestrator.py
- app/services/study_orchestrator.py
- app/services/study_orchestrator_storage.py
- app/sql/study_orchestrator.sql

Implemented:
- explicit StudyAdapterBinding
- BLOCKED / PLANNED / RUNNING / PARTIAL / SUCCEEDED / FAILED
- sanitized adapter failures
- explicit manual retry only
- revision increment on execution/retry transition
- revisioned snapshots

No dynamic adapter import, shell execution from request data, automatic engine choice or retry policy.

References:
- Prefect 2338265f658845a9bef8ce7baf07519b89846dc8 — Apache-2.0
- Temporal aaa291ba3e4a2d2ed71db0fa6fda4554fb81512e — MIT
- architecture reference only
- no runtime dependencies added

### 6. Review -> Proposal / Quote -> Project Handoff v1

Files:
- app/platform/commercial_lifecycle.py
- app/services/commercial_lifecycle.py
- app/services/commercial_lifecycle_storage.py
- app/sql/commercial_lifecycle.sql

Implemented:
- SUCCEEDED orchestration + professional release-readiness gate
- evidence-backed human review decisions
- proposal draft/issue/accept/reject
- explicit amount/currency/commercial source/evidence requirements
- expiry gate
- accepted-proposal -> pending project activation
- separate evidence gate -> ACTIVE project

No price, markup, FX, tax, margin, approval or legal contract term is inferred.

### 7. Project -> Commissioning -> Support Handoff v1

Files:
- app/platform/project_delivery.py
- app/services/project_delivery.py
- app/services/project_delivery_storage.py
- app/sql/project_delivery.sql

Implemented:
- explicit caller-supplied CommissioningPolicy
- acceptable PASS/WARNING states per check
- evidence-required checks
- deterministic policy hash
- READY_FOR_HANDOVER gate
- accepted/evidenced existing HandoverRecord -> READY_FOR_SUPPORT

No field commissioning is executed.
No commissioning criterion is invented.
No support ticket is auto-created.

The existing physical/contractual procurement_commissioning capability remains FOUNDATION_ONLY.

## End-to-end validation

Test:
- tests/test_business_flow_end_to_end.py

Validated chain:

IncomingRequest
-> CRM
-> ProjectIntakeDraft
-> Technical Intake
-> Data Sufficiency
-> Study Orchestrator
-> Engineering Review
-> Commercial Proposal
-> Proposal Acceptance
-> Project Activation
-> Commissioning Gate
-> Accepted Handover
-> Support-ready project
-> explicitly created Support Ticket

Identity continuity is checked across project/intake/assessment/orchestration/review/proposal/activation
and support subject references.

## Idempotency hardening

New deterministic workflow stores use semantic hashes.

Top-level execution timestamps do not create false conflicts for deterministic replay IDs.

Behavior:
- same semantic content + changed execution timestamp -> existing persisted record returned
- same revision/ID + changed semantic content -> conflict
- first persisted timestamp is retained

Study Orchestrator now increments revision for execution and explicit retry transitions.

## Validation record

Focused milestones:
- CRM + Integration: 20 passed / 0 failed / 1 warning
- CRM registry sync: 31 passed / 0 failed / 1 warning
- Support + CRM: 14 passed / 0 failed
- combined Support registry sync: 38 passed / 0 failed / 1 warning
- Technical Intake focused: 21 passed / 0 failed
- Technical Intake registry sync: 32 passed / 0 failed / 1 warning
- Data Sufficiency focused: 29 passed / 0 failed
- Data Sufficiency registry sync: 40 passed / 0 failed / 1 warning
- Study Orchestrator focused: 25 passed / 0 failed
- Study Orchestrator registry sync: 36 passed / 0 failed / 1 warning
- Review/Proposal/Project focused: 58 passed / 0 failed
- Review/Proposal registry sync: 69 passed / 0 failed / 1 warning
- Project/Commissioning/Support focused: 29 passed / 0 failed
- Project-delivery registry sync: 40 passed / 0 failed / 1 warning
- new-flow/end-to-end consolidated: 56 passed / 0 failed

## Official full regression — current snapshot

**1225 passed / 0 failed / 18 warnings / 322.71s**

Dependency health before full suite:
- main pip check: healthy
- pandapipes pip check: healthy

Previous official full baseline:
- 1161 passed / 0 failed / 18 warnings / 412.36s

The 1161 baseline remains historical for the pre-business-workflow snapshot.
The current official baseline is 1225.

Known warnings remain:
- 1 Starlette TestClient / anyio BlockingPortal deprecation
- 17 oemof.solph FutureWarnings about max / maximum

## Current registry

- domain features: 178
- IMPLEMENTED: 126
- FOUNDATION_ONLY: 38
- HOST_REQUIRED: 3
- EXTERNAL_CREDENTIAL_REQUIRED: 2
- NOT_IMPLEMENTED: 9
- numbered items: 317
- Master Engineering items: 145
- Professional Maturity items: 256
- MCP tools: 64
- MCP policies: 64
- missing MCP policies: []
- extra MCP policies: []

## Public-surface boundary

No new public CRM/Support/Technical-Intake/Data-Sufficiency/Orchestrator/Commercial/Delivery REST or
MCP mutation surface was added in this batch.

This keeps the new lifecycle backend-only until a separate authorization/API design pass.

## Next technical backlog

Next controlled technical target:
WNTR water/hydraulic adapter audit and implementation foundation.

Other future boundaries remain:
- TEASER building runtime integration
- FLORIS wind runtime integration
- dynamic-grid external engine boundary
- concrete OCR provider/runtime
- concrete geocoder
- integrated automatic 3D layout/shading optimization
- automatic datasheet source discovery/ingestion
- deeper multi-period planning
- scalable sequential/probabilistic adequacy
