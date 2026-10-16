# Adobe Source Integration Register

Date: 2026-10-05
Status: VISUAL_LINEAGE_GREEN / PROVIDER_CONTRACTS_WRITTEN / TARGETED_TESTS_PENDING

Source: D:\Vida_PVSolar_AI_Files\adobe

Reviewed: capability audit, user specification, integration architecture, VisualAsset provenance, engineering image policy, Acrobat pipeline, Express boundary, security model, golden validation, handoff, VisualAsset models, Adobe adapter contracts/security and standalone tests.

Canonical Vida truth remains engineering results, evidence, report models, revisions and issued artifacts.

Classification:
- VisualAsset / transformation lineage: NEW_IMPLEMENTATION / SELECTIVE_MERGE
- EngineeringAnnotation: NEW_IMPLEMENTATION / SELECTIVE_MERGE
- ReportPackageManifest: NEW_IMPLEMENTATION / SELECTIVE_MERGE
- AdobeJob/provider contracts: FOUNDATION_ONLY / BUILD_ADAPTER
- Photoshop Desktop: HOST_REQUIRED
- Acrobat/Express ChatGPT connector actions: connected-host capability, not Vida backend runtime
- Vida backend Adobe API: NOT_IMPLEMENTED
- standalone tests: TEST_REFERENCE / SELECTIVE_MERGE

Engineering evidence originals remain immutable. Derived visual assets require lineage and separate hashes. Presentation art must never become engineering evidence.

Exact next step after Enterprise/CAD foundations: merge VisualAsset foundation and connect it to canonical evidence/report artifact references before any provider-specific runtime exposure.


## 2026-10-06 provider-contract merge

Added:
- app/adapters/adobe/__init__.py
- app/adapters/adobe/models.py
- app/adapters/adobe/security.py
- tests/test_adobe_provider_contracts.py

Provider contract rules:
- ChatGPT Adobe connector availability does not imply Vida backend runtime maturity.
- Photoshop/Acrobat desktop remain HOST_REQUIRED.
- Adobe backend API remains NOT_IMPLEMENTED.
- Connector image/Acrobat/Express boundaries remain FOUNDATION_ONLY.
- Arbitrary URLs, filesystem paths and UNC references are rejected at the adapter security boundary.
- MIME types are allowlisted.
- Provider errors are sanitized and never echo raw tokens, signed URLs or filesystem paths.
- Provider-created outputs must be registered back into Vida VisualAsset lineage before they can participate in report/evidence workflows.

Visual Asset + KnowledgeGraph regression:
- 122 passed
- 0 failed
- 0 errors
- 13.95s

Next gate:
- tests/test_adobe_provider_contracts.py
- tests/test_visual_assets.py
- tests/test_platform_security.py
- tests/test_capability_registry_v2.py

Capability-registry promotion is intentionally deferred until this gate is green and generated feature-matrix synchronization is audited.


## Capability registry reconciliation

Status: WRITTEN / REGRESSION_PENDING

Authoritative registry additions now include completed Enterprise Wave1, CAD/DXF and Visual/Adobe boundaries.

Current registry counts after reconciliation:
- total: 205
- IMPLEMENTED: 143
- FOUNDATION_ONLY: 43
- HOST_REQUIRED: 6
- EXTERNAL_CREDENTIAL_REQUIRED: 2
- NOT_IMPLEMENTED: 11

Truth boundaries preserved:
- Enterprise Twin/Asset Registry/Requirement Traceability/Controlled Change/Security: IMPLEMENTED
- Canonical CAD/SVG/DXF: IMPLEMENTED
- Native DWG: NOT_IMPLEMENTED
- AutoCAD Desktop: HOST_REQUIRED
- Visual Asset lineage/Engineering Annotation: IMPLEMENTED
- Adobe provider contracts: FOUNDATION_ONLY
- Photoshop/Acrobat Desktop: HOST_REQUIRED
- Adobe backend API: NOT_IMPLEMENTED

release/feature-matrix.json has been synchronized with app/platform/capabilities.py.
