# Vida EnergySystems Expert — Wave 2 Original Batch D: Project Memory Gap Audit
Date: 2026-10-09
Repository: `D:\vida-pvsolar`
**Audit only. No implementation, tests, production changes, or public promotion performed.**

## Authoritative requirement source and counting method
Source: `docs/source_review/ENTERPRISE_WAVE2_ENGINEERING_INTELLIGENCE_PLAN_2026-10-06.md`, section **W2.4 Project Memory** and section **Implementation order / Batch D**. The W2.4 wording is the basis of the **25 atomic requirements** below:
- 2 core goals (queryable unified history; immutable reference index);
- 9 enumerated event sources (including support where relevant);
- 6 required event properties;
- 3 explicit prohibitions;
- 5 initial test gates.

Classification is for **Project Memory itself**, not for a similar pre-existing subsystem. A tested per-domain audit implementation is `PARTIALLY_IMPLEMENTED` until it is connected to and tested through Project Memory. `IMPLEMENTED_AND_TESTED` requires an actual Project Memory behavior with a relevant test. `BLOCKED` means a demonstrated external hard blocker, not merely missing engineering. `NOT_VERIFIABLE` means evidence inaccessible/ambiguous; absence from inspected code inventory alone is treated cautiously.

**Results: 0 IMPLEMENTED_AND_TESTED; 22 PARTIALLY_IMPLEMENTED; 3 NOT_IMPLEMENTED; 0 BLOCKED; 0 NOT_VERIFIABLE.**
**Strict completion = 0 / 25 = 0%.** This measures end-to-end Project Memory requirement completion, **not** reusable foundation maturity. 22/25 requirements have adjacent or partial foundations; this is **not** an 88% completed Project Memory. The 25-item decomposition is an explicit audit counting convention, not a claim that the roadmap itself assigned weights.

## Requirement → code → test traceability matrix

| ID | Original W2.4 requirement (atomic interpretation) | Classification | Existing code evidence / gap | Existing test evidence / gap |
|---|---|---|---|---|
| D01 | Queryable project-wide historical memory | `NOT_IMPLEMENTED` | No ProjectMemoryIndex/query service found in inspected platform/services/test inventories; per-domain list APIs are not a unified project query | No Project Memory query test |
| D02 | Immutable index over canonical history, not new truth store | `PARTIALLY_IMPLEMENTED` | project_delivery_storage.py save_twin_revision:139 and list_twin_audit_events:334; domain immutable audit exists, unified reference-only index absent | test_digital_project_twin.py:355; test_change_control.py:180 |
| D03 | Project lifecycle event source | `PARTIALLY_IMPLEMENTED` | commercial_lifecycle_storage.py save_revision:52, list_revisions:102; project_delivery_storage.py commissioning/handoff:64,93; no memory adapter | test_commercial_lifecycle.py:185; test_project_delivery.py:206 |
| D04 | Study revisions event source | `PARTIALLY_IMPLEMENTED` | reproducibility.py StudyManifest:288, StudyManifestSnapshot:369; study_orchestrator_storage.py; no project-memory study event adapter | test_reproducibility_contract.py:252; test_business_flow_end_to_end.py:181-214 |
| D05 | Controlled changes event source | `PARTIALLY_IMPLEMENTED` | project_delivery_storage.py save_construction_change_revision:826, list_change_control_audit_events:983 | test_change_control.py:180-242 |
| D06 | Evidence event source | `PARTIALLY_IMPLEMENTED` | reproducibility.py ValidationEvidenceReference:271; evidence.py CanonicalEvidence; no evidence-event memory adapter | test_reproducibility_contract.py:294-324; test_evidence_confidence_normalization.py |
| D07 | Review decisions event source | `PARTIALLY_IMPLEMENTED` | commercial_lifecycle_storage.py REVIEW revisions; explicit review approvals in commercial_lifecycle.py | test_commercial_lifecycle.py:61,185 |
| D08 | Requirement/compliance revisions event source | `PARTIALLY_IMPLEMENTED` | project_delivery_storage.py save_requirement_trace_revision:599, list_requirement_trace_audit_events:763 | test_requirement_traceability.py:364-445 |
| D09 | Issued artifacts event source | `PARTIALLY_IMPLEMENTED` | project_delivery_storage.py save_cad_revision:1016, save_visual_asset_revision:1222, save_report_revision:1442; no unified issued-artifact adapter | test_digital_project_twin.py; test_release_provenance.py (adjacent, not memory coverage) |
| D10 | Commissioning/handover event source | `PARTIALLY_IMPLEMENTED` | project_delivery_storage.py save_commissioning_assessment:64, save_support_handoff:93; lifecycle_records.py HandoverRecord:150 | test_project_delivery.py:126,206 |
| D11 | Support references where relevant | `PARTIALLY_IMPLEMENTED` | support_storage.py list_audit_events:278 and list_messages:235; ticket ID not yet mapped to canonical project-memory reference | test_support_core.py:30,58 |
| D12 | Timestamped events | `PARTIALLY_IMPLEMENTED` | change_control.py ChangeControlAuditEvent:81; requirement_traceability.py RequirementTraceAuditEvent:179; support_storage.py occurred_at; no unified memory timestamp contract | test_change_control.py:180; test_support_core.py:30 |
| D13 | Actor/source identified when available | `PARTIALLY_IMPLEMENTED` | project_delivery_storage.py save_twin_revision:139 requires actor_id; support_storage.py _audit:57 actor_id; no unified provenance projection | test_digital_project_twin.py:355; test_support_core.py:30 |
| D14 | Tenant/project scoped memory | `PARTIALLY_IMPLEMENTED` | project_delivery_storage.py list_twin_audit_events:334 scoped by tenant_id/project_id; support/CRM records do not prove unified scope | test_change_control.py:243; test_requirement_traceability.py:446 |
| D15 | Immutable event identity | `PARTIALLY_IMPLEMENTED` | project_delivery_storage.py _audit_id:131 deterministic for Twin; CRM/support audit UUIDs; unified stable identity/dedup contract missing | test_digital_project_twin.py:355; test_change_control.py:180 |
| D16 | Canonical object references | `PARTIALLY_IMPLEMENTED` | digital_twin.py CanonicalTwinReference:64; requirement_traceability.py CanonicalTraceReference:54; no cross-domain memory back-link resolver | test_digital_project_twin.py:183,213; test_requirement_traceability.py:167,212 |
| D17 | Revision/hash references | `PARTIALLY_IMPLEMENTED` | reproducibility.py StudyManifestSnapshot:369; project_delivery_storage.py canonical payload hashing:45; no all-source memory projection | test_reproducibility_contract.py:252; test_change_control.py:166 |
| D18 | No synthesized missing historical events | `PARTIALLY_IMPLEMENTED` | Existing domain writes are explicit; no Project Memory projector exists to verify fail-closed missing-event behavior | test_commercial_lifecycle.py:61; no memory-specific negative test |
| D19 | No inferred human approvals | `PARTIALLY_IMPLEMENTED` | commercial_lifecycle.py explicit review evidence; digital_twin.py explicit lifecycle reference requirements; no Project Memory approval non-inference test | test_commercial_lifecycle.py:61; test_digital_project_twin.py:228 |
| D20 | No secrets/raw private payload copies | `PARTIALLY_IMPLEMENTED` | reproducibility.py safe_tree + StudyPackageIndex:408 reference-only design; no Project Memory redaction/secret regression | test_reproducibility_contract.py:294,312 |
| D21 | Chronological reconstruction test gate | `NOT_IMPLEMENTED` | Per-domain ordered history exists, but no cross-source project timeline/reconstruction operation located | No Project Memory chronological reconstruction test |
| D22 | Tenant isolation test gate | `PARTIALLY_IMPLEMENTED` | project_delivery_storage.py scoped reads; cross-tenant tests in change-control/requirement trace; no unified memory tenant-isolation test | test_change_control.py:243; test_requirement_traceability.py:446 |
| D23 | Immutable history test gate | `PARTIALLY_IMPLEMENTED` | Per-domain immutable revision/audit tests; no Project Memory index immutability test | test_change_control.py:180; test_commercial_lifecycle.py:185 |
| D24 | Exact canonical-reference back-links test gate | `NOT_IMPLEMENTED` | Canonical reference contracts exist but no Project Memory event-to-source resolution verification located | No Project Memory back-link test |
| D25 | No duplicate events on idempotent replay test gate | `PARTIALLY_IMPLEMENTED` | Domain save idempotency present in project_delivery_storage.py and commercial_lifecycle_storage.py; no cross-source index replay test | test_digital_project_twin.py:355; test_commercial_lifecycle.py:185 |

## Scope and evidence limitations
This was a **static, read-only audit** through the connected filesystem. The named files and test definitions were inspected; **no new pytest run was performed**. Existing full-suite baseline (1647 passed / 7 skipped / 18 warnings / 204.12s) is **user-reported** and does not establish Project Memory behavior absent from the tests. The directory inventory did not show `project_memory.py` or dedicated `test_project_memory.py`; a different naming scheme or code in uninspected locations is possible. Therefore the classifications reflect **inspected implementation evidence**, not a proof that no equivalent code could exist anywhere. In particular, no complete Project Memory cross-domain index/query/adapter test was verified.

## Actual reusable infrastructure and strict boundaries
1. **Canonical project and lifecycle:** existing Project truth, `commercial_lifecycle_storage.py`, `project_delivery_storage.py`, Digital Project Twin and Asset Registry. Reuse their scoped read APIs and immutable revision/audit records. Do not create a second Project model or write duplicate event facts.
2. **Change/requirements:** existing construction-change revisions/audit, Requirement Traceability revisions/audit, Part C semantic diff and Part D Engineering Change Intelligence. Memory must index recorded facts, never re-run revision_diff, semantic diff, graph impact or change decisions.
3. **Studies/evidence:** `StudyManifest`, `StudyManifestSnapshot`, `DatasetManifest`, `EngineSnapshot`, `CanonicalEvidence`, structured SHA-256, EngineeringTrace/Explanation. Store stable source identifiers, revision/hash and minimal permitted metadata, not private payloads.
4. **Storage:** use existing project-delivery SQLite/revision infrastructure or a thin read-only query projection over it, **not** a new persistence engine/database. Existing CRM/support storage has different scope semantics and must be joined only through validated canonical project references.
5. **KnowledgeGraph:** use canonical references and existing graph semantics for optional lookup; Project Memory must not create a graph, infer edges or traverse to invent historical causality.

## Missing functionality / risks
- No verified single tenant/project-scoped **chronological, queryable ProjectMemoryIndex** over all canonical sources.
- No verified source adapters/projection for the nine source categories with explicit optional/missing-source handling.
- No uniform event contract that combines stable event ID, actor/source, time, tenant/project, canonical source pointer, revision/hash and source type without raw payload duplication.
- No verified exact back-link resolution from indexed event to canonical stored revision/artifact/evidence.
- No Project Memory-specific fail-closed checks for cross-tenant references, absent actor, false approvals, secret-shaped metadata or replay deduplication.
- Some older storage paths are scoped by ticket/record rather than tenant/project; **do not infer tenancy** by matching display names or ticket IDs.
- Issued artifact revisions exist, but 'issued' state must be sourced from actual lifecycle state, not inferred from the mere existence of a CAD/report revision.
- Existing per-domain event IDs use both deterministic hashes and UUIDs. Memory projection must derive stable dedup keys from authoritative persisted event identity and source identity, not synthesize replacement event facts.

## Does Project Memory block original Batch E (Reproduce Study)?
**Not a hard technical prerequisite under the authoritative roadmap.** W2.5 explicitly specifies `StudyManifest`/revision resolution, dataset/artifact/hash verification, allowed engine versions, isolated replay, deterministic execution, result comparison and `ReproductionRecord`. None of these phases explicitly requires a ProjectMemoryIndex. Existing `StudyManifestSnapshot`, dataset/hash/engine references and orchestration/verification contracts already provide a viable bounded replay foundation.

**Optional/conditional dependency:** If a future Reproduce Study requirement demands reconstructing an arbitrary historical project decision timeline or finding manifests through cross-domain historical event search, Project Memory becomes a prerequisite for **that discovery feature**, not for deterministic replay from an explicit immutable manifest ID/revision. Batch E must not invent an index to work around missing Project Memory.

**Sequencing recommendation:** finish minimal Project Memory Batch D for roadmap fidelity, but it is architecturally permissible to scope Batch E first to explicit-manifest replay if separately approved. No implicit approval for either implementation.

## Minimal implementation proposal (not authorized)
- **D0:** freeze the 25 requirement IDs and establish RED tests for missing unified behavior.
- **D1:** small typed `ProjectMemoryEvent` and `ProjectMemoryIndex` **reference projection** contract, no new source-of-truth event store; scoped tenant/project and deterministic event identity.
- **D2:** read-only adapters to existing project-delivery lifecycle, change, Twin, asset, requirement and issued-artifact revision/audit APIs.
- **D3:** add StudyManifest/revision/evidence/review/commissioning/support reference adapters only where canonical source links are demonstrably resolvable; mark unsupported sources explicitly, no fabrication.
- **D4:** deterministic chronology and query by project, time, event kind, canonical ID; stable ordering/tie-breakers, pagination as necessary.
- **D5:** exact canonical back-link resolver and revision/hash verification; unresolved links fail closed, never reconstruct facts.
- **D6:** security: tenant/project ownership, actor/source handling, no inferred approvals, no raw payload/secrets, no cross-tenant ticket joins.
- **D7:** idempotent replay, immutability, no duplicate events, integration and adjacent-regression gates.
- **D8:** full pytest and final evidence/registry maturity decision only after successful tests and explicit approval. No REST/MCP/public promotion.

**Design decision to confirm before implementation:** choose on-demand reference-only projection versus a persisted index in the existing project-delivery store. Prefer on-demand first unless measured query needs prove a persistent projection necessary. Neither choice authorizes a new persistence universe.

## Recommended exact next phase
**ORIGINAL WAVE 2 BATCH D — PROJECT MEMORY — D0 CONTRACT/TEST PLANNING (APPROVAL GATE).**
Audit complete; implementation **NOT STARTED**. Require explicit user authorization before any D1 code/tests. Keep Part C and Engineering Change Intelligence closed; keep original Batch E at DISCOVERY ONLY.

## Operational controls
No duplicate memory/persistence/orchestration/provenance engine; no breaking API changes; no REST/MCP promotion; no push/merge/deploy/publish; preserve dirty WIP; no production mutation.
