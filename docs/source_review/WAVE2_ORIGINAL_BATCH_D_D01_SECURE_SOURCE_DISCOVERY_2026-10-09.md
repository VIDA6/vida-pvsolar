# VIDA — Wave 2 Original Batch D — D0.1 Secure Historical Source Discovery
Date: 2026-10-09
Repository: `D:\vida-pvsolar`
Status: **D0.1 BLOCKED / ARCHITECTURAL DECISION REQUIRED**
Execution: **READ-ONLY AUDIT + DESIGN. No production implementation or pytest execution.**

## Authority and scope
Reviewed D0 contract `WAVE2_ORIGINAL_BATCH_D_PROJECT_MEMORY_D0_CONTRACT_2026-10-09.md`, 25-row gap audit `WAVE2_ORIGINAL_BATCH_D_PROJECT_MEMORY_GAP_AUDIT_2026-10-09.md`, `CONTINUE_FROM_HERE.md`, existing repository source/storage, SQL schemas, security helper and tests. Original W2.4 event sources remain authoritative. This inventory subdivides source families for security analysis; it does not change the original 25 requirements.

The classification `DISCOVERABLE_AND_AUTHORIZED` requires both authorized tenant/project-scoped ID enumeration **and** verified source linkage, not merely a SQL project index. `DISCOVERABLE_WITH_GAPS` means a project field/index exists but authorization, tenant linkage or repository query contract is missing. `ID_ONLY_ACCESS` means read requires known object ID. `NO_VERIFIED_PROJECT_RELATIONSHIP` means no secure canonical join. `NOT_SUPPORTED` means no verified persisted discoverable source. Source status PARTIAL/UNAVAILABLE is **never COMPLETE**.

## 1. Source-by-source discovery matrix
Columns explicitly address: tenant field; project field; verified relationship; discovery classification; server-side authorization; all-ID enumeration; pagination/order; immutable revisions/hashes; source back-link; inventory completeness; exact references.

| Source | Tenant stored? | Project stored? | Tenant/project relationship | Class | Authorization | All IDs | Pagination/order | Revisions/hashes | Source back-link | Coverage | Code |
|---|---|---|---|---|---|---|---|---|---|---|---|
| S01 Digital Project Twin revisions/audit | YES | YES | YES: same-row composite | `ID_ONLY_ACCESS` | No principal at storage read; wrapper required | No all-ID public repository enumerator; indexed SQL feasible | Per-ID revision/event ordering; no pagination | Revision payload/hash and audit before/after hashes | get_twin_revision and audit | **PARTIAL** | app/sql/project_delivery.sql:34-73; app/services/project_delivery_storage.py:139,271,291,334 |
| S02 Asset Registry revisions/audit | YES | YES | YES | `ID_ONLY_ACCESS` | Wrapper required | No project-wide ID listing method | Per-ID ordering; no pagination | Revision and audit hashes | get_asset_registry_revision | **PARTIAL** | app/sql/project_delivery.sql:75-109; app/services/project_delivery_storage.py:388,499,522,545 |
| S03 Requirement traceability revisions/audit | YES | YES | YES | `ID_ONLY_ACCESS` | Wrapper required | No project-wide ID listing method | Per-ID ordering; no pagination | Revision and audit hashes | get_requirement_trace_revision | **PARTIAL** | app/sql/project_delivery.sql:111-147; app/services/project_delivery_storage.py:599,717,740,763 |
| S04 Controlled construction change and impact | YES | YES | YES | `ID_ONLY_ACCESS` | Wrapper required | No project-wide change IDs method | Per-ID ordering; no pagination | Revision/hash/audit available | get_construction_change_revision | **PARTIAL** | app/sql/project_delivery.sql:149-207; app/services/project_delivery_storage.py:796,826,940,960,983 |
| S05 CAD and visual asset revisions/audit | YES | YES | YES | `ID_ONLY_ACCESS` | Wrapper required | No project-wide ID enumerator | Per-ID ordering; no pagination | Hash semantics vary by source; validate canonical fields | get_cad_revision / get_visual_asset_revision | **PARTIAL** | app/sql/project_delivery.sql; app/services/project_delivery_storage.py:1016,1146,1166,1189,1222,1356,1376,1399 |
| S06 Engineering report revisions/audit | YES | YES | YES | `ID_ONLY_ACCESS` | Wrapper required | No project-wide ID enumerator | Per-ID ordering; no pagination | Payload hash and audit hash | get_report_revision | **PARTIAL** | app/sql/project_delivery.sql; app/services/project_delivery_storage.py:1432,1442,1571,1595 |
| S07 Commissioning and handover | NO | YES | NO: project only | `DISCOVERABLE_WITH_GAPS` | Tenant/project binding external and must be verified | SQL indexed project ID, no public list method | Project/time index; no page contract | Stored payload hash, immutable semantics need verification | source assessment/handoff IDs | **PARTIAL** | app/sql/project_delivery.sql:8-32; app/services/project_delivery_storage.py:64,93 |
| S08 Commercial lifecycle review/proposal/activation | NO | YES | NO: project only | `DISCOVERABLE_WITH_GAPS` | No tenant on rows; project grant alone not verified tenant mapping | Indexed project column; public list requires type+record ID | Per-ID revisions; no page contract | payload_hash and revisions | list_revisions(type,id) | **PARTIAL** | app/sql/commercial_lifecycle.sql:8-25; app/services/commercial_lifecycle_storage.py:52,102 |
| S09 Study orchestration revisions | NO | YES | NO: project only | `DISCOVERABLE_WITH_GAPS` | No tenant on rows; ownership mapping external | Indexed project ID; public get/list require orchestration ID | Per-ID revision ordering; no page contract | payload_hash/revision stored | get_latest/list_revisions | **PARTIAL** | app/sql/study_orchestrator.sql:8-26; app/services/study_orchestrator_storage.py:53,90,106 |
| S10 StudyManifestSnapshot | NO (model) | Manifest project_id OPTIONAL | NO verified tenant relation | `NOT_SUPPORTED` | No tenant/project authorization or persisted snapshot repository verified | No verified persisted snapshot enumeration | No pagination/retrieval repository | Frozen typed model + verified content hash | In-memory snapshot object only; JSON serialization possible | **UNAVAILABLE** | app/platform/reproducibility.py:288-318,369-405; tests/test_reproducibility_contract.py:252-275 |
| S11 Canonical evidence references | Source dependent | Source dependent | NOT VERIFIED globally | `NO_VERIFIED_PROJECT_RELATIONSHIP` | Only parent authorized source may grant context | No global project-scoped evidence event inventory verified | Unknown | Evidence hashes/references in manifests/records | Parent source refs only | **UNAVAILABLE/PARTIAL** | app/platform/reproducibility.py:271-282,442-483; app/platform/evidence.py |
| S12 CRM records and audit | NO | YES (record optional) | NO verified tenant relation | `DISCOVERABLE_WITH_GAPS` | list_records has no principal/tenant/project filter | Global paged records; prohibited for project discovery | created_at DESC,record_id ASC; offset paging | Audit before/after hashes, record mutable | get_record and subject audit | **PARTIAL** | app/sql/crm.sql:8-62; app/services/crm_storage.py:218,238-265,309 |
| S13 Support tickets/messages/audit | NO | NO: subject_type+subject_id only | NO verified canonical project relation | `NO_VERIFIED_PROJECT_RELATIONSHIP` | list_tickets has no tenant/project auth | Global status pagination only; unsafe as project enumerator | created_at DESC,ticket_id ASC; offset paging | Audit hashes; no ticket immutable revision | get_ticket/list_messages/list_audit_events by ID | **UNAVAILABLE** | app/sql/support.sql:8-63; app/services/support_storage.py:150-186,235,278 |
| S14 Technical intake revisions | NO | YES | NO: project only | `DISCOVERABLE_WITH_GAPS` | No tenant in persisted row | Project index not verified; per-ID reads | Per-ID revision ordering; no page contract | revision and payload hash | get_latest/list_revisions | **PARTIAL** | app/services/technical_intake_storage.py:52,84,97 |

**Finding:** none of the inspected historical source families meets the full `DISCOVERABLE_AND_AUTHORIZED` bar through a verified end-to-end repository API. This does **not** mean the underlying SQL cannot be queried safely; many tables have strong composite tenant/project indexes, but the authorized all-ID discovery interface is absent.

## 2. Authorization boundary
`app/services/enterprise_security.py:11-20` implements `authorize_enterprise_resource(principal, tenant_id, project_id)`, requiring BOTH `Principal.has_resource("tenant", tenant_id)` and `has_resource("project", project_id)`. `:39-54` implements `authorize_enterprise_record` and refuses missing tenant/project. `tests/test_enterprise_security.py:88-105` verifies grant denial for missing resources, and tests cover tenant mismatch.

**Critical distinction:** the presence of both grants does not prove that a particular project row is owned by the requested tenant if the underlying row lacks `tenant_id`. For composite-scoped project-delivery rows, use the stored `tenant_id,project_id` predicate and resource authorization. For project-only commercial/study/handover rows, a canonical tenant/project ownership mapping must be resolved from authoritative Project truth and verified for each source; an untrusted user-supplied project ID, guessed join, or text match is insufficient. `app/services/project_delivery_storage.py` uses scoped SQL but its methods generally do not accept a `Principal`; the secure memory facade must enforce authorization before any repository query and verify returned records.

**Do not use** global `support_storage.list_tickets` or `crm_storage.list_records` and then filter tenant/project in application memory: both list methods paginate unscoped source rows; such scanning leaks or omits records and cannot prove complete inventory.

## 3. StudyManifestSnapshot persistence audit
Source: `app/platform/reproducibility.py:288-318,369-405`; tests: `tests/test_reproducibility_contract.py:252-275`.

| Property | Result | Evidence |
|---|---|---|
| IN_MEMORY | **SUPPORTED** | `freeze_study_manifest()` constructs and returns typed `StudyManifestSnapshot` |
| PERSISTENT | **NOT VERIFIED** | No snapshot-specific persistent save/get/list repository found in inspected storage modules/SQL; serializable payload alone does not prove durable write |
| IMMUTABLE | **SUPPORTED (object contract)** | frozen Pydantic model, only ISSUED/APPROVED snapshots allowed; revision/study identity verified |
| CONTENT_ADDRESSED | **PARTIAL** | `payload_hash` SHA-256 is checked against canonical manifest content, but no hash-addressed durable storage/retrieval interface verified |
| UNKNOWN | **Durability, restart survival, enumeration, ownership mapping** | snapshot has `study_id`, `revision`, `payload_json`, `payload_hash`, `snapshot_at`, but **no tenant_id**, and project_id only inside manifest payload and is optional |

The source validator checks manifest identity and hash (`:379-389`). It does not guarantee disk persistence or a tenant ownership claim. Tests demonstrate immutability/hash behavior but **not** process-restart durability. No evidence permits declaring persistent/tenant-scoped snapshot discovery complete.

## 4. Database, pagination and ordering constraints
- `app/sql/project_delivery.sql`: composite `tenant_id,project_id` fields and indexes exist for Twin, Asset Registry, Requirement Trace, Change Control, CAD, Visual Assets and Reports. Their current service list methods typically require known object IDs and have no page/limit interface.
- `app/sql/commercial_lifecycle.sql:8-25` and `app/sql/study_orchestrator.sql:8-26`: `project_id` indexed; `tenant_id` absent; per-ID history is available but all-ID project listing is not exposed.
- `app/sql/support.sql:8-63`: ticket has `subject_type,subject_id`, no tenant/project columns; audit keyed to ticket ID. Project ownership must be proven through a canonical authoritative link, not interpreted from free-form subject.
- `app/sql/crm.sql:8-62`: `project_id` may be present, no tenant; list API is global and paged without project predicate.
- Existing offset pagination for CRM/support is deterministic only for a stable snapshot. Concurrent writes can cause missing/repeated rows; for history use stable `(occurred_at, source_type, source_id, event_id)` keyset cursor with explicit snapshot/watermark where available, plus deterministic tie-breakers.
- SQL indexes do not establish business authorization. Repository methods must take or be wrapped with validated principal/tenant/project scope; never enumerate a whole DB and filter afterward.

## 5. Missing capabilities / unresolved architectural risks
1. Verified canonical **Project-to-Tenant ownership authority** for project-only storage and proof it covers historical revisions.
2. Internal, scope-checked, project-wide ID enumeration for existing composite-scoped tables; deterministic pagination and a completion marker.
3. Read-only enumerators for commercial/study/commissioning/handover with verified tenant/project join, or explicit UNAVAILABLE until mapping exists.
4. A verified persistent immutable `StudyManifestSnapshot` repository (or authoritative existing study package index) with restart-safe get/list and tenant/project ownership; do not create a new DB.
5. Canonical project ownership of support tickets and CRM evidence. Unmapped sources must remain UNAVAILABLE and not silently disappear.
6. Stable watermark/cursor semantics, immutable source event identity, hash and revision verification, and explicit partial/unavailable reason codes.
7. A trusted source registry with per-source status and audit-friendly completeness accounting; no fabricated historical events for absent sources.

## 6. Minimal proposed internal read-only interfaces (NOT implemented)
```python
authorize_enterprise_resource(principal, tenant_id=tenant_id, project_id=project_id)  # existing
resolve_canonical_project_ownership(principal, tenant_id, project_id) -> VerifiedProjectScope
list_source_ids(scope: VerifiedProjectScope, source_kind: SourceKind,
                *, cursor: str | None, limit: int) -> DiscoveryPage
resolve_source_revision(scope: VerifiedProjectScope, source_kind: SourceKind,
                        source_id: str, revision: int | None) -> SourceReferenceResult
discover_project_memory_sources(scope: VerifiedProjectScope,
                                *, cursor: str | None, limit: int) -> DiscoveryInventory
```
`DiscoveryPage`: immutable `source_ids`, `next_cursor`, `snapshot_watermark`, `status=COMPLETE|PARTIAL|UNAVAILABLE`, `reason_codes`, `source_kind`. `DiscoveryInventory`: per-source status + counts + missing/unsupported reasons; global status COMPLETE **only** if all mandatory sources are complete. An empty page is not proof of no history when a source is UNAVAILABLE.

Implementation preference: small authorized SQL SELECT wrappers over **existing tables/indexes** (composite-scoped tables first), no schema/database changes until a concrete need is proven. Project-only sources must use a proven tenant/project ownership binding before their SELECT. Unknown links and mismatched tenant/project/hash fail closed; do not write events or infer relationships.

## 7. Security acceptance tests (proposed, not executed)
- Principal lacking tenant grant: deny before querying.
- Principal lacking project grant: deny before querying.
- Project-only record with missing/contradictory canonical tenant ownership: UNAVAILABLE, no record ID leakage.
- Same project_id in two tenants: return only exact composite-scoped tenant rows.
- Unauthorized support ticket and unscoped CRM: no global scans; source UNAVAILABLE.
- Stable keyset pagination: no gaps/duplicates for stable watermark and tie-breakers; concurrent inserts handled explicitly.
- Same event ID with conflicting hashes: fail closed; idempotent identical replay deduplicated.
- Missing/deleted original revision: UNRESOLVED with reason, no fabricated source.
- Snapshot hash mismatch: reject; snapshot without tenant/project ownership: cannot be project-discovered.
- Secret-shaped metadata/raw private payload never included in discovery results or logs.
- Partial source list must force overall PARTIAL, never COMPLETE.
- Read-only discovery: no INSERT/UPDATE/DELETE, no writes to production DB.
- Full original 25-row requirement acceptance tests remain mandatory for D1–D8.

## 8. Decision and continuation
**D0.1 BLOCKED / ARCHITECTURAL DECISION REQUIRED.** The safe, complete discovery contract cannot yet be demonstrated for mandatory study snapshots and project-only histories. Some composite-scoped project-delivery sources can be made discoverable with minimal authorized SELECT wrappers, but this does not close the original roadmap requirements.

**Required decisions:** (A) identify authoritative tenant/project ownership for project-only historical sources; (B) establish whether a durable canonical StudyManifestSnapshot store already exists, and if not approve a minimal extension of existing storage rather than a parallel engine; (C) define canonical support-project linkage or mark support conditional/unavailable; (D) agree that all-source completeness is never asserted while mandatory source inventory is PARTIAL/UNAVAILABLE.

**Do not start D1** until the critical ownership/persistence requirements are resolved and documented. D1–D8 remain NOT STARTED. No tests run in D0.1; this is source audit only.
