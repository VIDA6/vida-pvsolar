# Vida EnergySystems Expert
## Wave 2 — Part D — Engineering Change Intelligence / Decision Layer
### D0 Repository Audit — 2026-10-07

## Status

**D0 COMPLETE — PART D BOUNDARY CONFIRMED, WITH STRICT REUSE REQUIREMENTS**

Part C remains closed and authoritative.

Verified incoming baseline from the completed Part C checkpoint:

- focused regression: 104 passed in 7.06s
- full repository regression: 1592 passed
- failures: 0
- warnings: 18
- duration: 494.57s (0:08:14)

No Part D implementation code was written during D0.

---

## 1. Audit Scope

The audit inspected the current repository before introducing any Part D abstraction.

Primary files inspected:

- `CONTINUE_FROM_HERE.md`
- `docs/source_review/WAVE2_PART_C_SEMANTIC_ENGINEERING_DIFF_FINAL_2026-10-07.md`
- `app/platform/evidence.py`
- `app/platform/semantic_diff.py`
- `app/services/semantic_diff.py`
- `app/platform/graph.py`
- `app/platform/change_control.py`
- `app/services/change_control.py`
- `app/platform/requirements.py`
- `app/platform/requirement_traceability.py`
- `app/platform/engineering_verification.py`
- `app/services/engineering_verification.py`
- `app/platform/engineering_trace.py`
- `app/services/engineering_trace.py`
- `app/platform/engineering_explanation.py`
- `app/services/engineering_explanation.py`
- `app/platform/professional.py`
- `app/platform/reproducibility.py`
- `app/platform/data_sufficiency.py`
- `app/platform/compatibility.py`
- `app/platform/cross_domain.py`
- `app/services/design_qa.py`

Relevant existing tests identified include:

- `tests/test_change_control.py`
- `tests/test_requirement_traceability.py`
- `tests/test_engineering_verification_engine.py`
- `tests/test_engineering_verification_integration.py`
- `tests/test_engineering_verification_security.py`
- `tests/test_engineering_trace.py`
- `tests/test_engineering_explanation.py`
- `tests/test_engineering_explanation_security.py`
- `tests/test_professional_maturity.py`
- `tests/test_evidence_confidence_normalization.py`
- `tests/test_finite_scenario_risk.py`
- all Part C semantic-diff tests

---

## 2. Existing Authorities That Part D Must Not Duplicate

### 2.1 Structural revision authority

`app.platform.evidence.revision_diff()`

Responsibilities already owned:

- structural before/after comparison
- canonical frozen `Revision` payloads
- raw payload hash integrity

**Part D must never rebuild structural diff logic.**

### 2.2 Semantic change authority

`app.platform.semantic_diff`
`app.services.semantic_diff.compare_engineering_revisions()`

Responsibilities already owned:

- stable/canonical subject identity
- semantic normalization
- ADDED / REMOVED / CHANGED classification
- before/after semantic hashes
- changed reference IDs
- fail-closed unresolved semantic subject handling
- per-change direct/transitive/stale impact projection when a graph was supplied

**Part D must consume `SemanticEngineeringDiffResult`; it must not compare revisions again.**

### 2.3 Dependency / stale authority

`app.platform.graph.KnowledgeGraph.impact()`

Responsibilities already owned:

- direct dependencies
- transitive dependencies
- stale result projection
- changed-node validation
- canonical dependency traversal

**Part D must not implement a second traversal and should not call `impact()` again when the supplied Part C result already contains impact.**

### 2.4 Construction change-impact workflow

Existing contracts:

- `RequiredAction`
- `ChangeImpactItem`
- `ChangeImpactAssessment`
- `ChangeControlAuditEvent`

Existing service behavior:

`app.services.change_control.assess_construction_change()`

Current action vocabulary:

- REVIEW
- RECALCULATE
- REGENERATE
- REISSUE
- RECOMMISSION
- REVERIFY

Current node-type interpretation already maps canonical graph node types to these actions.

This is a major Part D overlap and therefore a major duplication risk.

However, it is **not** a complete replacement for Part D because it is tied to:

- `ConstructionChangeRecord`
- formal lifecycle state transitions
- mandatory impact evidence IDs
- enterprise project/site context
- its own call to `KnowledgeGraph.impact()`
- construction-change workflow semantics

Part D must be usable as an intelligence layer above a completed semantic diff before a construction-change workflow is necessarily opened.

**Decision:** reuse its action vocabulary and node-type semantics, but do not invoke `assess_construction_change()` merely to obtain impact/actions from a Part C result because that would re-traverse the graph and mutate lifecycle state.

If D4 needs the existing node-type action mapping, prefer a minimal extraction/reuse of the already-existing mapping as a pure interpretation helper rather than copying it.

### 2.5 Historical configuration-impact helper

`app.platform.professional.configuration_impact()` also contains a local transitive invalidation implementation over `ConfigurationLink`.

This is an older/local configuration helper and is **not** the Part D dependency authority.

**Part D must not use or extend it for engineering-change traversal.**
The canonical Part D authority remains `KnowledgeGraph.impact()`.

---

## 3. Existing Decision / Risk / Severity Vocabulary

### 3.1 Severity / criticality

The repository already repeatedly uses:

- LOW
- MEDIUM
- HIGH
- CRITICAL

Examples:

- `EngineeringRisk.severity`
- `MissingInformation.severity`
- `NCRRecord.severity`
- `FailureModeRecord.criticality`
- `SpareStrategyItem.criticality`
- `RequirementRecord.priority`

`EngineeringRisk.likelihood` additionally supports:

- UNKNOWN
- LOW
- MEDIUM
- HIGH

### 3.2 No exact existing "change significance" abstraction found

No existing generic contract was found that means exactly:

> significance of a semantic engineering change

Risk severity is related but not identical to semantic-change significance.

Therefore D1 must **not** casually rename risk severity into significance.

Recommended rule:

- reuse LOW / MEDIUM / HIGH / CRITICAL tokens when a change-significance concept legitimately uses that scale;
- only introduce NON_MATERIAL and/or UNKNOWN as Part D-specific values if D1 tests prove they are semantically necessary;
- do not create a second synonymous risk/severity scale.

### 3.3 Technical decision record

`TechnicalDecision` already records:

- alternatives
- selected alternative
- engineering basis
- evidence IDs
- tradeoffs
- approvals required
- affected systems
- revision

This is a recorded engineering decision, not an automatic Part D decision engine.

**Part D must not auto-create `TechnicalDecision` or imply professional approval.**

---

## 4. Existing Verification / Validation / Compliance Semantics

### 4.1 Engineering Verification

Wave 2 verification already provides deterministic rule outcomes:

- PASS
- FAIL
- WARNING
- NOT_CHECKED
- BLOCKED
- NOT_APPLICABLE

Reusable structures:

- `EngineeringVerificationRule`
- `EngineeringVerificationRuleResult`
- `EngineeringVerificationRecord`
- `VerificationCoverage`

Important existing behavior:

- missing evidence => BLOCKED
- missing value => NOT_CHECKED
- stale source revision => BLOCKED
- deterministic reason codes
- no inferred successful verification

Part D should consume verification state when provided.
It must not create a parallel verification engine.

### 4.2 Professional verification / validation

Existing professional vocabulary includes:

- VERIFIED
- VERIFICATION_WARNING
- VERIFICATION_FAILED
- NOT_VERIFIED

and calculation validation states:

- VALIDATED
- FAILED
- NOT_VALIDATED

Part D can use these as evidence that revalidation/review may be required, but must not silently turn them into new verified facts.

### 4.3 Compliance

Existing `RequirementRecord` uses:

- COMPLIANT
- PARTIALLY_COMPLIANT
- NON_COMPLIANT
- NOT_CHECKED
- NOT_APPLICABLE

Critical rule already enforced:

**A compliance conclusion requires evidence.**

`compliance_summary()` also explicitly refuses to infer compliance from missing evidence.

Therefore Part D may state:

- compliance review required
- existing compliance evidence is stale/affected
- compliance state is unresolved

but must not declare COMPLIANT/NON_COMPLIANT from a semantic change alone.

### 4.4 Release readiness

`release_readiness()` aggregates blockers from verification, compliance, interfaces, RFIs, NCRs, hold points, and missing information.

It is a project/release gate, not a Part D significance engine.

It may be useful as optional context later, but must not be repurposed as the Part D core.

---

## 5. Existing Unknown / Insufficient-Evidence Semantics

The repository already treats uncertainty as a valid engineering result.

Examples:

- verification: NOT_CHECKED / BLOCKED / NOT_APPLICABLE
- data sufficiency: NEEDS_INFORMATION / NOT_CHECKED / INVALID
- engineering risk likelihood: UNKNOWN
- compatibility confidence: UNKNOWN
- evidence origin mapping: NOT_CHECKED
- release/readiness limitations
- trace limitations such as missing method/engine/validation references

This strongly supports Part D's requirement to return unresolved/unknown instead of fabricated certainty.

**Recommendation:** do not model INSUFFICIENT_EVIDENCE as a fake engineering action if existing status/reason semantics can represent it. Prefer explicit assessment state/reason codes and an empty or review-only action set.

---

## 6. Existing Evidence / Provenance / Explainability Abstractions

### 6.1 Evidence

Reusable contracts include:

- `CanonicalEvidence`
- `EvidenceBackedValue`
- evidence IDs and source references throughout professional models
- safe-tree secret rejection

Existing confidence handling includes qualitative UNKNOWN/LOW/MEDIUM/HIGH in compatibility/evidence paths and bounded numeric confidence in canonical evidence envelopes.

### 6.2 Reproducibility / provenance

Reusable contracts include:

- `StudyManifest`
- `StudyManifestSnapshot`
- `EngineSnapshot`
- `ValidationEvidenceReference`
- `ArtifactReference`
- `ResultReference`
- structured SHA-256 canonical hashing

### 6.3 Engineering Trace

`EngineeringTrace` already links:

- project/study/subject/revision
- input references
- method reference
- engine reference
- result reference
- evidence references
- validation references
- dependency references
- assumptions
- checks
- warnings
- limitations

### 6.4 Engineering Explanation

`EngineeringExplanation` is a deterministic projection of `EngineeringTrace`.

Important architecture principle already encoded:

- explanations do not store hidden model reasoning
- explanations do not invent engineering causality
- structured provenance remains primary
- limitations remain explicit
- confidence basis is structured-provenance-only

Part D should follow the same convention for change explanations.

A new Part D assessment may need a change-specific explanation/reason structure, but it should reuse:

- subject IDs
- revision/hash references
- evidence IDs
- validation references
- reason codes
- limitations
- human-readable statement projection

It must not duplicate the result-trace engine.

---

## 7. Rule / Policy Architecture Audit

No single general-purpose engineering decision-rule engine suitable for Part D was found.

What exists instead:

- Pydantic validators
- engineering verification rules
- compatibility checks
- professional compliance/readiness rules
- change-control node-type action policy
- deterministic service-specific registries/checks

`EngineeringVerificationRule` is specifically a numeric independent-verification rule and should not be stretched into a generic change-significance rule model.

Therefore a minimal Part D-specific rule abstraction may be justified later **only if** D2 requires it.

If required, it must be:

- declarative
- deterministic
- composable
- traceable by rule ID
- independent of graph traversal
- independent of revision comparison
- small enough not to become a second policy platform

No giant if/elif decision engine should be introduced.

---

## 8. Duplication Risks

### HIGH duplication risk

1. **Re-running `revision_diff()`**
   - forbidden; Part C result already exists.

2. **Re-running Semantic Diff**
   - forbidden; Part C is closed.

3. **Calling `KnowledgeGraph.impact()` again inside Part D**
   - forbidden when Part C already contains impact.

4. **Using `configuration_impact()` as a parallel dependency engine**
   - forbidden for Part D.

5. **Calling construction `assess_construction_change()` just to derive actions**
   - would re-traverse the graph and entangle Part D with lifecycle transitions.

6. **Creating a new action enum duplicating `RequiredAction`**
   - avoid unless a genuinely distinct semantic action cannot be represented.

7. **Creating a new severity/risk scale**
   - reuse existing LOW/MEDIUM/HIGH/CRITICAL vocabulary where semantically valid.

8. **Creating a new evidence/provenance subsystem**
   - existing evidence, StudyManifest, EngineeringTrace, and Explanation layers already cover this.

9. **Creating a new compliance conclusion engine**
   - existing compliance semantics are evidence-gated.

10. **Creating a new verification engine**
    - existing Engineering Verification is authoritative.

---

## 9. Recommended Part D Integration Boundary

The audit confirms that Part D can be implemented without duplicating an existing engine **if the boundary remains narrow**.

Recommended conceptual boundary:

```text
Revision
  ↓
revision_diff()                         [existing authority]
  ↓
SemanticEngineeringDiffResult          [Part C authority]
  ├── changed subjects
  ├── subject types
  ├── before/after revisions + hashes
  ├── direct impact
  ├── transitive impact
  └── stale dependents
  ↓
Part D — Change Interpretation ONLY
  ├── significance interpretation
  ├── action interpretation
  ├── review / revalidation / compliance-review indicators
  ├── unknown / insufficient-evidence state
  ├── structured reasons
  └── provenance projection
  ↓
EngineeringChangeAssessment
```

Part D should be a **pure deterministic interpretation layer over already-computed data**.

### Part D may read

- `SemanticEngineeringDiffResult`
- graph node metadata for ID/type lookup only
- already-computed verification records
- requirement/compliance records
- canonical evidence references
- validation evidence references
- StudyManifest / EngineeringTrace references when available

### Part D must not

- perform revision comparison
- normalize semantic payloads
- resolve canonical identity independently
- traverse dependencies
- mark graph nodes stale itself
- approve changes
- apply changes
- infer compliance
- invent evidence
- fabricate confidence
- create professional decisions automatically

---

## 10. Recommended Reuse for D1–D5

### Significance

No exact existing change-significance model exists.

D1 should introduce only the smallest change-specific concept necessary and should reuse the repository's LOW/MEDIUM/HIGH/CRITICAL scale where meaningful.

NON_MATERIAL and UNKNOWN should be added only if tests prove the distinction cannot be represented safely with existing states.

### Actions

Prefer existing `RequiredAction`:

- REVIEW
- RECALCULATE
- REGENERATE
- REISSUE
- RECOMMISSION
- REVERIFY

Recommended interpretation:

- "revalidation" should normally project to existing REVERIFY semantics rather than creating a synonym action.
- "update artifact" should be expressed through the existing artifact-specific REGENERATE / REISSUE semantics when justified.
- "no action" should normally be an empty recommended-action set, not a new action token.
- "insufficient evidence" should normally be an unresolved status/reason, not an action.
- "check compliance" should preferably be a compliance-review indicator plus REVIEW unless D4 proves a separate action is materially necessary.

### Explainability

Reuse the Wave 2 explainability style:

- structured reason codes / rule IDs
- evidence IDs
- affected subject IDs
- explicit limitations
- deterministic human-readable summary
- no hidden chain-of-thought

### Provenance

At minimum preserve links to:

- before/after revision numbers
- raw hashes
- semantic hashes
- changed subject IDs
- affected/stale IDs
- evidence IDs
- verification/validation references
- rule IDs used by Part D

---

## 11. D1 RED Test Targets Recommended by Audit

D1 can proceed without an architectural conflict.

Minimum RED targets should cover:

1. no semantic changes
2. one material changed subject
3. multiple changed subjects
4. direct dependency already supplied by Part C
5. transitive/stale dependency already supplied by Part C
6. no graph/impact context => unresolved, not fabricated
7. existing RECALCULATE action reuse
8. existing REVERIFY semantics for revalidation
9. explicit review requirement
10. compliance review without inferred compliance result
11. deterministic explanation/reason output
12. provenance preservation
13. no order dependence
14. no graph traversal from Part D
15. no lifecycle approval/application side effect

---

## 12. Architectural Decision

**GO for D1, under strict constraints.**

The repository does **not** already contain an exact Engineering Change Intelligence layer above Part C.

However, it contains substantial adjacent capability that must be reused:

- Part C semantic change detection
- KnowledgeGraph impact
- construction change action vocabulary
- verification state/reason semantics
- compliance state/evidence rules
- professional severity vocabulary
- evidence/provenance structures
- trace/explanation conventions

Therefore the Part D implementation must be an **interpretation/composition layer**, not another impact, risk, graph, verification, compliance, or explanation engine.

---

## 13. Exact Continuation Point

Next phase:

**D1 — Contract + RED Tests**

Do not modify Part C.

Before any GREEN implementation:

1. define the smallest Part D contract
2. reuse existing vocabularies where semantically correct
3. write focused RED tests
4. prove Part D does not call `revision_diff()`, Semantic Diff, or `KnowledgeGraph.impact()`
5. prove no lifecycle approval/application side effects
