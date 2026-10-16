# Wave 2 Part C — Semantic Engineering Diff Repository Audit

Date: 2026-10-07
Status: AUDIT COMPLETE — IMPLEMENTATION NOT STARTED

## Mission boundary

Semantic Engineering Diff is a semantic interpretation layer over existing revision comparison, canonical identity, semantic hashing, and dependency impact. It is not a second Change Impact engine, KnowledgeGraph, stale-propagation implementation, approval workflow, or lifecycle system.

## Existing capability map

| Existing capability | Location | Part C reuse |
|---|---|---|
| Structural revision comparison | `app/platform/evidence.py::revision_diff(before, after)` | Mandatory structural diff source. Part C must call it and must not rebuild structural revision traversal. |
| Frozen revision snapshots | `app/platform/evidence.py::Revision`, `freeze_revision()` | Before/after raw payload hash, revision number, immutable payload JSON. |
| Canonical structured hashing | `app/platform/reproducibility.py::sha256_structured()`, `canonical_hash_json()` | Deterministic semantic hash after minimal domain-aware normalization. Key ordering is already canonicalized here. |
| Existing semantic payload conventions | `app/platform/requirement_traceability.py::RequirementTraceabilitySnapshot.semantic_payload()`; `app/platform/change_control.py::ChangeImpactAssessment.semantic_payload()` | Reuse project convention: remove representation-only metadata only when explicitly defined, sort only collections whose domain identity makes ordering irrelevant, then hash deterministic JSON. |
| Canonical graph identity | `app/platform/graph.py::Node.node_id`, `Node.type`, `Node.revision`, `Node.input_hash` | Subject identity/subject type/revision/hash source when a changed subject is graph-backed. |
| Dependency impact + staleness | `app/platform/graph.py::KnowledgeGraph.impact(changed_ids)` | Mandatory impact source for direct/transitive/stale dependents. No second BFS/DFS. |
| Change-control orchestration | `app/services/change_control.py::assess_construction_change()` | Remains separate. Part C may feed semantic changed IDs into existing change-control workflows later, but must not absorb approval/application policy. |
| Change-impact record model | `app/platform/change_control.py::ChangeImpactAssessment` | Existing downstream impact vocabulary and semantic-hash conventions; not replaced by Semantic Diff. |
| Requirement canonical IDs | `RequirementRecord.requirement_id`; `CanonicalRequirementIndex.by_id()` | Stable engineering identity for requirements. |
| Trace reference canonical IDs | `CanonicalTraceReference.reference_id`; `CanonicalTraceReferenceIndex.by_id()` | Stable identity for trace-linked INPUT/CALCULATION/RESULT/DRAWING/EQUIPMENT/TEST/EVIDENCE references. |
| Requirement trace revisions | `RequirementTraceabilitySnapshot.revision`, `supersedes_revision`, `semantic_hash()` | Existing revision/semantic meaning convention; Part C composes with it. |
| Deterministic service IDs | `app/services/change_control.py::_stable_id()`; `app/services/requirement_traceability.py::_stable_id()` | Existing convention for deterministic record IDs. Part C should not use list positions or labels as identity. |
| Study revision + content hash | `app/platform/reproducibility.py::StudyManifest`, `content_hash()`, `StudyRevisionPointer` | Existing revision hash/revision-lineage convention for study artifacts. |
| Existing revision/impact tests | `tests/test_change_control.py`, `tests/test_requirement_traceability.py`, `tests/test_reproducibility_contract.py` | Regression targets after each Part C stage. |
| Old unfinished Semantic Diff RED | `tests/test_semantic_engineering_diff.py` | No production implementation exists. Old expectations use `MODIFIED` and path-level item diffs, conflicting with current Part C contract. Preserve file for now; migrate it during false-positive/regression stage rather than treating it as a stable public API. |

## Stable/canonical subject identity observed in repository

Repository domain models use explicit stable identifiers, including:

- `component_id`
- `asset_id`
- `requirement_id`
- `reference_id`
- `calculation_id`
- `evidence_id`
- `node_id`
- `study_id`
- `traceability_id`
- other explicit `*_id` identifiers defined by strict models.

Part C must match subjects by repository-defined identity, never array index, display position, or mutable labels.

## Hash and normalization decisions

1. Raw/content hashes remain existing revision `payload_hash` values.
2. Semantic hashes will use existing `sha256_structured()` after minimal semantic normalization.
3. Dictionary key ordering is already representation-insensitive through existing canonical hash JSON.
4. Collections must NOT be blindly sorted.
5. Only collections of records with explicit stable IDs may be normalized as order-insensitive in the generic Part C layer.
6. Scalar lists and collections without stable identity remain order-sensitive unless a domain contract explicitly proves otherwise.
7. Revision counters are metadata for matching/history; revision-only changes must not create a semantic engineering change.
8. Display-label/formatting-only fields are ignored only when explicitly classified as representation metadata by the Part C normalization contract. Stable subject IDs remain identity.

## Part C C1 contract direction

New minimal production surface will be:

- `app/platform/semantic_diff.py`
  - request contract
  - semantic change/result models
- `app/services/semantic_diff.py`
  - semantic comparison orchestration

The service must:
1. call existing `revision_diff()`,
2. resolve stable subjects,
3. normalize semantic subject payloads using existing hashing infrastructure,
4. classify only ADDED / REMOVED / CHANGED,
5. call existing `KnowledgeGraph.impact()` for real semantic changes when a graph is supplied,
6. return existing graph impact concepts without reimplementing traversal.

No implementation begins until C1 RED tests are written and observed failing.
