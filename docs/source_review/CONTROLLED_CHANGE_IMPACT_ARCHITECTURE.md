# Controlled Change / Impact Workflow Semantic Merge

Date: 2026-10-05
Status: IMPLEMENTATION_WRITTEN / TARGETED_TESTS_PENDING

## Canonical change record

app/platform/lifecycle_records.py::ConstructionChangeRecord remains the canonical change state.

It now supports enterprise context and explicit change-control evidence:
- tenant_id
- project_id
- site_id
- changed_artifact_ids
- impact_assessment_id
- impact_analysis_evidence_ids
- approval_evidence_ids
- application_evidence_ids

State machine:
PROPOSED -> IMPACT_REVIEWED -> APPROVED -> APPLIED
PROPOSED / IMPACT_REVIEWED -> REJECTED

No approval or application state is inferred.

## Impact assessment

app/platform/change_control.py adds immutable impact-assessment records only:
- ChangeImpactItem
- ChangeImpactAssessment
- ChangeControlAuditEvent

No second engineering-change record and no second dependency graph were created.

## Existing KnowledgeGraph reuse

app/services/change_control.py::assess_construction_change() calls the existing:
app/platform/graph.py::KnowledgeGraph.impact()

The graph itself is not mutated.

Changed canonical artifact IDs must already exist in the graph.
Unknown changed artifacts fail closed.

Impact is classified as:
- DIRECT
- TRANSITIVE

Required actions are derived from canonical node type:
- CALCULATION / RESULT / SIMULATION / FINANCIAL_MODEL -> RECALCULATE
- DRAWING -> REGENERATE
- REPORT -> REISSUE
- COMMISSIONING -> RECOMMISSION
- TEST / REQUIREMENT / REQUIREMENT_TRACEABILITY / DIGITAL_TWIN / ASSET_REGISTRY -> REVERIFY
- other nodes -> REVIEW

## Human control gates

IMPACT_REVIEWED requires:
- explicit Impact Assessment
- impact-analysis evidence

APPROVED requires:
- prior IMPACT_REVIEWED state
- human approval evidence

APPLIED requires:
- prior APPROVED state
- application evidence

Silent PROPOSED -> APPROVED or IMPACT_REVIEWED -> APPLIED promotion is rejected.

## Persistence

No second persistence subsystem was created.

The existing project-delivery store now includes:
- change_impact_assessment
- construction_change_revision
- change_control_audit

Schema:
- project-delivery schema_version: 1.4
- migration_version: 5

Change revision persistence enforces:
- tenant/project/change scoped identity
- immutable same-revision payload
- previous revision required
- site context immutable
- legal persisted state sequence only
- actor audit trail

Impact assessment identity is immutable.

## Tests written

tests/test_change_control.py covers:
- direct/transitive impact classification
- action mapping
- enterprise context/evidence requirements
- unknown changed artifact rejection
- explicit approval gate
- explicit application gate
- no silent state jumps
- rejection behavior
- immutable impact assessment persistence
- immutable change revision history
- audit history
- tenant-scoped reads
- persistence-level state sequence enforcement

## API/MCP boundary

No REST/MCP change-control surface is exposed in this phase.
No capability-registry promotion is made yet.

## Next exact step

Run controlled change targeted tests plus lifecycle, graph, project-delivery and Enterprise foundations.

Only after 0 failed / 0 errors:
decide whether change-control records themselves need graph lineage nodes; do not create a second dependency graph.
