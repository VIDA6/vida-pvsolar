# Wave 2 Part B — Explainable Engineering Checkpoint

Status: COMPLETE / TARGETED + CROSS-FEATURE GREEN

## Implemented
- Structured EngineeringTrace contract and service
- Deterministic EngineeringExplanation projection
- Canonical input/method/engine/result/evidence/validation/dependency references
- Canonical assumptions preserved as ASSUMED
- Canonical checks, warnings and calculation limitations preserved for WHY
- Transitive evidence lineage through existing KnowledgeGraph
- Stable engine_id provenance in calculation_register
- Exact solver engine snapshots in StudyManifest
- Tenant/project/revision authorization via existing enterprise security
- Existing safe_tree credential rejection preserved
- Hidden chain-of-thought/raw reasoning excluded from explanation artifacts
- Deterministic semantic hashing

## Enterprise Golden semantics
- Inverter explanation: real canonical electrical result/checks
- Energy explanation: real yield result
- Financial explanation: real finance result
- BESS explanation: simulation behavior only; never mislabeled as sizing
- PV sizing explanation: fail-closed because no standalone canonical sizing calculation exists in current package
- Cable selection explanation: fail-closed because no cable design/selection calculation exists in current package

## Test evidence
- Explanation core GREEN: 6 passed in 0.90s
- Trace + Explanation GREEN: 9 passed in 0.97s
- Canonical WHY GREEN: 9 passed in 0.95s
- Engine provenance GREEN: 5 passed in 0.79s
- Pipeline provenance GREEN: 3 passed in 2.01s
- Enterprise Explainable Engineering Golden GREEN: 6 passed in 6.63s
- Explanation security GREEN: 6 passed in 2.50s
- Cross-feature regression GREEN: 51 passed in 11.73s

## Guardrails preserved
- no chain-of-thought storage
- no invented engineering causality
- no second KnowledgeGraph/provenance/security universe
- no push/merge/deploy/publish
- no REST/MCP promotion yet
