# Enterprise Wave 1 Source Integration Register

Date: 2026-10-05
Primary repository: D:\vida-pvsolar
Source pack: D:\Vida_PVSolar_AI_Files\VIDA_ENTERPRISE_OS_WAVE1_2026-10-05

## Audit status

AUDIT_COMPLETE / SEMANTIC_MERGE_NOT_STARTED

No production source code was modified during this audit.

Current canonical checkpoint used for comparison:
- branch: vida-v1.1.0-rc2-hardening
- HEAD: 2e24c479a37716cb4de8f7fa9e942bf28c1948aa
- working tree: DIRTY_WIP_PRESERVE
- last verified full regression: 1225 passed / 0 failed / 18 warnings / 324.63 s
- registry: 178 features
- MCP: 64 tools / 64 policies

The live terminal was not available during this audit, so no newer git-status or test claim is made.

## Human-authored source reviewed

- 00_INDEX_AND_AUDIT/WAVE1_EXISTING_STATE_AUDIT.md
- 01_PROJECT_SPEC/ENTERPRISE_ENERGY_ENGINEERING_OS_USER_SPEC.txt
- app/platform/enterprise_wave1.py
- app/services/enterprise_wave1.py
- app/services/enterprise_wave1_security.py
- app/services/enterprise_wave1_storage.py
- app/sql/enterprise_wave1.sql
- tests/test_enterprise_wave1.py

Generated/cache directories are excluded:
- __pycache__
- _pytest_tmp
- _pytest_integration

The architecture subdirectories 02 through 10 are currently placeholders/empty in this source pack.

## Existing Vida truth that remains canonical

Do not replace or duplicate:

- app/platform/evidence.py::Project
- app/platform/crm.py::ProjectReference
- app/platform/integrations.py::ProjectIntakeDraft and canonical integration site/customer references
- app/platform/commercial_lifecycle.py::ProjectActivation
- app/platform/lifecycle_records.py::ControlledDocument
- app/platform/lifecycle_records.py::DocumentRegister
- app/platform/lifecycle_records.py::AssetRegisterItem
- app/platform/lifecycle_records.py::HandoverRecord
- app/platform/lifecycle_records.py::WarrantyRecord
- app/platform/graph.py::KnowledgeGraph
- app/platform/professional.py::ConfigurationItem
- app/platform/professional.py::ConfigurationLink
- app/platform/professional.py::configuration_impact
- app/platform/professional.py::BaselineRecord
- app/platform/professional.py requirement/compliance records
- app/platform/reproducibility.py::StudyManifest and revision/provenance contracts
- app/auth.py::Principal and centralized scope/role/resource authorization
- existing domain SQLite stores and app/services/sqlite_common.py
- existing PostgreSQL/provider persistence architecture

## Source classification

### app/platform/enterprise_wave1.py

Classification: DIVERGED / SELECTIVE_NEW_IMPLEMENTATION

Useful new concepts:
- TenantProjectContext
- TwinLayerReference
- DigitalProjectTwin
- AssetReference hierarchy wrapper around canonical asset IDs
- LifecycleReferenceLink
- EngineeringChange / ImpactAssessment
- RequirementTraceability linkage model

Do not copy as-is where it creates a second dependency or requirement universe.

The following source concepts overlap existing Vida truth and must be merged semantically:
- DependencyArtifact / DependencyEdge / DependencySnapshot overlap KnowledgeGraph and configuration impact.
- RequirementTraceability overlaps RequirementRecord/compliance governance and requirements registry.
- AssetRegistry must reference canonical AssetRegisterItem identities rather than become the installed-asset source of truth.

### app/services/enterprise_wave1.py

Classification: DIVERGED / BUILD_ADAPTER

Useful:
- project-twin construction from canonical references
- asset registry context validation
- explicit downstream impact production
- impact attachment to a controlled engineering change
- compliance-matrix projection

Required adaptation:
- dependency impact must reuse/extend canonical KnowledgeGraph semantics.
- no second graph implementation should become canonical.
- no automatic approval or compliance promotion.

### app/services/enterprise_wave1_security.py

Classification: ALREADY_IMPLEMENTED_PATTERN / SELECTIVE_MERGE

It correctly reuses app.auth.Principal and requires both tenant and project resource grants.
Do not create a second RBAC subsystem.
Any new enterprise resources must be integrated into the existing REST/MCP authorization and deny-by-default policy model.

### app/services/enterprise_wave1_storage.py

Classification: REFERENCE_ONLY / BUILD_ADAPTER

The file correctly states that it is a local single-instance validation store, not a production multi-tenant database claim.

Useful patterns:
- tenant + project scoped keys
- immutable revision writes
- canonical JSON + SHA-256 payload hashes
- same-revision semantic conflict rejection

Do not create a separate enterprise persistence universe.
Integrate required records through existing persistence lifecycle/migration strategy.

### app/sql/enterprise_wave1.sql

Classification: REFERENCE_ONLY

Tables:
- digital_project_twin
- asset_registry_snapshot
- dependency_snapshot
- impact_assessment
- engineering_change
- requirement_traceability

Do not apply this SQL as an independent production schema.
Any migration must be reconciled with existing persistence and tenant conventions first.

### tests/test_enterprise_wave1.py

Classification: TEST_REFERENCE / SELECTIVE_MERGE

High-value test behavior to preserve:
- AS_BUILT and operational twin require explicit revision references
- twin references canonical truth instead of copying engineering values/customer data
- asset hierarchy is tenant/project scoped
- upstream change propagates only to actual downstream artifacts
- approval requires impact assessment plus human evidence
- COMPLIANT requires evidence/review
- tenant and project grants are both required
- immutable same-revision persistence conflicts fail closed
- tenant-scoped round trip

## Recommended canonical integration

1. Add a Digital Project Twin reference/index model that aggregates canonical Vida IDs and revision references only.
2. Add Asset Registry hierarchy metadata around existing AssetRegisterItem/installed asset identities.
3. Extend app/platform/graph.py rather than creating a second dependency graph.
4. Add hash/revision-aware stale and RECALCULATION_REQUIRED propagation to the canonical graph.
5. Add EngineeringChange + ImpactAssessment as controlled lifecycle records linked to canonical graph results.
6. Add requirement trace links that reference existing RequirementRecord/requirements governance rather than replacing it.
7. Integrate security through app/auth.py only.
8. Integrate persistence through existing storage conventions; do not apply standalone SQL blindly.
9. Preserve issued/historical artifacts as immutable when upstream state changes.
10. Extend Project Activation -> Digital Project Twin. Do not bypass Project Activation.

## Source-pack decisions

NEW_IMPLEMENTATION candidates:
- Digital Project Twin reference model
- Asset hierarchy/reference model
- EngineeringChange / ImpactAssessment

DIVERGED / MERGE candidates:
- dependency snapshot / stale propagation
- requirement traceability
- compliance projection

ALREADY_IMPLEMENTED / REUSE:
- project identity
- document truth
- installed asset record
- project lifecycle and activation
- evidence/revision/provenance
- authorization primitives
- local SQLite helper conventions

REFERENCE_ONLY:
- standalone SQL schema
- standalone local enterprise store as an independent persistence universe

TEST_REFERENCE:
- tests/test_enterprise_wave1.py

GENERATED_IGNORE:
- __pycache__
- _pytest_tmp
- _pytest_integration

## Exact next step

Implement the Digital Project Twin foundation first, referencing canonical project/site/study/document/drawing/asset/report/proposal/quote identities.
Then add Asset Registry hierarchy and connect both to the existing project activation lifecycle.

No dependency-graph rewrite should occur until the canonical graph extension design is fixed.
