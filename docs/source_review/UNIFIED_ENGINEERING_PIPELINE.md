# Unified Engineering Pipeline Runtime v1

Date: 2026-10-05

## Purpose

The Unified Engineering Pipeline is a facade over existing Vida engineering engines. It does not
replace or duplicate the existing Design Compiler, rooftop intelligence, simulation, finance,
EngineeringPackage, Diagram API, or StudyManifest.

Primary implementation:

- `app/platform/engineering_pipeline.py`
- `app/services/engineering_pipeline.py`

Reused source-of-truth engines:

- `app/platform/workflow.py::compile_design`
- `app/services/rooftop_intelligence.py::analyze_rooftop`
- `app/platform/package.py::EngineeringPackage`
- `app/services/diagram.py`
- `app/platform/reproducibility.py::StudyManifest`

## Request boundary

The facade accepts:

- study ID;
- project ID;
- optional site reference;
- optional latitude/longitude pair;
- optional RooftopStudyRequest;
- optional DesignRequirements;
- optional GridNetwork.

DesignRequirements remains the canonical engineering design input model.
The pipeline does not create a second module/inverter/string/simulation/finance schema.

## Location and geometry

A completely empty site/design request fails closed with:

`REQUEST_LOCATION`

Explicit supplied geometry may support local geometric/electrical work without geographic
coordinates. In that case the pipeline proceeds with a warning:

`GEOGRAPHIC_LOCATION_NOT_PROVIDED`

This does not claim provider/weather geolocation capability.

## Rooftop stage

When RooftopStudyRequest is supplied, the existing Rooftop Intelligence v2 runtime is called.

The facade carries forward:

- gross/usable area;
- selected portrait/landscape orientation;
- module count;
- DC capacity only when Pmax is evidenced;
- selection reason;
- canonical evidence;
- blockers/warnings.

Rooftop BLOCKED remains pipeline-blocking.

## Engineering stage

When DesignRequirements is supplied, the existing `compile_design()` runtime executes unchanged.

The facade reads, rather than recalculates:

- layout section;
- module/inverter/string/MPPT sections;
- loss/yield summaries;
- hourly simulation/energy-flow/reliability sections;
- finance;
- BOM;
- BOQ.

No independent equations are introduced in the pipeline layer.

## Simulation semantics

The stage is named `SIMULATION`, not `SIMULATION_8760`.

This is deliberate because the underlying compiler supports both partial and calendar-year
simulation.

A simulation result may make the pipeline `SIMULATION_READY`, but the facade does not label a
partial simulation as 8760.

If no simulation result exists:

- stage status = NOT_CHECKED;
- no 8760 result is claimed.

## Finance semantics

The pipeline uses only finance output actually produced by the existing compiler.

Without finance assumptions/result:

- financial_summary = null;
- FINANCE stage = NOT_CHECKED or SKIPPED;
- NPV/LCOE/IRR are not invented.

## BOM / BOQ

BOM and BOQ come only from `EngineeringPackage` topology-derived sections:

- `30_bom`
- `31_boq`

If the selected topology has no supported quantity output, the facade leaves the corresponding
summary absent.

The pipeline does not create estimated cable lengths or material quantities.

## Diagram integration

A diagram is generated only when a real source model such as GridNetwork is supplied.

The current facade can generate a logical SLD hash reference through Diagram API v1.

No GridNetwork -> no SLD is invented.

## Engineering package

When compile_design produces an EngineeringPackage, the facade preserves the full canonical package
and adds a HASH_ONLY ArtifactReference using deterministic SHA-256.

The pipeline does not treat the package JSON blob itself as a rendered report.

## Engineering report

A deterministic Markdown presentation renderer is implemented in:

- `app/services/engineering_report.py`

It accepts only the canonical EngineeringPackage and performs no additional engineering
calculations. It preserves package status, sections, QA, blockers, limitations and provenance.

When a canonical EngineeringPackage exists:

- a HASH_ONLY text/markdown report reference is created;
- ENGINEERING_REPORT is SUCCESS or PARTIAL according to the package status;
- REPORT_READY means a deterministic report artifact exists, not that every engineering domain was checked.

A PARTIAL package may therefore have a report while finance, simulation or other sections remain
NOT_CHECKED. Those limitations remain visible in the report and stage results.

Without an EngineeringPackage, no report is generated and the report stage remains NOT_CHECKED.

## StudyManifest

Every pipeline execution returns a DRAFT StudyManifest containing:

- study/project identity;
- execution timestamp;
- input hashes;
- declared DesignRequirements assumptions;
- package/diagram result artifact references;
- validation status;
- pipeline maturity state;
- source references where available.

The result also exposes a HASH_ONLY StudyManifest reference.

No secret/credential data are copied into the manifest.

## Pipeline states

Canonical pipeline states:

- INPUT_REQUIRED
- READY_FOR_GEOMETRY
- GEOMETRY_READY
- LAYOUT_READY
- ELECTRICAL_READY
- SIMULATION_READY
- FINANCE_READY
- REPORT_READY
- BLOCKED

State progression depends on actual outputs, not on requested configuration. REPORT_READY is reached only when a deterministic report artifact has actually been produced from a canonical EngineeringPackage; it does not imply that every optional engineering stage is complete.

## Confidence

Phase 15 does not invent a composite confidence score.

Detailed canonical evidence is returned and preserved. If evidence contains confidence metadata, the
facade still leaves the top-level composite confidence null and emits:

`NO_COMPOSITE_CONFIDENCE_SCORE`

A later policy may define an evidence aggregation method if validated.

## Public API boundary

The backend service is implemented and Phase 16 exposes it through authenticated REST and MCP:

- REST: `POST /v1/engineering/pipeline/run`
- MCP: `engineering_pipeline_run`

Both surfaces use the canonical `UnifiedEngineeringPipelineRequest` and the same backend runtime.

MCP remains deny-by-default through the explicit ENGINEERING policy entry.

## Tests

Primary validation:

- `tests/test_unified_engineering_pipeline.py`
- `tests/test_platform_workflow.py`

Golden cases validate:

- empty input -> REQUEST_LOCATION / BLOCKED;
- existing Design Compiler output flows into the facade;
- finance result only when finance assumptions exist;
- partial hourly simulation is not called 8760;
- topology-derived BOM is preserved and unsupported BOQ remains absent;
- GridNetwork produces only a real hash-linked diagram;
- report_reference is present only when a canonical EngineeringPackage is rendered to deterministic Markdown;
- StudyManifest contains deterministic input/result references;
- project-ID mismatch is rejected before execution.

## Known limitations

The facade does not yet provide:

- automatic geocoding/provider selection;
- automatic roof extraction;
- automatic module/inverter selection beyond DesignRequirements candidate space;
- new electrical equations;
- a new 8760 engine;
- tariff inference;
- finance assumption inference;
- PDF/DOCX report rendering or presentation-specific styling beyond deterministic Markdown;
- automatic external provider selection/credential acquisition.

Those limitations are explicit rather than filled with guessed defaults.
