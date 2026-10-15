# Asset Registry Semantic Merge

Date: 2026-10-05
Status: IMPLEMENTATION_WRITTEN / TARGETED_TESTS_PENDING

## Canonical truth

AssetRegisterItem remains the canonical physical-asset record.

It owns:
- asset_id
- tag
- asset_type
- equipment_model_id
- datasheet_revision
- serial_number
- baseline_id
- location
- status
- evidence_ids

Asset Registry does not duplicate these fields.

## Registry role

Asset Registry adds project-scoped hierarchy/reference metadata:

Site context
-> System
-> Subsystem
-> Equipment
-> Component

The site is project context, not a fabricated AssetRegisterItem.

Each hierarchy node references exactly one existing canonical AssetRegisterItem.

## New models

app/platform/asset_registry.py:
- CanonicalAssetIndex
- AssetHierarchyReference
- AssetRegistrySnapshot
- AssetRegistryAuditEvent

app/services/asset_registry.py:
- validate_registry_against_canonical_assets
- validate_registry_twin_context
- create_asset_registry
- revise_asset_registry
- materialize_registry_view

## Fail-closed rules

Reject:
- unknown canonical asset IDs
- duplicate asset IDs
- tenant/project/site context mismatch
- unknown parent
- self-parent
- invalid hierarchy-level transitions
- hierarchy cycles
- duplicate document references
- Twin context mismatch
- non-sequential registry revisions
- same revision with different semantic hash
- site/Twin context mutation across persisted revisions

## Canonical view

materialize_registry_view() combines:
- hierarchy/reference metadata from AssetRegistrySnapshot
with
- current physical asset truth from AssetRegisterItem

This is a read view only.

A canonical AssetRegisterItem status/model/serial/evidence update is reflected without mutating the registry snapshot.

## Determinism

AssetRegistrySnapshot provides:
- deterministic semantic serialization
- SHA-256 semantic hash
- asset ordering normalization
- document-reference ordering normalization

Timestamps are excluded from semantic hash.

## Persistence

No second persistence subsystem was created.

Asset Registry revisions and audit events are added to the existing project-delivery SQLite store.

Schema:
- project-delivery schema_version: 1.2
- migration_version: 3

Tables:
- asset_registry_revision
- asset_registry_audit

Read/write scope:
tenant_id + project_id + registry_id

Historical revisions are immutable.

## Twin integration

Registry creation requires matching:
- tenant_id
- project_id
- site_id
- twin_id

Digital Project Twin remains a reference/index layer.
Asset Registry remains a hierarchy/reference layer.
AssetRegisterItem remains physical asset truth.

## API/MCP boundary

No REST or MCP Asset Registry surface is exposed yet.
No capability-registry promotion is made yet.

## KnowledgeGraph boundary

Asset Registry is not yet connected to KnowledgeGraph in this phase.

Graph integration begins only after targeted Asset Registry domain/persistence tests are green.

No second dependency graph will be created.

## Tests written

tests/test_asset_registry.py covers:
- canonical context/hierarchy
- unknown canonical asset rejection
- cross-context rejection
- invalid hierarchy rejection
- cycle rejection
- no canonical payload duplication
- canonical truth materialization
- deterministic hash
- immutable revision persistence
- audit history
- tenant-scoped reads
- persisted context immutability

## Next exact step

Run targeted Asset Registry + lifecycle + project-delivery + Twin regression using project-local pytest basetemp.

Only after 0 failed / 0 errors:
connect Asset Registry references to existing app/platform/graph.py::KnowledgeGraph.


## KnowledgeGraph integration

Status: IMPLEMENTATION_WRITTEN / REGRESSION_PENDING

Asset Registry now integrates into the existing:
app/platform/graph.py::KnowledgeGraph

No second dependency graph exists.

Graph direction:
DIGITAL_TWIN -> ASSET_REGISTRY -> ASSET

This direction avoids a dependency cycle and means:
- a changed canonical asset marks Asset Registry stale
- staleness then propagates to Digital Project Twin
- any downstream report/result depending on the Twin is also stale

Changes:
- KnowledgeGraph NodeType now includes ASSET_REGISTRY.
- Asset Registry integration requires an existing matching DIGITAL_TWIN graph node.
- canonical asset graph nodes are reused where compatible.
- explicit existing asset hashes are checked against canonical AssetRegisterItem payload hashes.
- Asset Registry node uses registry revision + deterministic semantic hash.
- registry node conflicts fail closed.
- asset node type/hash conflicts fail closed.

Graph tests cover:
- Registry + asset node insertion
- Twin -> Registry and Registry -> Asset dependency edges
- canonical asset change -> Registry/Twin/downstream stale propagation
- Registry/Twin trace to canonical assets
- missing Twin graph node rejection
- Registry semantic conflict rejection
- explicit asset hash conflict rejection

REST/MCP and capability-registry promotion remain blocked pending regression.
