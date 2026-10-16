# VIDA EnergySystems Expert — Wave 2 Original Batch D
## D0.2 Ownership Authority & Snapshot Persistence Resolution
Date: 2026-10-09
Repository: `D:\vida-pvsolar`
**STATUS: D0.2 BLOCKED / DECISION REQUIRED**
**Audit and architectural design only. No production code, schema, or tests changed.**

### 1. Evidence base
Authoritative inputs: `WAVE2_ORIGINAL_BATCH_D_D01_SECURE_SOURCE_DISCOVERY_2026-10-09.md`, `WAVE2_ORIGINAL_BATCH_D_PROJECT_MEMORY_D0_CONTRACT_2026-10-09.md`, `CONTINUE_FROM_HERE.md`. Directly inspected: `app/auth.py`, `app/services/enterprise_security.py`, `app/platform/crm.py`, `app/services/crm_storage.py`, `app/services/commercial_lifecycle_storage.py`, `app/services/study_orchestrator_storage.py`, `app/services/project_delivery_storage.py`, `app/services/sqlite_common.py`, `app/platform/reproducibility.py`, `app/platform/study_orchestrator.py`, `app/platform/commercial_lifecycle.py`, related SQL schemas and tests.

### 2. Blocker A: Authoritative Tenant → Project ownership

**Decision classification: BLOCKED_BY_MISSING_AUTHORITY**, with **MINIMAL_EXTENSION_REQUIRED** as the proposed remediation.

**Existing authorization is not an ownership registry.**
- `app/auth.py:65-88`: `Principal` has scopes, roles and resource grants. `has_resource` accepts exact grants, wildcard grants and admin role; it checks permissions, not an independently stored tenant/project relationship.
- `app/services/enterprise_security.py:11-20`: `authorize_enterprise_resource` checks both `tenant:<id>` and `project:<id>` grants. `:39-54` rejects records missing tenant/project context. `tests/test_enterprise_security.py:88-105` verifies both grant checks, **not** canonical ownership persistence.
- `app/platform/crm.py:60-64`: `ProjectReference` contains `project_id`, correlation/source/study references but **no tenant_id**.
- `app/services/crm_storage.py:114-175` and `app/sql/crm.sql:8-36`: `crm_record` has optional `project_id`, but **no tenant_id** and updates mutable record payloads. CRM is not an immutable tenant ownership authority.
- `app/sql/project_delivery.sql:34-73,75-147`: Twin, Asset Registry and Requirement Traceability revisions/audits have stored `tenant_id,project_id` composite keys; these prove **scope of those individual historical rows**, not universal ownership of all records in other stores.
- `app/sql/commercial_lifecycle.sql:8-25`, `app/services/commercial_lifecycle_storage.py:52-115`: commercial revisions have `project_id`, no tenant, no tenant/project foreign key, and per-record ID reads.
- `app/sql/study_orchestrator.sql:8-26`, `app/services/study_orchestrator_storage.py:53-122`: orchestration revisions have `project_id`, no tenant and no project/tenant FK; per-orchestration ID reads.
- `app/sql/support.sql:8-63`: tickets use `subject_type,subject_id`, not verified tenant/project linkage.
- `app/services/sqlite_common.py:11-19`: SQLite foreign keys are enabled, but this is not proof of a tenant/project FK where schema has none.

**Question-by-question ownership assessment:**
1. Authoritative Tenant→Project source: **NOT VERIFIED** across the inspected stores. Composite-scoped Project Delivery rows are authoritative for **their own** stored tenant/project pair, not for global ownership.
2. Multiple tenants per project: **NOT DEFINED** as a universal invariant. A project_id could appear in composite rows under different tenant_ids unless a separate uniqueness/ownership rule exists; do not assume one-to-one.
3. Ownership transfer over time: **NOT VERIFIED**; no dated ownership-transition contract identified.
4. Historical ownership records: **NOT VERIFIED**; immutable per-domain revisions are not historical tenant ownership grants.
5. Authorization: `Principal.has_resource` and `authorize_enterprise_resource`; two grants are necessary under current policy, but not sufficient to validate ownership of project-only records.
6. Mapping project-only source records: **NOT SAFELY VERIFIED** without an authoritative tenant/project mapping.
7. Enforcement: some domain storage SQL enforces composite tenant/project predicates; shared enterprise security is a domain/service helper, not universal enforcement inside every repository.
8. Existing non-leaking ownership verification interface: **NOT VERIFIED** for project-only stores.

**Security consequence:** do not enumerate `commercial_lifecycle_revision`, `study_orchestration_revision`, CRM or support based solely on client-provided tenant/project IDs or matching project names. Even admin/wildcard grants are not evidence of historical ownership.

**Minimal proposed extension (NOT approved or implemented):**
- Extend **existing canonical project authority** once identified. Do **not** introduce a second owner registry.
- Define internal `resolve_verified_project_scope(principal, tenant_id, project_id, at_time=None) -> VerifiedProjectScope | DENIED | UNKNOWN`, where scope carries authority reference, project/tenant identity, effective-time proof if supported and a stable proof revision/hash.
- Require server-side lookup of canonical project ownership before any project-only source enumeration; deny/UNKNOWN if authority unavailable. Do not accept a self-attested pair or infer from other domain records.
- If canonical Project authority cannot store the relationship, propose a minimal **additive ownership relation** within the **existing** project repository, only after ownership cardinality and historical transfer semantics are explicitly approved. Never create a new database or ownership engine.
- No migration is authorized now. If approved, use existing `sqlite_common.apply_column_migrations` or versioned schema migrations, preserve old data, and never auto-backfill unverifiable tenant IDs. Historical records with unknown ownership remain UNAVAILABLE.
- Failure: `OWNERSHIP_UNKNOWN`, `OWNERSHIP_CONFLICT`, `TENANT_ACCESS_DENIED`, `PROJECT_ACCESS_DENIED`; no cross-tenant IDs or counts in errors.
- Rollback: additive changes must be backward compatible; feature-flag or disable new read facade, retain immutable source rows; do not delete history.

### 3. Blocker B: Persistent StudyManifestSnapshot storage

**Decision classification: BLOCKED_BY_MISSING_PERSISTENCE**, with **MINIMAL_EXTENSION_REQUIRED** as proposed remediation.

- `app/platform/reproducibility.py:288-366`: `StudyManifest` has `study_id`, optional `project_id`, revision, canonical JSON and `content_hash()`.
- `:369-391`: `StudyManifestSnapshot` is a frozen Pydantic model with `study_id,revision,payload_json,payload_hash,snapshot_at`; validates identity, ISSUED/APPROVED state, UTC-aware timestamp and SHA-256 against parsed manifest.
- `:394-405`: `freeze_study_manifest` constructs and **returns** a snapshot; no durable write is performed in that function.
- `tests/test_reproducibility_contract.py:252-275`: confirms hash and frozen behavior, not restart survival or persisted retrieval.
- `app/services/study_orchestrator_storage.py:53-122` and `app/sql/study_orchestrator.sql:8-26`: persist **StudyOrchestration** revisions, not `StudyManifestSnapshot`. `get_latest` and `list_revisions` are keyed by orchestration ID.
- `app/services/sqlite_common.py:11-19`: shared SQLite connection and FK support; `:30-42` additive column migration helper. This infrastructure can be reused, but is not itself a snapshot repository.
- `app/platform/reproducibility.py:408-441`: `StudyPackageIndex` is a typed manifest package index, not proof of a durable, tenant-scoped snapshot catalog.

| Property | Verified result |
|---|---|
| Created | `freeze_study_manifest()` in memory |
| Stored durably | **NOT VERIFIED** in inspected repositories/schema |
| Restart survival | **NOT VERIFIED** |
| Immutable identity | **YES at model contract level** |
| SHA-256 on construction/validation | **YES** |
| SHA-256 on persistent retrieval | **NOT VERIFIED** |
| Tenant ownership | **NO tenant_id on snapshot**; manifest project_id is optional |
| Project-scoped enumeration | **NOT VERIFIED** |
| Transaction-safe storage | **Existing SQLite supports transactions**, but snapshot write contract is absent |
| Replace/delete protection | **Model frozen only**; no persistent immutability enforcement verified |
| Retention/migration | **NOT VERIFIED** for snapshots |
| Content-addressed retrieval | **NOT VERIFIED**; hash field alone is not a content-addressed store |

**Minimal proposed extension (NOT approved or implemented):**
- Extend the **existing study persistence subsystem**, e.g. `app/services/study_orchestrator_storage.py` and its existing SQLite schema `app/sql/study_orchestrator.sql`, with a dedicated append-only `study_manifest_snapshot` table. This is an **extension of the existing study repository**, not a new DB or second study engine.
- Internal contract (names illustrative): `save_manifest_snapshot(db_path, verified_scope, snapshot)`, `get_manifest_snapshot(db_path, verified_scope, study_id, revision)`, `list_manifest_snapshot_refs(db_path, verified_scope, *, cursor, limit)`.
- Require canonical, verified tenant/project scope and verify `StudyManifest.from_json(snapshot.payload_json).project_id == verified_scope.project_id`. **Reject** project-less snapshots for project-wide discovery until an authoritative linkage is supplied; never invent it.
- Proposed key `(tenant_id,project_id,study_id,revision)` plus `payload_hash`; unique immutable revision, conflict on changed content, idempotent identical replay. Hash is verified on every retrieval; fail `SNAPSHOT_INTEGRITY_FAILURE` if mismatched.
- Read-only discovery returns minimal IDs/revision/hash/timestamp, not full manifest payload; fetch requires same authorization.
- Proposed additive migration **only after approval**: table + composite index on `(tenant_id,project_id,study_id,revision)`, explicit migration version bump and transaction-safe save. Do not backfill legacy snapshots by guessing ownership.
- Prevent mutation through public/internal APIs; storage-level enforcement of UPDATE/DELETE needs a deliberate policy (e.g. triggers or restricted writes), not assumed from a frozen Pydantic model.
- Rollback: disable new interfaces while preserving append-only data; schema downgrade should not destroy historical snapshots; no destructive rollback.
- Retention policy **requires explicit approval**; do not silently delete or expire snapshots.

### 4. Required RED tests before any implementation
**Ownership / scope:**
- Reject principal lacking tenant or project grant.
- Reject valid dual grants where canonical ownership is absent or contradicts requested tenant.
- Same project_id under two tenants must not leak IDs or counts across tenants.
- Transfer/ownership history: if supported, enforce effective-time ownership; if not, mark historical lookup UNKNOWN.
- Project-only commercial/orchestration/support record must not be enumerated without a verified authoritative binding.
- Admin/wildcard grants must not manufacture ownership proof.
- All errors are non-enumerating and do not leak other tenant identifiers.

**Snapshot:**
- Save, close DB, reopen process/connection, get identical `study_id,revision,hash`.
- Duplicate same revision/hash is idempotent; conflicting hash fails.
- Missing/deleted snapshot is UNRESOLVED, never reconstructed.
- Tampered stored JSON/hash raises explicit integrity failure.
- Project-less manifest and tenant mismatch fail closed.
- Scope-filtered deterministic keyset pagination returns no cross-tenant IDs and stable tie-breaks.
- Append-only guarantees and no mutation/deletion through service interface; verify storage-level controls chosen by design.
- No secrets/raw payload in discovery metadata/logs.
- Legacy records without verified owner remain PARTIAL/UNAVAILABLE.
- Retention and migration compatibility tests for old schemas and upgraded schemas.

### 5. Architecture decision rationale and unresolved questions
**Proposed direction:** reuse existing `Principal` + `enterprise_security`, existing canonical Project ownership **once identified**, and existing Study Orchestrator SQLite persistence. Add only minimal contracts and additive schema where demonstrated necessary. No parallel auth, owner, study, memory, graph or provenance engines.

**Unresolved approval decisions:**
1. Which canonical Project repository is legally/technically authoritative for tenant ownership? No global source was verified in this audit.
2. Is project ownership one tenant forever, multiple concurrent tenants, or time-varying? Historical replay semantics depend on this.
3. Should ownership proof be versioned and effective-dated, and who is authorized to change it?
4. Are StudyManifestSnapshots already persisted in a non-inspected package/file path? If so, use that instead of adding storage.
5. Should the existing study SQLite repository be extended with an append-only snapshot table? Approval and migration strategy required.
6. What retention policy applies to issued/approved manifests and how are migrations/audit trails governed?
7. Can support tickets be authoritatively bound to a project without unscoped scans? Otherwise remain UNAVAILABLE.

### 6. Exact implementation boundary and continuation
**D0.2 BLOCKED / DECISION REQUIRED.** Architectural design is documented but ownership cardinality/history and a verified authoritative ownership repository remain unresolved; snapshot persistence is not verified and proposed additive storage requires approval. Therefore **NOT READY_FOR_D1** under the user's strict conditions. Do not create RED tests or implement source code until decisions are explicitly resolved. No production code changes, no migrations executed, no REST/MCP promotion, no push/merge/deploy/publish. Preserve Part C and Engineering Change Intelligence.

**Exact next step:** identify/approve canonical Tenant→Project ownership authority and its history semantics; check for any durable StudyManifestSnapshot package repository beyond inspected paths; approve reuse/extension of the existing Study Orchestrator storage if none exists. Then formally authorize D1 RED tests.
