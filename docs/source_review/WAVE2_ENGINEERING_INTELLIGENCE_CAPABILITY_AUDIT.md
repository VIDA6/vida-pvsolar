# Wave 2 Engineering Intelligence — Existing Capability Audit

Date: 2026-10-07
Repository: `D:\vida-pvsolar`
Branch: `vida-v1.1.0-rc2-hardening`
HEAD: `2e24c479a37716cb4de8f7fa9e942bf28c1948aa`

## Phase 0 baseline verification

Verified directly from the current checkout / connected workstation:

- repository root exists: `D:\vida-pvsolar`
- branch ref: `vida-v1.1.0-rc2-hardening`
- HEAD: `2e24c479a37716cb4de8f7fa9e942bf28c1948aa`
- workstation Python: 3.12.10
- main venv rebased to `C:\Users\Technical1\AppData\Local\Programs\Python\Python312`
- pandapipes venv rebased to the same workstation Python 3.12 lineage
- latest complete regression evidence: **1479 passed / 7 skipped / 18 warnings / 0 failed**
- main pip check: **No broken requirements found.**
- public/private scan: **PASS / 280 files / 0 findings**
- capability registry: **205 total**
  - IMPLEMENTED: 143
  - FOUNDATION_ONLY: 43
  - HOST_REQUIRED: 6
  - EXTERNAL_CREDENTIAL_REQUIRED: 2
  - NOT_IMPLEMENTED: 11
- MCP: **64 tools / 64 policies**

The connector does not expose a callable shell action in this session, so an exact fresh `git status --short` count is not claimed here. The canonical working-tree state remains `DIRTY_WIP_PRESERVE`; no reset/clean/push/merge/deploy was performed.

## Audit classification

### Evidence / provenance

**REUSE / DO_NOT_DUPLICATE**

Current owners:

- `app/platform/models.py::Evidence`
- `app/platform/evidence.py::CanonicalEvidence`
- `app/platform/evidence.py::EvidenceBackedValue`
- canonical hashing helpers in `app/platform/evidence.py`
- evidence normalization adapters in `app/platform/evidence.py`

Wave 2 rule:

- reference existing evidence IDs / canonical evidence;
- do not create a second evidence universe;
- do not copy full payloads when stable references/hashes are sufficient.

### StudyManifest / result references / validation evidence

**REUSE / EXTEND**

Current owner:

- `app/platform/reproducibility.py::StudyManifest`
- `ResultReference`
- `ValidationEvidenceReference`
- `StudyManifestSnapshot`
- `DatasetManifest`
- `EngineSnapshot`
- canonical SHA-256 helpers

Already supports:

- study/project/revision identity;
- input hashes;
- datasets;
- assumptions;
- scenarios;
- random seeds;
- engine/dependency snapshots;
- result references;
- validation status/evidence;
- report/source references;
- immutable issued/approved snapshots.

Wave 2 extensions must remain references over this contract rather than a parallel study manifest.

### Verification

**REUSE + EXTEND**

Existing leaf-level verification:

- `app/platform/professional.py::VerificationRecord`
- `independent_numeric_verification()`
- `verify_energy_aggregation()`
- `verify_cashflow_identity()`
- domain-specific string-voltage verification
- `CalculationValidation`
- `ModelValidationRegistry`

Existing M&V foundation:

- `app/platform/measurement_verification.py`
- `app/services/measurement_verification.py`

Important boundary:

- M&V remains domain-specific and FOUNDATION-style where stated;
- Wave 2 Verification Engine should normalize/aggregate/trace existing domain checks;
- it must not absorb all domain formulas into one giant verifier.

New implementation justified:

- project/study/result-bound verification envelope;
- deterministic aggregation;
- coverage;
- stable verification identity;
- evidence/revision/hash binding;
- graph integration.

### Explanation / reasoning trace

**EXTEND / DO_NOT_DUPLICATE**

Existing public behavior:

- MCP `explain_design_decision(package, calculation_id)`
- returns the existing calculation, graph trace and package limitations;
- explicitly does not generate new engineering rationale or calculations.

Wave 2 should generalize this into structured Engineering Explanation over canonical trace.

Do not store hidden model chain-of-thought.

### Revision diff

**REUSE / EXTEND**

Existing:

- `app/platform/evidence.py::revision_diff()`
- stable revision snapshots;
- change-control and artifact-specific semantic hashes/diffs.

Wave 2 Semantic Engineering Diff should reuse stable IDs and domain semantic revisions.
It must not become a text/PDF diff engine.

### Change impact / dependency

**REUSE / DO_NOT_DUPLICATE**

Current owner:

- `app/platform/graph.py::KnowledgeGraph`
- `KnowledgeGraph.impact()`
- `KnowledgeGraph.trace()`
- `app/services/change_control.py`

Already supports:

- DEPENDS_ON direction;
- cycle rejection;
- transitive stale propagation;
- graph-driven controlled change impact;
- evidence-required change assessment;
- no inferred approval.

Wave 2 Diff/Explanation/Verification must extend this graph only where needed.

### Digital Project Twin

**REUSE / DO_NOT_DUPLICATE**

Current owners:

- `app/platform/digital_twin.py`
- `app/services/digital_twin.py`

Wave 2 must reference the Twin, never create a second one.

### Asset Registry

**REUSE / DO_NOT_DUPLICATE**

Current owners:

- `app/platform/asset_registry.py`
- `app/services/asset_registry.py`

Wave 2 explanations/memory/diff must preserve canonical installed-asset identity.

### Requirement Traceability

**REUSE / EXTEND**

Current owners:

- `app/platform/requirement_traceability.py`
- `app/services/requirement_traceability.py`

Already preserves:

- canonical RequirementRecord truth;
- input/calculation/result/drawing/equipment/test/evidence links;
- review evidence;
- graph dependencies;
- deterministic semantic hash;
- immutable revision history.

Wave 2 must not create another compliance/requirement truth layer.

### Scenario comparison

**REUSE / EXTEND**

Current:

- `app/platform/scenarios.py`
- `app/services/scenarios.py`
- StudyManifest ScenarioRecord

Wave 2 comparison should reference canonical scenario IDs and revisions.

### Audit trail / project history

**REUSE / EXTEND**

Current:

- immutable audit records in project-delivery persistence;
- Twin audit;
- Asset Registry audit;
- Requirement Traceability audit;
- Change Control audit;
- CAD audit;
- Visual Asset audit;
- CRM/business workflow audit records.

Wave 2 Project Memory should index/reference these histories.
It must not ingest raw chat history or silently rewrite historical records.

### Reproducibility

**REUSE / EXTEND**

Current foundation is substantial:

- deterministic structured hash;
- dataset manifests;
- engine/dependency snapshots;
- StudyManifest;
- immutable manifest snapshots;
- portable package index.

New implementation required:

- reproducibility preflight;
- availability/hash/version checks;
- supported replay through existing Study Orchestrator;
- reproduction result/compare record.

No second orchestrator.

## Minimal canonical intelligence mapping

| Wave 2 concept | Existing canonical owner / decision |
|---|---|
| EngineeringFact | **Do not create as a duplicate payload object initially.** Compose/reference existing Result + Method + Evidence + Validation + Graph |
| EngineeringInputReference | reuse StudyManifest input refs / KnowledgeGraph INPUT |
| EngineeringMethodReference | reuse calculation register / engine snapshot / existing method strings |
| EngineeringResultReference | reuse StudyManifest ResultReference / KnowledgeGraph RESULT |
| EngineeringEvidenceReference | reuse Evidence / CanonicalEvidence / evidence IDs |
| EngineeringValidationReference | reuse ValidationEvidenceReference + professional VerificationRecord |
| EngineeringDependencyReference | reuse KnowledgeGraph edges/trace |
| EngineeringDecisionRecord | NEW only for explicit project decision history in Project Memory; never inferred approval |
| EngineeringExplanation | NEW structured projection over canonical trace |
| EngineeringVerification | EXTEND: normalized aggregation envelope over existing domain VerificationRecord/checks |
| EngineeringRevisionComparison | EXTEND existing revision_diff + domain semantic hashes |
| ReproductionRecord | NEW workflow result over existing StudyManifest/Orchestrator |

## Status vocabulary decision

Canonical Wave 2 verification aggregation will use:

- PASS
- FAIL
- WARNING
- NOT_CHECKED
- BLOCKED
- NOT_APPLICABLE where a domain explicitly supports it

Existing professional leaf verification remains:

- VERIFIED
- VERIFICATION_WARNING
- VERIFICATION_FAILED
- NOT_VERIFIED

The Wave 2 service will map between these explicitly. It will not silently invent a third incompatible status system.

Hard invariants:

- NOT_CHECKED != PASS
- WARNING != PASS
- missing evidence != VERIFIED
- None != 0
- ASSUMED != MEASURED
- external snapshots do not become canonical engineering truth

## Current implementation delta

Created under TDD:

- `app/platform/engineering_verification.py`
- `app/services/engineering_verification.py`
- `tests/test_engineering_verification_engine.py`
- `tests/test_engineering_verification_integration.py`

Core RED:
- initial import failed as expected because the module did not exist.

Core GREEN:
- **8 passed / 0 failed / 2.21s**

Before deeper integration, the new aggregation vocabulary must be aligned from the initial `VERIFIED/FAILED` wording to the Master Program canonical `PASS/FAIL/WARNING/NOT_CHECKED/BLOCKED` vocabulary.

## Classification summary

### REUSE
Evidence, StudyManifest, ResultReference, ValidationEvidenceReference, EngineSnapshot, DatasetManifest,
KnowledgeGraph, Digital Twin, Asset Registry, Requirement Traceability, domain VerificationRecord,
revision snapshots, scenario IDs, audit records.

### EXTEND
Verification aggregation, structured explanation, semantic diff, project-history indexing, reproduction preflight/replay.

### MERGE
Wave 2 verification must merge with existing professional verification semantics through explicit adapters, not replacement.

### FOUNDATION_ONLY
Measurement & Verification domain where existing source explicitly labels readiness/calculation as foundation/not verified.

### NEW_IMPLEMENTATION_REQUIRED
Engineering Verification aggregation envelope, structured Engineering Explanation, Semantic Engineering Diff orchestration,
Project Memory index/decision record where explicit, Reproduction Preflight/ReproductionRecord.

### DO_NOT_DUPLICATE
Project, Digital Twin, Asset Registry, KnowledgeGraph, Study Orchestrator, Evidence, Requirement truth, validation universe,
provenance system, raw chat memory.

## Next gate

1. Correct Verification status vocabulary to Master Program semantics.
2. Re-run targeted Verification core.
3. Execute Verification integration RED.
4. Implement StudyManifest/professional VerificationRecord/KnowledgeGraph adapters.
5. Run targeted integration GREEN.
6. Only then checkpoint Batch A and proceed to Enterprise Golden integration.
