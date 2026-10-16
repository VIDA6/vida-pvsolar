# Phase 16 — REST / MCP Engineering Surface

Date: 2026-10-05

## Policy

Only capabilities with:

- typed input schema;
- executable backend path;
- explicit failure behavior;
- capability-registry entry;
- tests;
- authorization policy;

are exposed.

MCP remains deny-by-default through `MCP_TOOL_POLICIES`.

All Phase 16 engineering tools require the engineering scope/roles in authenticated deployments.
No unauthenticated mutation endpoint was added.

## Newly exposed mature MCP tools

GIS / map:

- `get_map_bbox`
- `roof_polygon_from_points`
- `measure_polygon`
- `measure_distance`
- `coordinate_to_local_xy`
- `true_scale_layout`

Engineering/product:

- `analyze_rooftop`
- `document_analyze`
- `datasheet_extract`
- `diagram_generate`
- `engineering_pipeline_run`

Existing REST GIS endpoints remain the canonical REST surface for GIS operations.

## New REST endpoints

- POST `/v1/rooftop/analyze`
- POST `/v1/documents/analyze`
- POST `/v1/datasheets/extract`
- POST `/v1/diagrams/generate`
- POST `/v1/engineering/pipeline/run`

The REST and MCP product endpoints reuse the same Pydantic request models and shared execution
helpers where applicable.

## Shared request contracts

`app/platform/api_surface.py` defines:

- `DocumentAnalyzeRequest`
- `DatasheetExtractRequest`
- `DiagramGenerateRequest`

`UnifiedEngineeringPipelineRequest` and `RooftopStudyRequest` remain their existing canonical
domain contracts.

No duplicate engineering schema is introduced for public transport.

## Document input boundary

`document_analyze` accepts:

- basename filename;
- supported MIME type;
- base64 payload;
- optional manufacturer/model candidates.

It does not accept an arbitrary server-local path.

The existing Document Intelligence file-size/page-count/native-first/OCR boundaries remain
authoritative.

OCR availability is not promoted by this API surface. OCR remains independently classified.

## Datasheet boundary

`datasheet_extract` is read-only.

It uses the concrete conservative parameter extractor for the supported PV-module, inverter and
battery labels/units.

It does not mutate the equipment catalog.

Conflicts remain CONFLICTING and are returned, not overwritten.

## Diagram boundary

`diagram_generate` currently accepts explicit source models for:

- SLD from GridNetwork;
- SCADA architecture;
- project workflow references.

Output:

- canonical Diagram model;
- deterministic JSON;
- deterministic Mermaid.

It does not invent protection devices, meters, PV assets or controls that are absent from source
models.

## Unified pipeline boundary

`engineering_pipeline_run` executes the existing Unified Engineering Pipeline v2.

The public surface does not add new calculations or inferred assumptions.

The pipeline continues to preserve:

- NOT_CHECKED / SKIPPED stages;
- EngineeringPackage;
- topology-derived BOM/BOQ;
- source-linked diagrams;
- deterministic Markdown report presentation;
- Draft StudyManifest;
- blockers/warnings/evidence.

## GIS boundary

MCP now exposes mature provider-independent geometry operations.

The following are deliberately NOT exposed as MCP tools:

- `geocode`
- `reverse_geocode`

Reason:

`geocode_provider_contract` remains FOUNDATION_ONLY and no validated concrete provider is
configured as the canonical implementation.

The existing REST geocode routes remain fail-closed and return provider-unconfigured behavior.

## Authorization

Every newly exposed MCP tool has an explicit entry in `MCP_TOOL_POLICIES` with engineering scope.

The canonical tool set and policy set are validated to be exact peers:

- no exposed tool without policy;
- no orphan policy entry.

REST POST operations pass through the existing REST authorization middleware and require
engineering authorization in non-development authenticated configurations.

## Response bounds

MCP product responses reuse the existing 1 MiB response bound.

This is especially relevant to:

- true-scale layouts;
- document analysis;
- datasheet extraction;
- diagrams;
- unified engineering pipeline output.

Larger workflows should use narrower sections/artifact references rather than silently returning
unbounded payloads.

## External-provider exclusions

This phase does not promote:

- Google Solar beyond EXTERNAL_CREDENTIAL_REQUIRED;
- Earth Engine resource queries beyond their current maturity;
- OCR beyond FOUNDATION_ONLY/provider-bound readiness;
- geocoding beyond FOUNDATION_ONLY;
- desktop PVsyst/SAM/SketchUp beyond HOST_REQUIRED.

Static maturity and runtime readiness remain separate.

## Tests

Primary transport/security validation:

- `tests/test_mcp_wiring.py`
- `tests/test_security_policy_matrix.py`
- `tests/test_capability_registry_v2.py`
- `tests/test_feature_registry_semantics.py`

Phase 16 transport tests execute each newly exposed mature MCP tool through the real MCP transport in
both stateless and stateful modes.

The new REST product endpoints are also executed with authenticated typed payloads.

Latest Phase 16 targeted surface bundle:

- 114 passed
- 0 failed
- 1 warning
- 46.53s

The warning is the existing Starlette TestClient / anyio deprecation warning.

## Persian font source library

The separately curated Persian font source library is a typography asset/build reference and not a
Phase 16 runtime dependency.

Open-source preferred families and licenses are already recorded in
`ENERGY_INTELLIGENCE_SOURCE_USAGE_REGISTER.md`.

B Nazanin remains REFERENCE_ONLY / LICENSE_UNVERIFIED and is not vendored or redistributed.
