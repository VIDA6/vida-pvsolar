# Digital Project Twin Architecture

Date: 2026-10-05
Status: IMPLEMENTATION_WRITTEN / TARGETED_TESTS_PENDING

## Purpose

Digital Project Twin is a revisioned reference/index layer over canonical Vida project truth.
It does not duplicate engineering payloads.

## Canonical identity

The Twin preserves and reuses:
- tenant_id
- project_id
- site_id
- optional study_id
- activation_id
- canonical asset/document/drawing/report/revision references

Project creation is compatible with the existing Project Activation lifecycle.
A Twin is created only from an ACTIVE ProjectActivation with matching project identity.

## Lifecycle

States:
1. DESIGN
2. APPROVED_DESIGN
3. ISSUED_FOR_CONSTRUCTION
4. AS_BUILT
5. CURRENT_OPERATIONAL_STATE

Transitions are explicit and sequential.
No lifecycle promotion is inferred.

APPROVED_DESIGN requires an explicit canonical approved-design revision plus evidence.
ISSUED_FOR_CONSTRUCTION requires an explicit canonical IFC revision plus evidence.
AS_BUILT requires an explicit canonical as-built revision plus evidence.
CURRENT_OPERATIONAL_STATE requires an explicit canonical operational revision plus evidence.

## Canonical reference index

CanonicalTwinIndex is an explicit resolver boundary.
Unknown references fail closed.
Cross-tenant, cross-project, cross-site and incompatible study references fail closed.
Layer references are validated against the index.

## Immutability and hashing

Each Twin revision has:
- revision
- supersedes_revision
- deterministic semantic serialization
- SHA-256 semantic hash

Timestamps are excluded from the semantic hash.
Layer ordering and reference ordering are normalized before hashing.

Historical revisions are immutable in persistence.
Same identity/revision with a different semantic hash is rejected.

## Persistence

No second persistence subsystem was created.

Digital Project Twin tables were added to the existing project-delivery SQLite store:
- digital_project_twin_revision
- digital_project_twin_audit

All Twin reads are scoped by tenant_id + project_id + twin_id.
The project-delivery schema moves from 1.0/1 to 1.1/2.

Persistence also enforces:
- first persisted revision must be DESIGN
- previous revision must exist
- canonical site/study/activation context is immutable across revisions
- persisted lifecycle transitions must follow the explicit state sequence

## Audit

Every newly persisted revision creates a deterministic audit event with:
- actor
- from/to lifecycle state
- before/after semantic hashes
- tenant/project/twin/revision
- timestamp

Idempotent replay of the same revision/hash does not create a duplicate audit event.

## API and MCP boundary

No REST or MCP Twin surface is exposed in this phase.

Promotion is blocked until:
- domain tests pass
- persistence tests pass
- tenant/security tests pass
- targeted regression passes

## Dependency graph boundary

No EnterpriseDependencyGraph exists.

After targeted Twin tests are green, Twin references may be added to the existing:
app/platform/graph.py::KnowledgeGraph

That integration must extend canonical NodeType/EdgeType semantics rather than create a parallel graph.

## Files added/changed

Added:
- app/platform/digital_twin.py
- app/services/digital_twin.py
- tests/test_digital_project_twin.py
- docs/source_review/DIGITAL_PROJECT_TWIN_ARCHITECTURE.md

Changed:
- app/sql/project_delivery.sql
- app/services/project_delivery_storage.py
- tests/test_project_delivery.py

## Required next action

Run the targeted Digital Project Twin test set and relevant Project Delivery regression.
Do not start KnowledgeGraph integration until those tests are green.


## KnowledgeGraph integration

Status: IMPLEMENTATION_WRITTEN / REGRESSION_PENDING

Digital Project Twin now integrates into the existing app/platform/graph.py::KnowledgeGraph.

Changes:
- NodeType extended with STUDY, ASSET, DOCUMENT, DRAWING, EVIDENCE, COMMISSIONING, PROPOSAL, QUOTE and DIGITAL_TWIN.
- No second dependency graph was created.
- integrate_twin_with_knowledge_graph() validates all Twin references against CanonicalTwinIndex.
- Existing matching graph nodes are reused.
- Explicit revision/hash conflicts fail closed.
- The Twin node uses twin.revision plus twin.semantic_hash().
- The Twin DEPENDS_ON canonical project/site/study/layer/lifecycle/evidence references.
- KnowledgeGraph impact propagation therefore marks the Twin stale when a referenced canonical object changes.

Targeted graph tests added:
- Twin node and canonical reference insertion
- existing node reuse without duplication
- canonical-reference change -> Twin stale
- trace from Twin -> canonical references
- explicit reference revision mismatch rejection
- existing Twin semantic conflict rejection

No REST/MCP/capability-registry promotion has occurred.
