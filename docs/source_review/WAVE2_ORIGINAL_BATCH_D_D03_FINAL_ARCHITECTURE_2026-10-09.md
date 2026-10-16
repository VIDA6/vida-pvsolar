# VIDA Energy Systems Expert — Wave 2 Original Batch D
# D0.3 Final Architecture Decision Record
Date: 2026-10-09
Repository: `D:\vida-pvsolar`
**STATUS: D0.3 DESIGN COMPLETE / APPROVAL BLOCKED**
**Scope: design and decision documentation only. D1–D8 NOT STARTED.**

## 0. Authority and provenance
Read `CONTINUE_FROM_HERE.md`, `WAVE2_ORIGINAL_BATCH_D_D01_SECURE_SOURCE_DISCOVERY_2026-10-09.md`, `WAVE2_ORIGINAL_BATCH_D_D02_ARCHITECTURAL_RESOLUTION_2026-10-09.md`, and `ENTERPRISE_WAVE2_ENGINEERING_INTELLIGENCE_PLAN_2026-10-06.md` (W2.4 and persistence/security rules). Directly inspected source/SQL/test contracts in `app/auth.py`, `app/services/enterprise_security.py`, `app/sql/project_delivery.sql`, `app/sql/study_orchestrator.sql`, `app/services/project_delivery_storage.py`, `app/services/study_orchestrator_storage.py`, `app/services/sqlite_common.py`, `app/platform/reproducibility.py`, `tests/test_reproducibility_contract.py`, and `tests/test_study_orchestrator.py`.

**Proven facts and proposals are distinguished.** No runtime DB was inspected or migrated. An absence claim means not verified in inspected repository paths, not a universal proof that an external authority/store does not exist.

## ADR-A: Canonical Tenant/Project ownership and historical access

### A1. Evidence
- `app/auth.py:65-88`: `Principal.resources` and `has_resource()` enforce permission grants (including admin/wildcards), not project ownership.
- `app/services/enterprise_security.py:11-20,39-54`: `authorize_enterprise_resource()` requires tenant and project grants; `authorize_enterprise_record()` requires both fields on the record. These are authorization gates, not proof of a tenant→project ownership relation.
- `app/sql/project_delivery.sql:34-73,75-147,164-193`: several existing project-delivery revision/audit rows carry both tenant_id and project_id, composite keys/indexes. They are trustworthy *row-level scope facts*, not a global Project ownership authority.
- `app/sql/study_orchestrator.sql:8-26`: orchestration revisions store project_id without tenant_id; PK `(orchestration_id,revision)`.
- Prior D0.2 direct inspection: `app/sql/commercial_lifecycle.sql:8-25` and `app/services/commercial_lifecycle_storage.py:52-115` similarly persist project-only revisions; `app/platform/crm.py:60-64` ProjectReference has no tenant_id; support tickets are subject-based. No verified tenant/project FK was found for these sources.
- `app/services/sqlite_common.py:11-19` enables SQLite foreign keys but does not create missing business relations.

### A2. Decision
**Classification: MINIMAL_EXTENSION_REQUIRED / APPROVAL BLOCKED BY MISSING AUTHORITY AND BUSINESS POLICY.**

Reuse a canonical project ownership repository **if verified** before coding. None has been proven authoritative across project-only histories in the audited paths. Do not declare the CRM ProjectReference, resource grants, or any coincident project_id an owner registry.

Proposed *minimal additive relation within the existing project-delivery persistence* (not a second owner system) is a **candidate**, contingent on identifying which existing project authority is canonical. The registry must represent explicitly attested relationships, never relationships reconstructed from other tables. No automatic legacy backfill.

Proposed internal domain types:
```python
ProjectRelationship(
    tenant_id: str,
    project_id: str,
    relationship: Literal["OWNER", "SHARED"],
    proof_id: str,              # authoritative attestation reference
    proof_revision: int,
    created_at: datetime,       # recorded_at; not inferred historical effective date
)
VerifiedProjectScope(
    tenant_id: str, project_id: str,
    authority_ref: str, authority_revision: int,
    relationship: Literal["OWNER", "SHARED"],
)
resolve_verified_project_scope(principal, tenant_id, project_id) -> VerifiedProjectScope
```
The `SHARED` value is reserved **only for explicitly approved business policy**. No sharing can be created or accepted by default. `created_at` is registration time, not proof of past ownership. Ownership transfers/effective-time logic remain **unsupported** until policy and historical proof are approved.

**Three independent gates, in this order:**
1. Authenticate and check resource permissions with existing `Principal` and `authorize_enterprise_resource`.
2. Resolve authoritative current Tenant→Project ownership or explicitly approved share. Unknown/contradictory/missing proof: fail closed.
3. For a historical record, verify its tenant/project scope and, where historical eligibility matters, require a valid historical relationship proof. Current ownership alone must **not** grant access to records from before a transfer or to another tenant's historical rows.

**Conservative default:** no sharing, no inferred transfer, no retroactive historical access; project-only legacy records without verified historical ownership are UNAVAILABLE. Even a privileged Principal cannot synthesize historical ownership. Do not expose existence, counts, IDs, or source names on denial.

### A3. Candidate schema (NOT executed; requires authority/policy approval)
If no canonical existing owner relation is found, propose adding to the **existing project-delivery SQLite schema**, not a new DB:
```sql
-- ILLUSTRATIVE, NOT APPROVED OR EXECUTED
CREATE TABLE project_tenant_relationship (
  tenant_id TEXT NOT NULL,
  project_id TEXT NOT NULL,
  relationship TEXT NOT NULL CHECK (relationship IN ('OWNER','SHARED')),
  proof_id TEXT NOT NULL,
  proof_revision INTEGER NOT NULL CHECK (proof_revision >= 1),
  recorded_at TEXT NOT NULL,
  PRIMARY KEY (tenant_id, project_id, proof_id, proof_revision)
);
CREATE INDEX idx_project_tenant_relationship_scope
  ON project_tenant_relationship (tenant_id, project_id, recorded_at, proof_id);
```
This candidate **does not** itself define single-owner uniqueness, sharing authorization, revocation, transfer, or temporal validity. Those require approved policy before implementation. It is **not** safe to deploy this table as an authoritative source merely because a row can be inserted: proof issuance, validation, writer authorization, and historical effect must be governed by the existing project authority.

### A4. Failure and rollback
`TENANT_ACCESS_DENIED`, `PROJECT_ACCESS_DENIED`, `OWNERSHIP_UNKNOWN`, `OWNERSHIP_CONFLICT`, `HISTORICAL_ACCESS_UNVERIFIED`. External callers receive indistinguishable not-found/denied response without record enumeration. Internal audit may record reason code without private record details.

Rollback of an approved additive migration: disable new resolver/discovery behind internal feature gate; retain source rows and ownership proof, do not erase/rewind historical attestations. Existing APIs unchanged.

## ADR-B: Immutable, durable StudyManifestSnapshot in existing Study storage

### B1. Evidence
- `app/platform/reproducibility.py:288-366`: `StudyManifest` with study_id, revision, optional project_id, canonical serialization and hash.
- `app/platform/reproducibility.py:369-405`: frozen `StudyManifestSnapshot` with study_id/revision/payload_json/payload_hash/snapshot_at; validates manifest identity and SHA-256 on construction; `freeze_study_manifest` returns in-memory object without a write.
- `app/sql/study_orchestrator.sql:1-26`: schema version and `study_orchestration_revision` table only; no StudyManifestSnapshot table in this SQL file.
- `app/services/study_orchestrator_storage.py:16-31,53-122`: `initialize_store`, `save_revision`, `get_latest`, `list_revisions` persist `StudyOrchestration` objects, **not** StudyManifestSnapshot.
- `app/services/sqlite_common.py:11-19,30-42`: SQLite connection/foreign-key and additive migration patterns.
- `tests/test_reproducibility_contract.py:252-275`: immutable/hash snapshot behavior; `tests/test_study_orchestrator.py:194+` tests **orchestration** revision storage, not manifest snapshot restart retrieval.

### B2. Decision
**Classification: MINIMAL_EXTENSION_REQUIRED / APPROVAL BLOCKED.**

Extend `app/services/study_orchestrator_storage.py` and `app/sql/study_orchestrator.sql` with an append-only, scope-bound StudyManifestSnapshot repository **in the same configured SQLite store**. Reuse `StudyManifestSnapshot` and `StudyManifest` unchanged. No new DB, orchestration lifecycle, independent hashing, or provenance engine.

Proposed internal methods:
```python
save_manifest_snapshot(db_path, verified_scope, snapshot) -> StudyManifestSnapshot
get_manifest_snapshot(db_path, verified_scope, study_id, revision) -> StudyManifestSnapshot | None
list_manifest_snapshot_refs(db_path, verified_scope, *, cursor=None, limit=100) -> SnapshotPage
```
Every call must first validate the `VerifiedProjectScope` proof and enforce tenant/project SQL predicates. Manifest payload `project_id` must equal verified scope; project-less manifests cannot be indexed by project unless an independently attested binding exists. Hash verification must run on **every** get, not just on initial save. Missing snapshot remains MISSING/UNRESOLVED; mismatched content raises `SNAPSHOT_INTEGRITY_FAILURE`, never silent reconstruction. Enumeration returns metadata only, never private payload.

### B3. Candidate schema (NOT executed)
```sql
-- ILLUSTRATIVE additive migration, not approved/executed
CREATE TABLE study_manifest_snapshot (
  tenant_id TEXT NOT NULL,
  project_id TEXT NOT NULL,
  study_id TEXT NOT NULL,
  revision INTEGER NOT NULL CHECK (revision >= 1),
  payload_json TEXT NOT NULL,
  payload_hash TEXT NOT NULL,
  snapshot_at TEXT NOT NULL,
  schema_version TEXT NOT NULL,
  PRIMARY KEY (tenant_id, project_id, study_id, revision)
);
CREATE INDEX idx_study_manifest_snapshot_scope
  ON study_manifest_snapshot (tenant_id, project_id, study_id, revision);
```
The proposed primary key **permits identical study_id/revision under different scopes**; conflict policy must also ensure canonical study identity is not ambiguously reassigned across scopes. If study IDs are globally unique by approved contract, enforce that invariant at the appropriate authoritative layer, not by assumption.

**Append-only requirement:** atomic `INSERT` in SQLite transaction; identical replay returns existing after verifying full canonical payload/hash; changed content with same identity fails. Explicitly prohibit UPDATE/DELETE through internal repository methods; if threat model includes direct DB writers, approve DB triggers/privilege policy to prevent mutation (SQLite file owners can bypass application-level policy, so immutable means enforced within approved trust boundary). Do not overwrite on conflict.

**Pagination:** keyset cursor on `(study_id,revision)` within verified `(tenant_id,project_id)`; fixed snapshot watermark/maximum key or transaction snapshot needed to avoid shifting pages under concurrent writes. Cursor binds tenant/project and query version and is validated server-side; no cross-scope cursor reuse. Stable event identity includes source kind, study ID, revision and stored hash.

**Durability:** same SQLite file and committed transaction; close and reopen new connection/process, read identical snapshot and revalidate SHA-256. SQLite journal/WAL and crash semantics follow existing connection policy; do not claim durability before restart/crash tests.

**Retention:** no automatic deletion; retention/archival and schema evolution policy must be approved. Schema version stored separately from StudyManifest revision.

### B4. Migration, compatibility and rollback
- Existing StudyManifest, StudyManifestSnapshot, StudyOrchestration types unchanged.
- Additive `CREATE TABLE IF NOT EXISTS` plus index and schema migration version bump in existing study store; no destructive changes to `study_orchestration_revision`.
- Existing `initialize_store` version logic in `study_orchestrator_storage.py:16-31` currently upserts schema version. Migration must be transactional, idempotent, and **must not downgrade** a newer schema on old binaries; write RED tests for this.
- Existing orchestration tests must remain green. No legacy snapshot backfill from orchestration revisions, since the two objects are not equivalent.
- Rollback: disable new internal snapshot methods, keep appended snapshot rows; do not delete issued evidence or silently drop table. Reverting schema version without preserving newer data is prohibited.

## Security RED acceptance matrix (planned; no tests written/executed)
| ID | Scenario | Required result |
|---|---|---|
| SEC01 | Unauthorized tenant | deny before query, no record existence leak |
| SEC02 | Unauthorized project | deny before query, no existence leak |
| SEC03 | Both grants, no canonical ownership | OWNERSHIP_UNKNOWN, no IDs/counts |
| SEC04 | Unknown historical ownership | UNAVAILABLE/HISTORICAL_ACCESS_UNVERIFIED |
| SEC05 | Explicitly shared project | denied until share policy approved; when approved, only attested scope and effective eligibility |
| SEC06 | Ownership change/transfer | no inferred retroactive rights; unknown history denied |
| SEC07 | Cross-tenant enumeration | SQL scope binding; zero foreign IDs/counts |
| SEC08 | Forged tenant/project identifiers | reject mismatched proof and principal |
| SEC09 | Missing snapshot | MISSING/UNRESOLVED, never synthesized |
| SEC10 | Corrupted snapshot JSON | explicit integrity failure |
| SEC11 | Hash mismatch | SNAPSHOT_INTEGRITY_FAILURE |
| SEC12 | Duplicate snapshot identity | identical idempotent, changed content conflict |
| SEC13 | Restart recovery | committed snapshot survives DB close/new process |
| SEC14 | Stable pagination | deterministic, scope-bound cursor, no duplicates/gaps |
| SEC15 | Legacy records unknown owner | UNAVAILABLE/PARTIAL, never guessed |
| SEC16 | Project-less manifest | reject project enumeration without attested linkage |
| SEC17 | Snapshot direct mutation attempt | prohibited under approved storage trust boundary |
| SEC18 | Schema migration retry/rollback | idempotent upgrade, no downgrade/data loss |
| SEC19 | Source history completeness | PARTIAL if any mandatory source unavailable |
| SEC20 | Private data and secrets | no raw payload in listing/logs; deny secret-shaped metadata |

## Implementation boundary / exact files
**Proposed modifications AFTER approval, NOT NOW:**
1. `app/services/enterprise_security.py`: internal verified-scope resolver orchestration using existing Principal; not a second auth engine.
2. Existing canonical project ownership persistence: **must be identified**. Candidate `app/services/project_delivery_storage.py` and `app/sql/project_delivery.sql` additive relationship table only if formally selected as canonical authority; no independent ownership DB.
3. `app/services/study_orchestrator_storage.py` and `app/sql/study_orchestrator.sql`: additive append-only manifest snapshot persistence, schema migration version.
4. `tests/test_project_memory_ownership.py`, `tests/test_study_manifest_snapshot_storage.py`, `tests/test_project_memory_security.py`: RED first; test fixtures use temp SQLite DB and established pytest conventions.
5. Subsequent Project Memory index/read-only adapters only after the above contracts pass, following original 25-row roadmap and D0 matrix. Preserve Part C, Engineering Change Intelligence, KnowledgeGraph, provenance and study orchestration.

**No REST/MCP promotion, public API change, new DB, parallel graph, parallel memory engine, production migration, push/merge/deploy/publish.**

## Open business-policy / authority decisions (cannot be invented)
1. **Canonical project owner authority:** which existing service/table may issue and verify tenant/project ownership attestations? Who may write/approve those attestations?
2. **Ownership cardinality:** exactly one owning tenant per project, or multiple? Is `SHARED` permitted at all, and who approves it?
3. **Ownership transfer:** can it happen; if yes, what are effective-time, revocation and historical access semantics? Without policy, default denies unverifiable historical eligibility.
4. **Historical data:** which legacy rows have authentic ownership evidence? No automatic backfill.
5. **Snapshot storage authority:** approve additive append-only table within existing study SQLite store, after checking for an alternate existing authoritative snapshot store.
6. **Retention and direct-writer trust boundary:** how long to retain issued snapshots; whether storage-level mutation prevention (e.g. triggers) is mandatory.
7. **Canonical study identity:** is study_id globally unique or only unique within project? Decide conflict handling before schema approval.
8. **Project Memory mandatory coverage:** source-specific unavailable history must remain PARTIAL; no COMPLETE assertion until original required source categories are covered.

## D1 entry criteria and final decision
**NOT READY_FOR_D1** until:
- Canonical owner authority and its write/approval governance are identified and approved.
- Sharing, cardinality, transfer and historical access policy are either explicitly defined or explicitly restricted to a safe, approved non-sharing/non-transfer regime.
- Snapshot store extension and schema/immutability/retention trust boundary are approved, and any existing alternate store is ruled out.
- The above 20 RED security scenarios and original 25-row acceptance matrix are accepted as test gates.
- All legacy and missing-source cases fail closed, with PARTIAL/UNAVAILABLE states.

**D0.3 DESIGN COMPLETE / APPROVAL BLOCKED.** No tests run, no production code or schema changed, no migration executed, and no D1 implementation started. Next continuation is business-policy and canonical authority approval, **not** D1.
