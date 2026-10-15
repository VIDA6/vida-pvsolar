# VIDA Energy Systems Expert — Wave 2 / Original Batch D
# D0.4 Final Architecture Approval Package
Date: 2026-10-09
Repository: `D:\vida-pvsolar`
**STATUS: D0.4 APPROVAL PACKAGE READY — ARCHITECTURE NOT APPROVED**
**No implementation, migration execution, D1 tests, deployment, push or publication.**

## 1. Authority and evidence boundary
This approval package builds on, without repeating, D0.1, D0.2 and D0.3:
- `docs/source_review/WAVE2_ORIGINAL_BATCH_D_D01_SECURE_SOURCE_DISCOVERY_2026-10-09.md`
- `docs/source_review/WAVE2_ORIGINAL_BATCH_D_D02_ARCHITECTURAL_RESOLUTION_2026-10-09.md`
- `docs/source_review/WAVE2_ORIGINAL_BATCH_D_D03_FINAL_ARCHITECTURE_2026-10-09.md`
- `docs/source_review/ENTERPRISE_WAVE2_ENGINEERING_INTELLIGENCE_PLAN_2026-10-06.md` §2, §3 W2.4, §5–8.

Direct contract verification for this package: `app/auth.py:65-88`, `app/services/enterprise_security.py:11-54`, `app/sql/project_delivery.sql:1-73`, `app/services/project_delivery_storage.py:17-43`, `app/sql/study_orchestrator.sql:1-26`, `app/services/study_orchestrator_storage.py:11-122`, `app/services/sqlite_common.py:11-42`, `app/platform/reproducibility.py:288-405`, `app/sql/commercial_lifecycle.sql:8-25`, `app/sql/support.sql:8-63`, `tests/test_study_orchestrator.py`.

No live database contents, production deployment configuration, or ownership business policy was verified. Proposed policies are **NOT approved**. All proposed SQL below is **illustrative and unexecuted**.

## 2. Proposed baseline comparison and approval matrix
`COMPATIBLE` means directionally compatible with the Wave 2 roadmap; it is **not** production-data compatibility certification.

| ID | Proposed policy | Roadmap/contract comparison | Conflict or unknown | Required approval |
|---|---|---|---|---|
| P01 | One authoritative tenant owner per project | W2.4 requires tenant/project scope; current composite rows do not enforce global one-owner uniqueness | Existing duplicate project_id across tenants not ruled out | **YES: owner cardinality + authoritative owner source** |
| P02 | No shared ownership in v1 | Conservative fail-closed; no sharing contract verified | Existing real-world sharing policy unknown | **YES: disable sharing and access to shared legacy data** |
| P03 | No ownership transfer in v1 | No transfer history verified | Existing transfers and legal historical rights unknown | **YES: no-transfer rule + handling preexisting transfers** |
| P04 | Historical access requires owner proof + existing grants | Consistent with roadmap §6; `has_resource` not ownership | Historical eligibility needs effective-time attestation; current ownership insufficient for old records | **YES: historical access semantics** |
| P05 | Unknown owner fails closed | Consistent with W2.4 tenant isolation | Legacy sources become unavailable | **YES: acknowledge reduced coverage** |
| P06 | No guessed legacy backfill | W2.4 prohibits invented events; existing project-only rows lack tenant | Existing legacy rows remain partial/unavailable | **YES: legacy migration policy** |
| P07 | Reuse SQLite | Roadmap §5, `sqlite_common.connect` | Confirm runtime DB path, backups, upgrade policy | **YES: chosen existing store/authority** |
| P08 | Minimal append-only manifest snapshot storage | Reuses Study Orchestrator store; not equivalent to orchestration revisions | No durable manifest snapshot table in current study SQL | **YES: additive table** |
| P09 | SHA-256 on write and read | `StudyManifestSnapshot.verify_snapshot` validates hash on model construction | Existing orchestration storage hashes different object; retrieval check must be explicit | **YES: integrity contract** |
| P10 | Never overwrite snapshot | Aligns immutable W2.4; `save_revision` has conflict-on-different-hash pattern | Direct DB writer immutability trust boundary undefined | **YES: storage-level mutation controls** |
| P11 | Project-scoped Study IDs and unique snapshot/revision | `StudyManifest` has study_id, optional project_id, revision; existing orchestration PK uses orchestration_id/revision | Cross-project duplicate study_id and revision collision not ruled out | **YES: identity scope** |
| P12 | No automatic snapshot deletion | Compatible with immutable historical memory | Storage growth and legal hold/erasure conflicts possible | **YES: no-auto-delete initial rule** |
| P13 | Retention/deletion requires later approval | Conservative, no retention implementation required now | Privacy/compliance obligations not determined | **YES: interim hold + future policy owner/deadline** |

**Explicit authorization is required for P01–P13; silence is not approval.** P04/P05/P06 and P09/P10 remain technical safety invariants, but acceptance of their impact on legacy coverage and operational policy must still be recorded.

## 3. Final proposed ADR-A: authoritative project ownership

**Decision proposed, not approved:** one owner per project, no shared relationship and no transfers in initial version. Existing `Principal.has_resource` and `authorize_enterprise_resource` are retained strictly as **permission checks**, never as ownership evidence. A verified project ownership authority must attest `(project_id,tenant_id,proof_id,proof_revision,recorded_at)`; no ownership inferred from other domain rows or names.

**Authority placement:** first require a documented search/selection of the existing canonical Project repository. Only if none is authoritative, the candidate additive relationship table belongs in the **existing project-delivery SQLite store** (`app/sql/project_delivery.sql`, `app/services/project_delivery_storage.py`), with a **single approved writer** and signed/traceable attestation workflow. It is not legitimate to declare an arbitrary new row authoritative merely by inserting it. Project IDs must be canonical and not reused across tenants under P01. Reject project ID reuse and mismatched ownership; historical project-only records without authentic attestation remain unavailable.

**Server-side three gates:** (1) authenticate and require tenant and project grants using existing `enterprise_security`; (2) resolve authoritative project ownership by server-side lookup; (3) prove eligibility for the specific historical source/revision. All three gates required. Unknown, conflicting, revoked or unverifiable historical proof returns non-enumerating denial; no cross-tenant IDs, counts, payloads, or existence hints.

**Candidate exact SQL if approved and no canonical owner store exists** (new table in existing DB, not a new database):
```sql
CREATE TABLE project_owner (
    project_id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    proof_id TEXT NOT NULL,
    proof_revision INTEGER NOT NULL CHECK (proof_revision >= 1),
    recorded_at TEXT NOT NULL,
    CHECK (length(trim(project_id)) > 0),
    CHECK (length(trim(tenant_id)) > 0),
    CHECK (length(trim(proof_id)) > 0)
);
CREATE INDEX idx_project_owner_tenant_project
    ON project_owner(tenant_id, project_id);
```
This schema enforces **at most one** owner row per project. It does **not** enforce historical provenance, authorized creation, append-only attestations or immutability on its own. For v1, the owner row is **insert-once** with an approved trusted writer; reject UPDATE/DELETE and conflicting INSERT. If the business later authorizes transfer, this schema and policy must be revised through a separate ADR, not silently repurposed. The `recorded_at` time is registration time, **not** evidence of ownership before registration.

**Migration guard:** before applying uniqueness to real data, run read-only diagnostic queries for project IDs appearing under multiple tenants in composite project-delivery tables and across configured stores, with no data exfiltration; resolve conflicts through human-authorized attestation. Never auto-create owner rows from those observations. No project-wide foreign keys added to existing project-only tables until validated, because they may contain legacy rows.

## 4. Final proposed ADR-B: append-only StudyManifestSnapshot persistence

**Decision proposed, not approved:** add one snapshot table and three internal scoped operations to the **existing Study Orchestrator SQLite store**. Reuse `StudyManifestSnapshot`, `StudyManifest.from_json`, `content_hash` and `sqlite_common.connect`. Do not modify `StudyManifest` or conflate `StudyOrchestration` revision with a manifest snapshot.

**Candidate exact SQL** (same DB, additive):
```sql
CREATE TABLE study_manifest_snapshot (
    tenant_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    study_id TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK (revision >= 1),
    payload_json TEXT NOT NULL,
    payload_hash TEXT NOT NULL CHECK (length(payload_hash) = 64),
    snapshot_at TEXT NOT NULL,
    schema_version TEXT NOT NULL,
    PRIMARY KEY (project_id, study_id, revision),
    CHECK (length(trim(tenant_id)) > 0),
    CHECK (length(trim(project_id)) > 0),
    CHECK (length(trim(study_id)) > 0)
);
CREATE INDEX idx_study_manifest_snapshot_scope
    ON study_manifest_snapshot(tenant_id, project_id, study_id, revision);
```
**Identity:** `(project_id,study_id,revision)` is unique within the snapshot store, including across tenants. `study_id` must be stable within a project and may repeat in another project; this is a **proposed** policy, not an established property. `snapshot_at` is creation timestamp, not a surrogate for historical ownership. `schema_version` is the manifest/snapshot serialization schema, distinct from store migration version. SHA-256 CHECK length alone does not prove digest correctness; validate full canonical payload and hash on both save and read.

**Internal operations after approval:**
```python
save_manifest_snapshot(db_path, principal, verified_scope, snapshot) -> StudyManifestSnapshot
get_manifest_snapshot(db_path, principal, verified_scope, study_id, revision) -> StudyManifestSnapshot | None
list_manifest_snapshot_refs(db_path, principal, verified_scope, *, cursor, limit) -> SnapshotPage
```
Require authorization and ownership proof before any SQL; verify stored tenant/project pair on every read. Reject `manifest.project_id is None` for project-scoped persistence absent independent authoritative linkage. Validate `snapshot.study_id/revision` against manifest. Validate canonical JSON and `StudyManifestSnapshot` hash on save/retrieval. Identical repeated write is idempotent **only** if entire immutable snapshot including timestamp and canonical payload matches; otherwise explicit `SNAPSHOT_IDENTITY_CONFLICT`. Never overwrite.

**Transaction:** use a single SQLite write transaction with atomic INSERT and uniqueness conflict handling, no read-then-insert race; on conflict SELECT/validate in same transaction. Prefer `BEGIN IMMEDIATE` for writer serialization under existing connection patterns. Close/reopen a new process and verify committed snapshot/hash in RED tests. No filesystem snapshot mirror or second repository.

**Read-only pagination:** project/tenant SQL predicates and keyset cursor `(study_id,revision)` plus snapshot watermark/upper bound, bounded limit, stable ordering. Cursor must be scope-bound, authenticated/tamper-resistant (or stored server-side), versioned, and must not reveal another tenant's keys. A high-water key alone does not guarantee a consistent snapshot under backdated concurrent inserts; choose an explicit consistent-read strategy or report `PARTIAL/CHANGED_DURING_SCAN` and restart. Never claim full coverage on inconsistent scans.

**Mutation protection:** repository exposes no UPDATE/DELETE. If approved trust boundary includes DB writers beyond the repository, require explicit append-only SQLite triggers to reject UPDATE/DELETE; file-system administrators can still alter the DB, so cryptographic integrity verification and access control remain essential. Snapshot retention is indefinite until explicit policy decision, subject to applicable legal obligations.

## 5. Schema migration and rollback

| Area | Required migration | Guardrails |
|---|---|---|
| Ownership | Add `project_owner` table/index to existing project-delivery store **only if** no authoritative owner table exists and approved | Read-only collision audit first; no guessed legacy backfill; do not attach false FK |
| Snapshot | Add `study_manifest_snapshot` table/index to existing study store | Existing `study_orchestration_revision` untouched; never derive manifest snapshots from orchestration revisions |
| Versions | Bump `_SCHEMA_VERSION` / `_MIGRATION_VERSION` in relevant existing storage module after approval | Existing `initialize_store` uses upsert and can overwrite stored version; require no-downgrade check and migration sequencing |
| Transaction | Execute each approved migration atomically and idempotently | SQLite `executescript` and transaction semantics must be tested; do not assume all DDL/version writes are atomic without explicit transaction boundary |
| Rollback | Disable new internal reads/writes, retain appended tables and proof rows | No destructive downgrade, no deletion of immutable snapshots or attestations; old binary must not silently reset version |

**Compatibility:** additive tables leave existing domain models and APIs unchanged. New resolver must be opt-in for new Project Memory discovery, not retroactively alter unrelated endpoints without a separate security migration plan. Existing project-delivery revision PKs remain intact. `StudyManifestSnapshot.schema_version` currently literal `1.0`; new table's `schema_version` must match model value, not invent a new manifest format. Test existing store initialization against an upgraded DB and reject older binaries downgrading metadata. No deployment compatibility can be certified without actual DB and environment evidence.

## 6. Legacy and partial-history policy
- Legacy project-only rows (commercial, orchestration, commissioning/handover, CRM/support) remain `UNAVAILABLE: OWNERSHIP_UNVERIFIED` unless each record has valid authoritative binding and historical access proof. No guessing, no automatic backfill.
- Composite tenant/project source rows may be discoverable after permission + owner + historical eligibility checks; composite columns alone do not establish global owner.
- Missing snapshots are `MISSING`/`UNRESOLVED`, never reconstructed or copied from orchestration revisions.
- Every source reports `COMPLETE | PARTIAL | UNAVAILABLE` with reason; overall Project Memory cannot claim COMPLETE if any mandatory source is incomplete.
- No secrets, raw private payloads or unauthorized record existence leaked by discovery, errors or logs.

## 7. Retention and deletion approval options
| Option | Description | Trade-off / decision |
|---|---|---|
| R1 — Interim indefinite hold (proposed v1) | No automatic deletion, append-only repository | Preserves audit integrity; requires storage monitoring, privacy/legal review, and approved exception handling |
| R2 — Approved retention period | Explicit duration, legal holds, auditable deletion authorization | Conflicts with absolute immutability unless deletion is a governed exception; needs separate ADR and implementation |
| R3 — External archive and controlled purge | Durable archival with hashes and manifest references before approved purge | Adds operational complexity; cannot be silently introduced as a second truth store |

**Approval needed:** R1 interim policy owner and review deadline, any legal deletion obligations, direct-writer protection level, and how a future exception would be documented. No automatic purge and no manual deletion interface in D1.

## 8. D1 RED acceptance gates (plan only; not executed)
| ID | Scenario | Expected outcome |
|---|---|---|
| SEC01 | Tenant grant missing | Non-enumerating denial |
| SEC02 | Project grant missing | Non-enumerating denial |
| SEC03 | Both grants but no owner row | Denied, no IDs |
| SEC04 | Unknown historical owner | UNAVAILABLE/PARTIAL |
| SEC05 | Explicit share request | Denied in v1 |
| SEC06 | Ownership transfer attempt | Denied in v1; preexisting transfer unresolved |
| SEC07 | Cross-tenant enumeration | No foreign IDs, counts, cursors |
| SEC08 | Forged scope and proof | Reject before SQL |
| SEC09 | Missing snapshot | MISSING, never synthesized |
| SEC10 | Corrupt payload JSON | Integrity error |
| SEC11 | Incorrect SHA-256 | Explicit hash mismatch |
| SEC12 | Duplicate identity | Identical idempotent; changed conflict |
| SEC13 | Restart durability | Committed snapshot recoverable after reopen |
| SEC14 | Pagination stable and scoped | No gaps/duplicates under documented consistency contract |
| SEC15 | Legacy record without attestation | UNAVAILABLE |
| SEC16 | Manifest without project_id | Reject scoped save |
| SEC17 | Direct UPDATE/DELETE | Reject within approved trust boundary |
| SEC18 | Migration retry and old binary | Idempotent, no version downgrade |
| SEC19 | Partial source inventory | Overall PARTIAL |
| SEC20 | Secret/raw payload in list/log | Rejected/redacted |

**Additional mandatory pre-D1 evidence:** owner authority selected and trusted writer designated; collision scan plan approved; ownership historical eligibility rules approved; study identity and retention policy approved; schema/transaction/rollback reviewed; no duplicate persistence engine; acceptance matrix linked to original 25 W2.4 requirements. D1 is RED tests only after separate explicit authorization; D0.4 does not start D1.

## 9. Approval decisions requiring explicit authorization
| Decision | Approval choice | Current state |
|---|---|---|
| A01 | Select canonical owner authority, or authorize project-delivery owner table as canonical | **PENDING** |
| A02 | Single owner; no sharing; no transfer for v1, with collision/legacy exceptions handled manually | **PENDING** |
| A03 | Historical eligibility: require attested owner proof at record time, otherwise deny | **PENDING** |
| A04 | Authorize named trusted owner-attestation writer and audit governance | **PENDING** |
| A05 | Authorize additive snapshot table in existing Study Orchestrator DB | **PENDING** |
| A06 | Study identity unique per project and revision; project-less manifests excluded | **PENDING** |
| A07 | SHA-256 on write/read, append-only protection trust boundary, transaction/pagination consistency | **PENDING** |
| A08 | Interim no-auto-delete retention and future legal review owner/deadline | **PENDING** |
| A09 | No legacy guessed backfill; PARTIAL/UNAVAILABLE accepted for unverifiable sources | **PENDING** |
| A10 | Migration safety, read-only collision diagnostics, non-destructive rollback and no-downgrade | **PENDING** |

**Decision-maker sign-off required for each A01–A10.** No inferred consent from silence or the presence of this file. If any required decision is declined or unaddressed, architecture stays **APPROVAL BLOCKED** and D1 remains **NOT STARTED**.

## 10. Package disposition
**D0.4 APPROVAL PACKAGE READY**, not ARCHITECTURE APPROVED. This document packages implementable candidate contracts and the exact approval points. It does **not** certify existing production data, ownership history, external repository absence, or compliance retention rules. No production implementation, schema migration, RED tests, REST/MCP promotion, push, merge, deploy or publish.
