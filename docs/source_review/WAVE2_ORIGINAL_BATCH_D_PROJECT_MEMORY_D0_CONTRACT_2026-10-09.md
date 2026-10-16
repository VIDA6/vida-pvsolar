# Wave 2 Original Batch D — Project Memory — D0 Contract and Test Plan
Date: 2026-10-09
Status: **D0 COMPLETE (DOCUMENTATION ONLY) / D1 NOT STARTED / ARCHITECTURAL BLOCKER REQUIRES RESOLUTION**

## Authority
Read `ENTERPRISE_WAVE2_ENGINEERING_INTELLIGENCE_PLAN_2026-10-06.md` W2.4, Batch D and shared contracts, the verified 25-row `WAVE2_ORIGINAL_BATCH_D_PROJECT_MEMORY_GAP_AUDIT_2026-10-09.md`, and `CONTINUE_FROM_HERE.md`. The audit IDs D01–D25 are fixed and not replaced by a new scope.

## Minimal domain contract (proposed, NOT implemented)
`ProjectMemoryEvent`: immutable typed reference-only projection with `tenant_id`, `project_id`, `event_id` (stable authoritative event identity + namespaced source), `source_kind`, `source_object_id`, `source_event_id` (when source has one), `occurred_at` (timezone aware), `actor_id: optional`, `source_revision: optional`, `source_hash: optional`, `canonical_reference`, `provenance_state: VERIFIED | UNRESOLVED`, `unresolved_reasons`. No raw source payload, inferred actor, inferred approval, or invented timestamp/hash. Optional missing source fields remain explicit missing; do not claim VERIFIED unless relevant source link and hashes can be checked.

`ProjectMemoryIndex`: immutable, deterministic, project-scoped read model containing `tenant_id`, `project_id`, `events`, `unresolved_sources`, `source_snapshot_identity` where available. No independent memory truth, write authority, or persistent DB initially.

Proposed internal domain functions (no public REST/MCP):
- `build_project_memory_index(tenant_id, project_id, source_readers, canonical_project_scope)`
- `search_project_memory(index, *, source_kinds=None, source_object_id=None, start=None, end=None, limit=None)`
- `resolve_project_memory_source(event, *, authorized_source_reader)`

Index order: `occurred_at UTC ascending`, then `source_kind`, `source_object_id`, `source_event_id/event_id`. Replay idempotency by authoritative namespaced source event ID + immutable revision/hash, conflict fail-closed (same key/different content must not be silently deduped).

## Adapter inventory and constraints
- `app/services/project_delivery_storage.py`: scoped `list_twin_audit_events`, `list_asset_registry_audit_events`, `list_requirement_trace_audit_events`, `list_change_control_audit_events`, `list_cad_audit_events`, `list_visual_asset_audit_events`, revision reads and report revisions. Most listing methods require a known source object ID, not just tenant/project; an authorized canonical ID enumeration mechanism is needed.
- `app/platform/reproducibility.py`: `StudyManifest` and immutable `StudyManifestSnapshot`; no verified global project-scoped manifest snapshot list/store.
- `app/services/study_orchestrator_storage.py`: `list_revisions` requires orchestration identity.
- `app/services/commercial_lifecycle_storage.py`: `list_revisions(record_type, record_id)` requires known record ID; project-scoped all-history listing not verified.
- `app/services/support_storage.py`: `list_audit_events(ticket_id)` requires ticket ID; ticket/project/tenant canonical ownership binding must be proven, not inferred.
- `app/platform/graph.py` `KnowledgeGraph`: reuse for existing canonical reference relationships, **not** new traversal, ownership inference, or history reconstruction.
- Existing canonical evidence and `StudyManifestSnapshot` hashes: reuse; no new hashing/provenance universe.
- Storage: on-demand read-only projection first; no new DB or schema. Existing storage's per-domain immutable rows remain authoritative.

## Critical architectural blocker / stop gate
**A complete tenant/project-wide Project Memory cannot be safely guaranteed with the currently verified read APIs alone.** Several domains require specific source IDs for listing; studies lack a verified project-scoped persisted manifest index; support/CRM scope cannot be assumed from a ticket or record name. Guessing IDs, querying unscoped tables, adding an unauthorized database, or inventing tenant/project relationships would violate the roadmap.

**Required resolution before D1:** inspect the existing canonical Project/EngineeringPackage reference enumerators and actual DB schema/read APIs; select a proven authorized tenant/project-scoped source-ID enumeration strategy for all mandatory sources, or document explicit blocked/unsupported source coverage and obtain approval. For evidence sources, decide whether the roadmap means evidence-referenced historical events versus every evidence object; no synthetic evidence events. For optional support, require verified project ownership. This is a real coverage/security architecture decision, not permission to narrow 25 requirements.

## Acceptance mapping (all 25)
| Requirement | Proposed RED acceptance test | Required assertion |
|---|---|---|
| D01 | `test_cross_source_project_query` | multi-source query, project-only, filter |
| D02 | `test_index_reference_only_immutable` | no new source truth, no mutation |
| D03 | `test_lifecycle_source_adapter` | project lifecycle records |
| D04 | `test_study_revision_source_adapter` | StudyManifestSnapshot + study revisions |
| D05 | `test_controlled_change_source_adapter` | change-control audit/revisions |
| D06 | `test_evidence_source_adapter` | canonical evidence refs only |
| D07 | `test_review_decision_source_adapter` | explicit decision, no inference |
| D08 | `test_requirement_revision_source_adapter` | requirement audit/revisions |
| D09 | `test_issued_artifact_source_adapter` | actual issued state only |
| D10 | `test_commissioning_handover_source_adapter` | assessment/handoff |
| D11 | `test_support_reference_source_adapter` | only canonical project-bound tickets |
| D12 | `test_timestamp_required_aware` | reject naive/absent timestamps |
| D13 | `test_actor_source_explicit_optional` | actor absent != inferred |
| D14 | `test_tenant_project_scope` | scope mandatory below API |
| D15 | `test_event_identity_stable` | canonical event ID/dedup |
| D16 | `test_canonical_object_pointer` | source back-link |
| D17 | `test_revision_hash_integrity` | revision/hash source binding |
| D18 | `test_missing_history_not_synthesized` | unresolved vs fabricated |
| D19 | `test_approval_never_inferred` | decision evidence gate |
| D20 | `test_sensitive_metadata_rejected` | secret keys/payload minimization |
| D21 | `test_cross_source_chronological_reconstruction` | time then stable tie-break |
| D22 | `test_cross_tenant_access_denied` | deny-by-default |
| D23 | `test_index_immutable_history` | frozen record/no source mutation |
| D24 | `test_source_lookup_missing_or_tampered` | unresolved source/ref/hash |
| D25 | `test_idempotent_replay_dedup` | no duplicate events |

Test suite proposed: `tests/test_project_memory_contract.py`, `tests/test_project_memory_sources.py`, `tests/test_project_memory_timeline.py`, `tests/test_project_memory_provenance.py`, `tests/test_project_memory_security.py`, `tests/test_project_memory_integration.py`. Do not create these until the D0 architectural blocker is resolved; then record exact expected RED and subsequent GREEN runs. Existing tests are supporting evidence only, not replacement for these gates.

## Security and provenance rules
- Mandatory tenant/project scope in all memory queries and source reads, with ownership checked at the storage/service boundary.
- Unknown source, deleted source, missing source hash or mismatched revision => `UNRESOLVED`, never `VERIFIED` and never silently omitted as proof of completeness.
- Do not infer approvals, actor, timestamps, project relationships or canonical IDs.
- Never copy raw CRM/support/private payloads, secrets, API tokens or credential-shaped metadata into events or logs.
- Read-only operations cannot call source save/approval/update methods.
- Exact canonical back-link must resolve under the same tenant/project scope and verify original identity/revision/hash.
- Conflicting duplicate event IDs fail closed; identical replay deduplicates deterministically.

## Backward compatibility and execution controls
Preserve Part C and Engineering Change Intelligence, existing APIs, existing immutable storage formats, existing project truth and KnowledgeGraph. No REST/MCP/public plugin promotion; no push/merge/deploy/publish; no production mutation. Existing dirty WIP remains untouched.

## D0 evidence and continuation
Roadmap, gap audit, checkpoint and relevant storage/model source files were read. This phase is a **contract/test plan only**, so no pytest results exist for D0. The prior full suite 1647 passed is user-reported and does not validate Project Memory.

**D0 COMPLETE as planning documentation. STOP BEFORE D1** under the user's explicit rule to stop on architectural conflicts/unverifiable critical requirements. Next action: verify and resolve authorized cross-source project-scoped enumeration and StudyManifest persistence coverage, then create D1 RED tests. D1–D8 NOT STARTED.
