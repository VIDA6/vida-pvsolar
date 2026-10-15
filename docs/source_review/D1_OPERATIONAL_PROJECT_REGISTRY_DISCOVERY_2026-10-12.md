# VIDA Operational Project Registry Discovery — 2026-10-12

Status: READ-ONLY discovery; no application, database, or Git changes.
Host: PC-06
Repository: D:\\vida-pvsolar
Recorded repository HEAD from prior audit: 2e24c479a37716cb4de8f7fa9e942bf28c1948aa

## Question
Does the operational VIDA environment contain an official system or repository that records projects and each project's authoritative owner/tenant?

## Findings from inspected local repository evidence

### 1. No canonical ownership registry found in inspected application code/schema
- app/auth.py represents principal roles/scopes/resource grants; this is an authorization model, not canonical ownership data.
- app/services/enterprise_security.py checks tenant and project grants and requires context for record authorization; it does not resolve canonical project ownership.
- app/services/project_delivery.py implements commissioning evaluation and support handoff preparation, not project registration/ownership management.
- app/services/project_delivery_storage.py stores commissioning/handoff rows keyed by project_id and multiple project-delivery historical source records keyed by tenant_id + project_id. The reviewed SQL has no project-owner table.
- app/sql/project_delivery.sql includes commissioning_gate_assessment and support_handoff_record with project_id but no tenant_id; other historical source tables commonly use tenant_id + project_id composite keys. This is source-scoped project context, not a canonical project registry.
- app/sql/postgres/001_vida_core_generated.sql inspected for table definitions contains catalog, billing, integration and market structures; no canonical project owner/tenant registry table was found in the inspected matching table declarations. An integration_project_draft table exists, but it is not evidence of authoritative project ownership.
- app/main.py route inventory did not show a project registry or owner-management API among the inspected route definitions.
- Existing D0.1 source discovery audit explicitly says no inspected historical source family satisfies the full DISCOVERABLE_AND_AUTHORIZED standard through a verified end-to-end repository API.

### 2. Database configuration and local runtime data
- app/config.py defaults VIDA_PERSISTENCE_BACKEND to sqlite; VIDA_DATABASE_URL can select PostgreSQL when configured.
- Default Project Delivery path is data/project_delivery.sqlite3.
- A read-only existence check on PC-06 found these default-path files absent: data/project_delivery.sqlite3, data/commercial_lifecycle.sqlite3, data/study_orchestrator.sqlite3, data/crm.sqlite3, and data/technical_intake.sqlite3.
- data/ listing showed only equipment_catalog.sqlite3 and load_catalog.sqlite3.
- The available process-list tool returned no matching Python/VIDA/uvicorn/PostgreSQL process in the queried result. This does not prove the service is stopped; the tool's process visibility may be limited.

## Conclusion
No official canonical project/owner registry was verified in the inspected PC-06 repository evidence. This is not proof that no such system exists operationally outside the repository, in an external business application, in an uninspected service, or in a PostgreSQL database selected by runtime environment variables.

Status: A01 remains unresolved. Do not create a replacement owner table or infer ownership from resource grants, project names, integration drafts, or source records.

## Next required read-only checks
1. Identify the actual running VIDA API/service and its effective configuration without printing credentials or full database URLs.
2. Confirm the effective persistence backend (SQLite vs PostgreSQL) and resolve the configured database location in a secrets-safe manner.
3. Obtain authorization to inspect only schema/table names and relevant metadata of that configured operational database; do not dump customer rows.
4. Ask the operational/business owner which application is the system of record for project registration and owner/tenant assignment.
5. If an authoritative external system is identified, document its stable project key, tenant/owner field, API/query contract, and accountable owner. If none exists, prepare a separate architecture decision for explicit approval before any schema change.

## Safety boundary
No live database was opened, no customer rows were read, no schema was changed, no ownership rows were created, no source files were changed, and no Git staging/commit/deployment was performed.
