# Phase 20 — Documentation Finalization

Date: 2026-10-05

## Authority

Documentation follows current code + tests + capability registry. Historical plans do not override
runtime truth.

## Canonical capability maturity

The static capability vocabulary is exactly:

1. IMPLEMENTED
2. FOUNDATION_ONLY
3. HOST_REQUIRED
4. EXTERNAL_CREDENTIAL_REQUIRED
5. NOT_IMPLEMENTED

Static maturity is distinct from runtime health, provider readiness, credential configuration and
previous host verification.

Examples:
- Google Solar: EXTERNAL_CREDENTIAL_REQUIRED
- Earth Engine: EXTERNAL_CREDENTIAL_REQUIRED
- Earth Engine solar query: FOUNDATION_ONLY
- SketchUp Desktop: HOST_REQUIRED
- Geocode provider: FOUNDATION_ONLY
- OCR runtime: FOUNDATION_ONLY

## Current public REST surfaces added in Phase 16

- POST /v1/rooftop/analyze
- POST /v1/documents/analyze
- POST /v1/datasheets/extract
- POST /v1/diagrams/generate
- POST /v1/engineering/pipeline/run

Existing provider-independent GIS REST routes remain available.

## Current MCP surface additions from Phase 16

- get_map_bbox
- roof_polygon_from_points
- measure_polygon
- measure_distance
- coordinate_to_local_xy
- true_scale_layout
- analyze_rooftop
- document_analyze
- datasheet_extract
- diagram_generate
- engineering_pipeline_run

Geocode/reverse_geocode remain excluded from MCP because the provider contract is FOUNDATION_ONLY.

## Authentication / authorization

Development may retain the legacy VIDA_API_TOKEN REST compatibility path.

Production uses:
- OIDC/JWKS resource-server validation;
- scope/role/resource authorization;
- explicit per-tool MCP policy;
- deny-by-default behavior for tools without policy;
- separate host/origin checks.

Host/origin validation is not authentication.

## Evidence / confidence

Canonical evidence origins:
- MEASURED
- DERIVED
- ASSUMED
- USER_PROVIDED
- EXTERNAL_SOURCE
- NOT_CHECKED

Origin is separate from quality, verification and confidence.

NOT_CHECKED remains visible downstream. Pipeline/report rendering may summarize existing engineering
truth but must not silently promote an unchecked domain.

## Rooftop / geospatial truth

Implemented:
- CRS-safe polygon/distance operations;
- map bbox;
- ordered roof polygon;
- local XY;
- KML;
- true-scale layout;
- roof plane/tilt/azimuth from explicit 3D points;
- usable area, setbacks and explicit exclusions/obstacles;
- portrait/landscape packing;
- module count;
- DC capacity only when Pmax is evidenced.

Limitations:
- no survey/cadastral/legal-boundary certification;
- no generic automatic satellite roof reconstruction claim;
- no automatic obstacle detection unless explicit provider/source geometry exists;
- no structural certification.

## Document / datasheet truth

Implemented:
- native-first PDF analysis;
- conservative table extraction;
- embedded-figure metadata;
- deterministic Markdown/JSON;
- supported deterministic datasheet parameter extraction;
- public document/datasheet REST + MCP surfaces.

FOUNDATION_ONLY:
- OCR runtime;
- broader universal datasheet intelligence.

NOT_IMPLEMENTED:
- automatic official-source datasheet discovery/ingestion.

## Diagram truth

Implemented:
- typed source-linked Diagram model;
- deterministic JSON;
- deterministic Mermaid;
- GridNetwork logical SLD;
- project workflow;
- SCADA architecture visualization;
- authenticated REST/MCP generation.

Diagrams visualize/reference engineering truth and do not create an independent engineering model.
No breaker/switch/meter/inverter/PV-array is invented when absent from the source model.

Not implemented:
- SVG/DOT/draw.io renderers;
- live SCADA control;
- protection design from diagram projection.

## Shading / tracker / bifacial truth

Implemented:
- explicit-geometry direct-beam 3D shading;
- single-axis tracker runtime;
- bifacial infinite-sheds runtime.

FOUNDATION_ONLY:
- integrated full 3D layout/shading optimizer;
- automatic roof/terrain reconstruction;
- broader diffuse-scene reconstruction.

## Reporting truth

Implemented output forms include:
- JSON;
- CSV where supported;
- deterministic Markdown engineering report;
- deterministic Diagram JSON/Mermaid.

DOCX/PDF/XLSX engineering report rendering is not claimed by the backend core.

## Phase 20 drift corrections

Corrected stale historical wording in:
- README.md
- docs/ARCHITECTURE.md
- docs/ENGINEERING_METHODS.md
- docs/MCP.md
- docs/DEPLOYMENT.md
- docs/source_review/DIAGRAM_API_RUNTIME.md
- docs/source_review/GEOSPATIAL_AND_PROVIDER_ARCHITECTURE.md
- docs/source_review/ROOFTOP_INTELLIGENCE_RUNTIME.md
- docs/source_review/DOCUMENT_INTELLIGENCE_RUNTIME.md
- docs/source_review/DOCUMENT_INTELLIGENCE_V2.md
- docs/source_review/UNIFIED_ENGINEERING_PIPELINE.md

## Persian font source policy

Curated source pack:
D:\Vida_PVSolar_AI_Files\VIDA_PVSOLAR_ROOT_USEFUL_DELTA_2026-10-04\VIDA_PERSIAN_FONT_SOURCES_2026-10-05

B Nazanin is REFERENCE_ONLY. Do not vendor or redistribute its binary.

Font sources affect Persian UI/report rendering only; they are not engineering runtime dependencies.

## Validation requirement

Phase 20 completes only after:
- canonical release generator succeeds;
- feature/capability registry drift tests pass;
- MCP inventory/policy parity remains exact;
- documentation searches show no known stale claims from the Phase 20 checklist.
