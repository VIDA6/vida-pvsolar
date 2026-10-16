# Canonical CAD / AutoCAD Semantic Merge

Date: 2026-10-05
Status: IMPLEMENTATION_WRITTEN / TARGETED_TESTS_PENDING

## Architecture boundary

CAD is a provider-neutral presentation/export model.

Engineering truth remains upstream in canonical Vida records.

ControlledDocument remains the canonical drawing/document lifecycle record.
CAD does not own:
- document approval state
- issued/as-built approval semantics
- engineering equipment truth
- topology truth
- ratings/capacities
- human approval identity

No second document lifecycle was created.

## Canonical files

Added:
- app/platform/cad.py
- app/services/cad.py
- app/services/cad_validation.py
- app/services/cad_preview.py
- app/adapters/dxf_ezdxf.py
- tests/test_cad_foundation.py

Changed:
- app/sql/project_delivery.sql
- app/services/project_delivery_storage.py
- tests/test_project_delivery.py

## Canonical references

CAD uses CanonicalCADReferenceIndex.

Supported reference kinds:
- PROJECT
- SITE
- STUDY
- ASSET
- DOCUMENT
- DRAWING
- REPORT
- CALCULATION
- RESULT
- REQUIREMENT
- TEST
- EVIDENCE
- TOPOLOGY

Unknown references fail closed.

Engineering CAD entities require explicit engineering_reference_id.
Presentation-only annotation/titleblock/generic entities may omit engineering references.

## ControlledDocument binding

CADDocument stores:
- controlled_document_id
- controlled_document_revision

Validation requires exact match to an existing ControlledDocument.

CAD-compatible controlled document types:
- DRAWING
- SLD
- AS_BUILT

An ISSUED ControlledDocument requires a CAD title block.

CAD does not duplicate ControlledDocument.status.

## Geometry rules

Explicit:
- coordinate system
- drawing units
- EPSG/UTM requirements
- finite coordinate limits
- non-zero lines
- layer integrity
- block integrity
- title-block unit consistency

CAD geometry is deterministic and provides:
- geometry_hash()
- semantic_hash()

Stable entity IDs drive semantic revision comparison.

## Persistence

CAD revisions reuse the existing project-delivery SQLite store.

Schema:
- project-delivery schema_version: 1.5
- migration_version: 6

Tables:
- cad_document_revision
- cad_document_audit

Persistence enforces:
- tenant/project/cad_document/revision identity
- immutable same-revision semantic hash
- previous revision required
- site/study/controlled_document identity immutable
- tenant-scoped reads
- audit hashes and actor identity

## Preview

app/services/cad_preview.py provides dependency-light SVG preview.

The preview:
- preserves stable entity IDs
- escapes text
- does not execute scripts
- is not an engineering-validation substitute

## DXF adapter

app/adapters/dxf_ezdxf.py is an OPTIONAL adapter.

Current state:
- ezdxf is not added to requirements.txt
- adapter checks dependency availability at runtime
- missing dependency fails explicitly
- application/domain logic does not import ezdxf objects
- imported generic DXF entities do not become engineering truth automatically

Capability maturity until dependency/runtime validation:
DXF_ADAPTER = FOUNDATION_ONLY

## DWG / AutoCAD Desktop boundary

Native DWG support is NOT_IMPLEMENTED in the backend.

AutoCAD Desktop integration remains HOST_REQUIRED.

The DXF adapter explicitly reports:
native_dwg_support = false

No fake DWG support or AutoCAD automation is claimed.

## Relationship to Diagram

app/platform/diagram.py remains the logical/topology visualization model.

CAD is distinct:
- Diagram = logical/system representation
- CAD = coordinate/layer/entity drawing representation

Diagram was not replaced or duplicated.

## API/MCP boundary

No new CAD REST/MCP tool is exposed yet.
No capability-registry promotion is made yet.

## KnowledgeGraph boundary

CAD is not connected to KnowledgeGraph in this first gate.

Only after targeted CAD domain/persistence tests are green:
- connect CAD revision/reference lineage to existing KnowledgeGraph
- do not create a second dependency graph

## Tests written

tests/test_cad_foundation.py covers:
- ControlledDocument binding
- canonical tenant/project/site/study context
- engineering reference requirement
- unknown reference rejection
- non-finite coordinates
- zero-length geometry
- CRS requirements
- no duplicate document lifecycle state
- ISSUED title-block requirement
- title-block unit consistency
- deterministic geometry/semantic hashes
- stable-ID semantic diff
- safe SVG preview
- independent validation hashes
- optional DXF adapter boundary
- explicit no-DWG claim
- immutable revision persistence
- tenant-scoped persistence
- CAD context immutability

## Next exact step

Run CAD targeted regression.

Required:
0 failed / 0 errors

Only after green:
integrate CAD lineage into existing KnowledgeGraph.


## KnowledgeGraph integration

Status: IMPLEMENTATION_WRITTEN / REGRESSION_PENDING

CAD lineage now integrates into the existing:
app/platform/graph.py::KnowledgeGraph

No second dependency graph exists.

New KnowledgeGraph node types:
- CAD_DOCUMENT
- TOPOLOGY

Dependency direction:
CAD_DOCUMENT
-> ControlledDocument / DOCUMENT
-> canonical engineering source references

CAD_DOCUMENT also depends directly on explicit canonical references used by:
- source_reference_ids
- coordinate-system source reference
- engineering CAD entities
- engineering entities inside CAD blocks

Reference kinds map to existing graph node types:
- PROJECT -> PROJECT
- SITE -> SITE
- STUDY -> STUDY
- ASSET -> ASSET
- DOCUMENT -> DOCUMENT
- DRAWING -> DRAWING
- REPORT -> REPORT
- CALCULATION -> CALCULATION
- RESULT -> RESULT
- REQUIREMENT -> REQUIREMENT
- TEST -> TEST
- EVIDENCE -> EVIDENCE
- TOPOLOGY -> TOPOLOGY

Graph semantics:
- canonical engineering source changes can stale the CAD revision
- downstream reports/packages depending on CAD become stale transitively
- trace(CAD_DOCUMENT) reaches its controlled document and engineering references
- matching existing canonical nodes are reused
- reference type/revision/hash conflicts fail closed
- existing CAD node revision/hash conflicts fail closed

CAD remains presentation/export only.
KnowledgeGraph does not grant CAD authority over canonical engineering truth.

Graph tests added:
- CAD node/reference insertion
- source-change stale propagation
- downstream report propagation
- CAD trace to canonical references
- matching-node reuse
- reference hash conflict rejection
- CAD semantic conflict rejection

Native DWG remains NOT_IMPLEMENTED.
AutoCAD Desktop remains HOST_REQUIRED.
DXF ezdxf adapter is IMPLEMENTED after runtime validation with ezdxf==1.4.4.

REST/MCP and capability-registry promotion remain blocked pending regression.


## DXF runtime gate result

Status: GREEN_COMPLETE

Result:
- 22 passed
- 0 failed
- 0 errors
- 0 skipped
- 3.88 s

Verified with:
- .venv-pc06
- ezdxf==1.4.4

DXF canonical import/export is now runtime-validated.

This does not change:
- NATIVE_DWG = NOT_IMPLEMENTED
- AUTOCAD_DESKTOP = HOST_REQUIRED
