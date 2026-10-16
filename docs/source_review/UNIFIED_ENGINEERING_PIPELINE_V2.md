# Unified Engineering Pipeline v2

Date: 2026-10-05

## Purpose

The pipeline is an orchestration facade over existing Vida engines. It does not duplicate
engineering equations.

Execution chain, where inputs are actually available:

location/site reference
→ geometry/rooftop
→ layout
→ string/inverter compatibility
→ yield or hourly simulation
→ finance
→ BOM/BOQ
→ EngineeringPackage
→ source-linked diagram(s)
→ deterministic Markdown engineering report
→ StudyManifest.

## State model

- INPUT_REQUIRED
- READY_FOR_GEOMETRY
- GEOMETRY_READY
- LAYOUT_READY
- ELECTRICAL_READY
- SIMULATION_READY
- FINANCE_READY
- REPORT_READY
- BLOCKED

REPORT_READY means a deterministic report artifact reference exists. It does not mean construction
approval or that every professional discipline has been verified.

## Fail-closed behavior

- no location/site/geometry → REQUEST_LOCATION / BLOCKED
- no rooftop geometry → rooftop stage skipped unless explicit design geometry exists
- no usable module/electrical evidence → design compiler can block or remain partial
- no hourly simulation basis → no 8760 claim
- no finance assumptions/yield → no NPV/LCOE/IRR claim
- no canonical topology/GridNetwork → no diagram invented
- no EngineeringPackage → no engineering report artifact

## Engine reuse

The facade reuses:

- Rooftop Intelligence v2
- Design Compiler
- module/string/inverter compatibility
- solar-physics/yield adapters
- hourly simulation
- finance
- EngineeringPackage/BOM/BOQ
- Diagram API
- reproducibility / StudyManifest

## Report renderer

`app/services/engineering_report.py` renders Markdown from the canonical EngineeringPackage.

It performs no new engineering calculation.

It preserves:

- package status
- canonical sections
- QA
- blockers
- limitations
- evidence/calculation/topology counts
- construction_ready=false semantics

The report SHA-256 is recorded as an ArtifactReference and included in StudyManifest results.

## Topology diagram

When the EngineeringPackage contains canonical Topology components/connections, the pipeline can
render a logical source-linked SLD-style diagram.

Only canonical topology components and connections are rendered.

No breaker, switch, protection device, meter, cable route or grid asset is manufactured when absent.

Aggregate MODULE components may be displayed as PV_ARRAY nodes for visualization while preserving
source_kind=MODULE metadata.

## Reproducibility

Pipeline inputs are hashed with the Phase 5 deterministic hashing contract.

StudyManifest records:

- study/project IDs
- request/design/rooftop/grid input hashes when present
- source references
- assumptions
- result artifact references
- validation status
- maturity/state

The current facade creates a DRAFT manifest. Approval/revision workflow remains separate.

## Limitations

- no provider/geocoder/weather data is fabricated
- no tariff/financial default is invented
- no composite confidence score is manufactured
- missing downstream stages remain NOT_CHECKED/SKIPPED
- the report is Markdown presentation, not a signed engineering deliverable
- construction_ready remains controlled by EngineeringPackage and is false
- public REST/MCP exposure is handled only in Phase 16 with authorization and failure mapping
