# Vida-native CRM Core v1

Date: 2026-10-05

## Source/reference decision

Corteza is used only as an architecture reference.

Curated source:
- upstream: https://github.com/cortezaproject/corteza.git
- commit: 3835dfc4ac8bd89381753f09042ad147a4502576
- branch: 2024.9.x
- license: Apache-2.0
- Vida role: CRM_CORE_REFERENCE / WORKFLOW_REFERENCE
- runtime integration: NONE
- code copied into Vida: NO

Vida owns the CRM domain contracts, storage and service implementation.

## Runtime

Primary files:
- app/platform/crm.py
- app/services/crm_storage.py
- app/services/crm_service.py
- app/sql/crm.sql
- app/config.py

Default local store:
- VIDA_CRM_DB_PATH
- data/crm.sqlite3

The store uses the shared Vida SQLite connector/persistence policy.

## Implemented records

CRM Core v1 supports typed persistence for:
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

Ticket remains a typed support foundation only. Ticket/support runtime belongs to the later
Chatwoot-inspired support batch.

## Integration Core handoff

CRM Core accepts an existing canonical IncomingRequest.

The handoff:
- preserves source;
- preserves source_request_id;
- preserves correlation_id;
- preserves integration request ID;
- preserves explicit site/project IDs;
- maps readiness to lead status;
- creates a project reference only when a real project_id exists;
- is idempotent by (source, source_request_id).

Readiness mapping:
- READY_FOR_ENGINEERING -> QUALIFIED
- NEEDS_INFORMATION -> QUALIFYING
- INVALID -> DISQUALIFIED

Opportunity is never auto-created by intake.

## Identity rule

Vida does not infer that two integration requests describe the same customer merely because names,
email addresses or phone numbers match.

If an explicit external customer_id is supplied, it is preserved.

If no explicit customer ID exists, the CRM handoff generates a deterministic request-scoped local
customer ID. This avoids destructive or speculative deduplication.

The same conservative rule applies to company creation in v1.

## Audit history

Every CRM create/update writes an append-only CRMAuditEvent containing:
- actor ID;
- timestamp;
- CREATE/UPDATE action;
- subject type/ID;
- before hash where applicable;
- after hash;
- changed top-level fields.

The audit log stores hashes rather than a second full copy of before/after business payloads.

No-op writes do not create duplicate audit events.

## Custom fields and ownership

Vida-native custom fields:
- scalar value only;
- explicit subject type/ID;
- bounded validated field key;
- timestamped update.

Ownership:
- USER or TEAM;
- explicit subject type/ID;
- explicit owner ID;
- assignment timestamp.

These records are persistent metadata.

Record-level ACL enforcement is NOT part of CRM Core v1. Existing Vida global/OIDC authorization
continues to govern public surfaces. No public CRM mutation API is exposed in this subphase.

## Security / maturity boundaries

Implemented:
- local typed CRM persistence;
- stable IDs;
- bounded pagination;
- integration-request idempotency;
- source/correlation/project linkage;
- audit history;
- custom-field persistence;
- ownership persistence.

Not claimed:
- record-level ACL enforcement;
- public CRM REST/MCP mutation surface;
- notifications;
- sales automation;
- automatic opportunity creation;
- fuzzy customer/company deduplication;
- external CRM synchronization;
- support/ticket runtime;
- SLA/inbox/conversation runtime.

## Validation

Primary tests:
- tests/test_crm_core.py
- tests/test_pars_energy_integration.py
- tests/test_solarsanj_integration.py

Initial targeted result on DESKTOP-NG4L7BJ:
- 20 passed
- 0 failed
- 1 warning

The warning is the existing Starlette TestClient / anyio deprecation warning.

## Desktop migration note

The copied Windows virtual environments contained absolute Python paths from the previous user
profile. Their pyvenv.cfg files were rebound locally to:

C:\Users\PAVILION PLUS\AppData\Local\Programs\Python\Python312\python.exe

Both main and pandapipes environments returned Python 3.12.10 and healthy pip checks after the local
rebind. This is workstation-local environment repair, not a source/runtime dependency change.
