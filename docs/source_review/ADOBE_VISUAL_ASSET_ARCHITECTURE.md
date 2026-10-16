# Adobe / Visual Asset Lineage Semantic Merge

Date: 2026-10-05
Status: TARGETED_GREEN / KNOWLEDGE_GRAPH_INTEGRATION_WRITTEN / GRAPH_TESTS_PENDING

## Canonical ownership

Vida owns visual provenance.

Adobe or any other provider may transform/render assets, but does not own:
- engineering evidence truth
- report approval truth
- visual lineage
- canonical hashes
- engineering annotation identity

No provider-specific runtime is required for this foundation.

## New Vida-native models

app/platform/visual_assets.py:
- CanonicalVisualReference
- CanonicalVisualReferenceIndex
- VisualTransformation
- VisualAsset
- VisualAssetIndex
- AnnotationGeometry
- EngineeringAnnotation
- VisualAssetAuditEvent

app/services/visual_assets.py:
- validate_visual_asset
- create_original_visual_asset
- derive_visual_asset
- validate_annotation

## Engineering evidence boundary

An ENGINEERING_EVIDENCE visual asset must originate from a canonical EVIDENCE reference.

Engineering evidence rejects:
- generative transformations
- BACKGROUND transformations
- COMPOSITION transformations
- PRESENTATION_ONLY classification

Presentation art is distinct from engineering evidence.

## Original-file immutability

An ORIGINAL visual asset cannot have a parent or transformation history.

A changed image/file is a new derived VisualAsset with:
- new asset_id
- new file_hash
- explicit parent_asset_id
- explicit original_asset_id
- transformation history

Revision metadata for the same asset_id may not replace file bytes.

## Report linkage

VisualAsset does not own report lifecycle truth.

approved_for_report requires at least one canonical REPORT reference.
Report references must resolve through CanonicalVisualReferenceIndex.

Existing EngineeringReport / ReportArtifact remain canonical report objects.

## Annotation linkage

EngineeringAnnotation must reference:
- a known VisualAsset
- canonical references for source/geometry references when supplied

Annotations do not mutate the underlying original evidence asset.

## Persistence

No second persistence subsystem was created.

Visual asset revisions reuse the existing project-delivery SQLite store.

Schema:
- project-delivery schema_version: 1.6
- migration_version: 7

Tables:
- visual_asset_revision
- visual_asset_audit

Persistence enforces:
- tenant/project/asset/revision identity
- immutable same-revision semantic hash
- previous revision required
- site/study/source/lineage context immutable
- file bytes immutable for a stable asset_id
- tenant-scoped reads
- actor audit trail

## Adobe provider boundary

Not merged into backend runtime in this gate:
- AdobeJob
- Adobe provider API contracts
- Photoshop Desktop automation
- Acrobat/Express connector actions

Capability maturity:
- VISUAL_ASSET_LINEAGE = IMPLEMENTED
- ENGINEERING_ANNOTATION = IMPLEMENTED
- ADOBE_PROVIDER_ADAPTER = FOUNDATION_ONLY
- PHOTOSHOP_DESKTOP = HOST_REQUIRED
- ADOBE_BACKEND_API = NOT_IMPLEMENTED

## Tests written

tests/test_visual_assets.py covers:
- canonical EVIDENCE source for engineering evidence
- original root immutability
- derived parent/original lineage
- generative/compositional evidence rejection
- presentation art separation
- canonical REPORT linkage
- unknown lineage rejection
- annotation traceability
- deterministic semantic hash
- immutable persistence
- tenant isolation
- audit history
- prevention of file-byte replacement

## KnowledgeGraph integration

Targeted domain/persistence/report regression is GREEN:
- 89 passed
- 0 failed
- 0 errors
- 1 warning
- 32.37s

The implementation now reuses app/platform/graph.py::KnowledgeGraph.

Node types added:
- VISUAL_ASSET
- VISUAL_ANNOTATION

Dependency direction:
- VISUAL_ASSET -> canonical source
- DERIVED VISUAL_ASSET -> parent/original visual lineage
- REPORT -> visual asset consumed by that report
- VISUAL_ANNOTATION -> visual asset / canonical annotation references

Presentation art remains presentation art. Graph linkage does not promote it to engineering evidence.

No second dependency graph was created.

## Next exact step

Run Visual Asset + KnowledgeGraph regression.

Required:
0 failed / 0 errors
