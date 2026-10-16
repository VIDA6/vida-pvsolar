# VIDA Backend Gap-Closure Report — 2026-10-05

## Executive status

The backend gap-closure program for the current `vida-v1.1.0-rc2-hardening` working tree is complete.

Final verified snapshot:
- Branch: `vida-v1.1.0-rc2-hardening`
- HEAD: `2e24c479a37716cb4de8f7fa9e942bf28c1948aa`
- Python: 3.12.10
- Main environment: `.venv-pc06`
- Isolated gas/pandapipes environment: `.venv-pandapipes`
- Primary final full regression: **1161 passed / 0 failed / 18 warnings / 412.36s**
- Independent confirmation full regression: **1161 passed / 0 failed / 18 warnings / 433.00s**
- Main `pip check`: **No broken requirements found**
- Pandapipes `pip check`: **No broken requirements found**
- Generated registry: **172 domain features / 64 MCP tools / 64 MCP policies**
- Unmerged Git paths: **none**
- `git diff --check`: **clean**
- No push, merge, deploy, plugin publish, production DB mutation or secret rotation performed.

The working tree remains intentionally dirty and must not be destructively cleaned.

## Test-program summary

### Historical baselines

Earlier historical full-suite baseline:
- 932 passed
- 0 failed
- 14 warnings

Authoritative baseline before finalization:
- 962 passed
- 0 failed
- 14 warnings

### Final Phase 21 targeted validation

Required targeted engineering/security/API/registry groups:
- **287 passed**
- **0 failed**
- **9 warnings**
- **141.18s**

Warnings:
- existing Starlette/anyio TestClient deprecation;
- oemof.solph FutureWarning for legacy `max` versus `maximum`.

### Generated-artifact validation

Canonical release generator was executed twice against the same working tree.

Result:
- deterministic generated-artifact hash drift: **zero**
- registry/plugin/security parity group: **21 passed / 0 failed / 1 warning**

### Final complete regression

Final authoritative full-suite counts:
- **1161 passed**
- **0 failed**
- **18 warnings**

Primary final run:
- **412.36s**

Independent confirmation run on the same final working-tree state:
- **433.00s**

The identical pass/fail/warning counts across both complete runs are authoritative.
This result supersedes the previous 962-pass full-suite baseline.

A prior full-suite attempt during finalization observed failures while files were changing concurrently in the working tree. That run is not an authoritative baseline. The final 1161-pass result is from the current stable snapshot.

## Repository safety review

Final review:
- branch correct;
- HEAD correct;
- no unmerged paths;
- `git diff --check` clean;
- no temporary layout probe file left behind;
- both Python environments dependency-consistent;
- no destructive Git command used.

Working-tree inventory at final review:
- total status entries: 338
- tracked changed entries: 68
- untracked entries: 270

This is expected WIP. Do not interpret the dirty tree as a release defect and do not clean it destructively.

Git emitted Windows line-ending notices for files that will convert LF to CRLF if Git rewrites them. These are warnings, not diff-check failures.

## Capability maturity model

The canonical static capability states are:

1. `IMPLEMENTED`
2. `FOUNDATION_ONLY`
3. `HOST_REQUIRED`
4. `EXTERNAL_CREDENTIAL_REQUIRED`
5. `NOT_IMPLEMENTED`

Static maturity is separate from:
- current provider availability;
- credential configuration;
- host presence;
- previous desktop verification;
- transient health/readiness.

No capability is promoted to `IMPLEMENTED` merely because a config key, adapter stub or historical host observation exists.

## Final sensitive capability audit

| Capability | Final static status |
|---|---|
| PVsyst PAN/OND parsing/catalog validation | IMPLEMENTED |
| PVsyst Desktop execution | HOST_REQUIRED |
| SketchUp Desktop execution | HOST_REQUIRED |
| NREL SAM Desktop execution | HOST_REQUIRED |
| Google Solar | EXTERNAL_CREDENTIAL_REQUIRED |
| Earth Engine initialization/auth boundary | EXTERNAL_CREDENTIAL_REQUIRED |
| Earth Engine solar-resource query | FOUNDATION_ONLY |
| Earth Engine imagery/terrain/elevation query boundary | FOUNDATION_ONLY |
| Provider-neutral geospatial abstraction | IMPLEMENTED |
| Geocode provider contract | FOUNDATION_ONLY |
| OCR runtime | FOUNDATION_ONLY |
| Supported datasheet parameter extraction | IMPLEMENTED |
| Broader universal datasheet intelligence | FOUNDATION_ONLY |
| Automatic official-source datasheet ingestion | NOT_IMPLEMENTED |
| Diagram API | IMPLEMENTED |
| Rooftop Intelligence v2 | IMPLEMENTED |
| Direct-beam explicit-geometry 3D shading | IMPLEMENTED |
| Integrated automatic 3D layout/shading optimization | FOUNDATION_ONLY |
| Building-stock profile adapters | FOUNDATION_ONLY |

## Major completed backend areas

### Scientific property testing

Hypothesis was added to development requirements and used to lock scientific invariants.

A real floating-point edge case in adequacy storage energy was found and fixed by clamping post-discharge stored energy to valid bounds.

### Psychrometrics

Existing CoolProp is the runtime basis.

PsychroLib is validation/reference only and was not introduced as a runtime dependency.

### Reproducibility / dataset contract

Vida-native contracts now provide:
- deterministic canonical hashing;
- DatasetManifest;
- dataset field/schema/lineage contracts;
- stable scenario records;
- engine/dependency snapshots;
- StudyManifest;
- immutable issued/approved study snapshots;
- package indexes;
- secret exclusion.

RO-Crate-Py and Frictionless remain architecture references, not runtime dependencies.

### Capacity expansion

The validated current capacity-expansion foundations and oemof.solph storage/transfer investment paths remain covered by dedicated tests.

The program does not claim deeper scalable multi-period planning beyond the implemented scope.

### Capability Registry v2

Registry truth is machine-readable and generated.

Final counts:
- 172 domain features;
- 64 MCP tools;
- 64 tool policies;
- 317 numbered legacy-scope items;
- 145 Master Engineering items;
- 256 Professional Maturity items.

### Geospatial facade

Implemented:
- CRS-safe bbox;
- roof polygon from points;
- polygon/distance measurement;
- local XY;
- KML;
- true-scale module layout;
- canonical metric-context packing without a projected -> WGS84 -> UTM round-trip;
- 1 micrometre numerical containment tolerance for coincident CRS/rotation boundaries;
- geometry/input safety limits.

Geocoding remains provider-bound and FOUNDATION_ONLY.

### Rooftop Intelligence v2

Implemented for explicit/user/provider geometry:
- gross/usable area;
- setbacks;
- exclusions and supplied obstacles;
- optional roof-plane fitting from explicit 3D points;
- portrait/landscape layout alternatives;
- deterministic selection;
- module count;
- DC capacity only when Pmax is evidenced;
- evidence/provenance preservation.

Not claimed:
- automatic satellite roof reconstruction;
- automatic LiDAR reconstruction;
- automatic obstacle detection;
- survey/legal-boundary certification;
- structural certification.

### Provider abstraction

Normalized provider contracts now separate:
- configured state;
- live readiness;
- no coverage;
- no usable geometry;
- error;
- foundation-only.

Google Solar:
- missing credential -> CONFIGURATION_REQUIRED;
- provider 404 -> NO_COVERAGE;
- no explicit validated footprint -> NO_USABLE_GEOMETRY;
- no bounding-box-to-roof fabrication.

Earth Engine:
- initialization/auth boundary exists;
- no unsupported dataset query is claimed.

### Evidence / confidence normalization

Canonical evidence origins:
- MEASURED
- DERIVED
- ASSUMED
- USER_PROVIDED
- EXTERNAL_SOURCE
- NOT_CHECKED

Origin is separate from confidence, verification and quality.

No arbitrary composite confidence score was invented.

### Equipment Catalog hardening

Real catalog audit:
- schema 2.2
- migration 6
- total 24,792 records
- PV modules 21,536
- inverters 3,245
- batteries 11
- 24,787 VERIFIED
- 5 UNVERIFIED

No battery catalog padding with invented generic specs.

### Document Intelligence v2

Implemented:
- native-first PDF text extraction;
- conservative table parsing;
- embedded figure metadata;
- deterministic Markdown;
- deterministic structured JSON;
- rule-based datasheet detection;
- supported deterministic parameter extraction;
- provenance preservation.

OCR remains FOUNDATION_ONLY unless a concrete runtime/service is live-validated.

Automatic official-source datasheet discovery/ingestion remains NOT_IMPLEMENTED.

### Diagram API

Vida-owned typed engineering diagrams now provide:
- deterministic JSON;
- deterministic Mermaid;
- stable source-linked identities;
- GridNetwork logical SLD;
- project workflow;
- SCADA architecture visualization.

No missing breaker/switch/meter/PV/inverter device is invented merely to make a diagram look complete.

No live SCADA/control claim is implied by a diagram.

### Unified Engineering Pipeline v2

The unified pipeline is a facade over existing engines rather than a parallel calculator.

It preserves:
- rooftop results;
- Design Compiler outputs;
- EngineeringPackage;
- finance only when actually computed;
- simulation only when actually executed;
- topology-derived BOM/BOQ;
- diagrams;
- canonical evidence;
- Draft StudyManifest;
- deterministic Markdown engineering report.

Report rendering does not add engineering calculations or promote `NOT_CHECKED` domains.

### REST / MCP public surfaces

Phase 16 authenticated REST additions:
- `POST /v1/rooftop/analyze`
- `POST /v1/documents/analyze`
- `POST /v1/datasheets/extract`
- `POST /v1/diagrams/generate`
- `POST /v1/engineering/pipeline/run`

MCP additions:
- `get_map_bbox`
- `roof_polygon_from_points`
- `measure_polygon`
- `measure_distance`
- `coordinate_to_local_xy`
- `true_scale_layout`
- `analyze_rooftop`
- `document_analyze`
- `datasheet_extract`
- `diagram_generate`
- `engineering_pipeline_run`

`geocode` and `reverse_geocode` remain intentionally excluded from MCP because the canonical provider is still FOUNDATION_ONLY.

### Security / input boundaries

Final public-surface hardening covers:
- body-size limits;
- geometry coordinate caps;
- document byte/page limits;
- NaN/Inf rejection;
- CRS validation;
- basename-only filename handling;
- path traversal rejection;
- no arbitrary local-file field;
- no command-execution input field;
- secret-like metadata rejection;
- safe provider/status output;
- public-error redaction.

Production auth model:
- OIDC/JWKS resource-server;
- scope/role/resource authorization;
- explicit MCP tool policy;
- deny by default.

A Phase 17 leakage gap where raw `ValueError` text could be returned by engineering/site REST facades was fixed using an explicit public-error-code whitelist.

Safe machine-readable Earth Engine solar-resource failure remains:
- `EARTH_ENGINE_SOLAR_RESOURCE_NOT_IMPLEMENTED`

### Cross-feature golden validation

Six subsystem-boundary golden cases are present:
1. rooftop;
2. CRS equivalence;
3. evidence origins;
4. datasheet provenance;
5. deterministic diagrams/no invented devices;
6. end-to-end engineering pipeline consistency.

Combined specialist regression for that phase passed without failures.

### Documentation finalization

Stale statements were corrected across README, architecture, MCP/security/deployment and source-review documents.

Current documentation distinguishes:
- supported document analysis versus automatic ingestion;
- direct 3D shading versus integrated reconstruction;
- tracker/bifacial runtime versus broader deferred scene modeling;
- development bearer compatibility versus production OIDC/MCP policy;
- deterministic Markdown reporting versus unimplemented PDF/DOCX/XLSX engineering report rendering.

## Persian font source policy

Curated source pack:
`D:\Vida_PVSolar_AI_Files\VIDA_PVSOLAR_ROOT_USEFUL_DELTA_2026-10-04\VIDA_PERSIAN_FONT_SOURCES_2026-10-05`

Audited families include open Persian font sources such as Vazirmatn, Estedad, Sahel, Lalezar, Markazi and Nika, with additional source/license documentation for Shabnam, Samim and Gandom.

`B Nazanin` remains `REFERENCE_ONLY`.

Do not vendor, redistribute or expose a B Nazanin binary from this project.

Font sources are UI/report resources, not engineering-runtime dependencies.

## Known warnings

Final full suite warnings are non-failing deprecations:
- Starlette TestClient / anyio BlockingPortal alias;
- oemof.solph legacy `max` versus `maximum` FutureWarnings.

These should be cleaned in a later dependency-maintenance pass but do not invalidate the final regression.

## Explicit next-batch boundaries

The following are intentionally not started during this finalization batch:

- Vida-native CRM runtime beyond FOUNDATION_ONLY;
- Technical Intake workflow;
- Study Orchestrator;
- CRM -> Engineering -> Project lifecycle;
- Support/Ticketing runtime;
- concrete OCR provider/runtime;
- geocode/reverse-geocode provider implementation;
- imagery provider expansion;
- automatic datasheet source discovery/ingestion;
- integrated 3D layout + shading optimization;
- WNTR runtime integration;
- Building / TEASER runtime integration;
- FLORIS runtime integration;
- scalable probabilistic adequacy depth;
- deeper multi-period capacity expansion;
- Dynamic Grid external-engine boundary.

These remain future work and must not be silently promoted in current capability truth.

## Final disposition

Backend gap-closure phases 0–22 are complete for the current working-tree snapshot.

Release-quality claims are limited to:
- locally verified code/tests;
- generated capability truth;
- deterministic artifacts;
- current static maturity boundaries.

No claim is made that production deployment, cloud credentials, desktop-host integrations or next-batch external engines are live merely because local backend contracts exist.
