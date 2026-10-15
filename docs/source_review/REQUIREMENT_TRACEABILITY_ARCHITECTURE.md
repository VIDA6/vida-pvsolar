# Requirement Traceability / Compliance Matrix Semantic Merge

Date: 2026-10-05
Status: IMPLEMENTATION_WRITTEN / TARGETED_TESTS_PENDING

## Canonical truth

app/platform/professional.py::RequirementRecord remains canonical for:
- requirement_id
- source / source_revision
- requirement statement
- discipline / priority
- verification method
- compliance status
- canonical compliance evidence
- result / comments

The traceability layer does not duplicate statement, source or status.

## New traceability layer

app/platform/requirement_traceability.py:
- CanonicalRequirementIndex
- CanonicalTraceReference
- CanonicalTraceReferenceIndex
- RequirementTraceLink
- RequirementTraceEntry
- RequirementTraceabilitySnapshot
- RequirementTraceAuditEvent

app/services/requirement_traceability.py:
- validate_traceability
- create_requirement_traceability
- revise_requirement_traceability
- materialize_compliance_matrix

## Trace stages

- INPUT
- CALCULATION
- RESULT
- DRAWING
- EQUIPMENT
- TEST
- EVIDENCE

Every trace link resolves through an explicit canonical reference index.
Unknown references and stage mismatches fail closed.

## Completeness rule

A traceability snapshot must cover the exact canonical RequirementRecord set for the project context.

Missing canonical requirements fail closed.
Unknown requirement IDs fail closed.

This prevents a compliance matrix from silently omitting a difficult requirement.

## Compliance evidence gates

RequirementRecord already prohibits COMPLIANT / PARTIALLY_COMPLIANT / NON_COMPLIANT without canonical evidence.

The traceability layer adds:
- concluded requirements must have at least one EVIDENCE trace link
- concluded requirements must have explicit review_evidence_ids
- canonical requirement evidence IDs must resolve as canonical EVIDENCE references

No compliance conclusion is inferred from lifecycle state, missing evidence or trace-link presence alone.

## Compliance Matrix

materialize_compliance_matrix() combines:
- canonical RequirementRecord truth
with
- trace links / review evidence / responsibility metadata

The matrix does not own compliance status.

Critical blockers continue to use the existing professional.compliance_summary policy.

## Determinism

RequirementTraceabilitySnapshot provides:
- deterministic semantic serialization
- sorted requirement entries
- sorted trace links
- sorted review evidence IDs
- SHA-256 semantic hash

Timestamps are excluded from semantic hash.

## Persistence

No second persistence subsystem was created.

Requirement trace revisions and audit events use the existing project-delivery SQLite store.

Schema:
- project-delivery schema_version: 1.3
- migration_version: 4

Tables:
- requirement_traceability_revision
- requirement_traceability_audit

Persistence scope:
tenant_id + project_id + traceability_id

Historical revisions are immutable.
Same revision with a different semantic hash fails closed.
Site/Twin context cannot mutate across persisted revisions.

## API/MCP boundary

No REST or MCP Requirement Traceability surface is exposed yet.
No capability-registry promotion is made yet.

## KnowledgeGraph boundary

Requirement Traceability is not connected to KnowledgeGraph in this phase.

Only after targeted domain/persistence tests are green will trace references be connected to the existing app/platform/graph.py::KnowledgeGraph.

No second dependency graph will be created.

## Tests written

tests/test_requirement_traceability.py covers:
- canonical RequirementRecord truth reuse
- no duplicated statement/source/status
- complete requirement coverage
- unknown trace reference rejection
- trace-stage mismatch rejection
- cross-tenant reference rejection
- evidence/review gates for concluded compliance
- critical unchecked blocker preservation
- deterministic serialization/hash
- immutable revision persistence
- audit history
- tenant-scoped reads
- persisted context immutability

## Next exact step

Run Requirement Traceability targeted tests with project-local pytest basetemp.

Only after 0 failed / 0 errors:
integrate Requirement Traceability into the existing KnowledgeGraph.


## KnowledgeGraph integration

Status: IMPLEMENTATION_WRITTEN / REGRESSION_PENDING

Requirement Traceability now integrates into the existing:
app/platform/graph.py::KnowledgeGraph

No second dependency graph exists.

Graph direction:
DIGITAL_TWIN
-> REQUIREMENT_TRACEABILITY
-> REQUIREMENT
-> canonical compliance EVIDENCE

Requirement Traceability also directly depends on canonical:
- INPUT
- CALCULATION
- RESULT
- DRAWING
- ASSET/EQUIPMENT
- TEST
- EVIDENCE
- review evidence

KnowledgeGraph NodeType was extended with:
- REQUIREMENT
- REQUIREMENT_TRACEABILITY
- INPUT
- RESULT
- TEST

Existing CALCULATION, DRAWING, ASSET and EVIDENCE node types are reused.

Propagation semantics:
- changed input/calculation/result/drawing/equipment/test/evidence can stale Requirement Traceability
- changed canonical compliance evidence stales the RequirementRecord node
- stale RequirementRecord/Traceability propagates to Digital Project Twin
- downstream reports/results depending on the Twin become stale

Conflict rules:
- existing Twin node must match revision/hash
- existing Requirement node type/hash must match canonical RequirementRecord
- existing trace-reference node type/revision/hash must be compatible
- existing Requirement Traceability node revision/hash must match
- unknown/stage-mismatched references already fail before graph integration

Compliance status remains owned only by RequirementRecord.
The graph carries dependency/lineage, not a second compliance state.

Graph tests added:
- node/edge integration
- calculation/reference change propagation
- canonical compliance-evidence propagation
- trace traversal
- missing Twin node rejection
- requirement/trace semantic conflict rejection

REST/MCP and capability-registry promotion remain blocked pending regression.
