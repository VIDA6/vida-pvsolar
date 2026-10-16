# Rooftop Intelligence Runtime v2

Date: 2026-10-05

## Scope

Rooftop Intelligence v2 is an orchestration layer over existing Vida engines. It does not replace:

- CRS-safe GIS and usable-area logic;
- `app/services/roof.py::fit_plane`;
- `app/services/roof.py::pack_modules`;
- the equipment master catalog;
- existing 3D shading services.

Runtime contracts:

- `app/platform/rooftop.py`
- `app/services/rooftop_intelligence.py`

## Supported source boundary

The current runtime is IMPLEMENTED when roof geometry is explicitly supplied by a user, survey, or
provider and module physical dimensions are available.

It does not claim automatic satellite roof extraction, automatic obstacle detection, or LiDAR
reconstruction.

## Normalized study

A `RooftopStudyRequest` contains:

- roof geometry and CRS;
- roof geometry source/confidence;
- edge setback;
- explicit exclusions;
- explicitly supplied obstacle geometry;
- a selected catalog module or explicit module dimensions;
- explicit layout reference direction;
- layout gaps and maximum module count;
- optional local metric XYZ/elevation points and plane source.

The result preserves the input roof geometry and evidence and returns gross/usable area, optional roof
plane, portrait/landscape alternatives, deterministic selection, module count and DC capacity when
supported.

## Roof plane

The existing `fit_plane()` engine is reused.

When explicit XYZ points are supplied, result fields include:

- plane coefficients a, b, c;
- tilt_deg;
- downslope azimuth;
- fit RMSE;
- point count;
- coordinate/azimuth convention;
- source.

If XYZ/elevation points are absent, plane status is `NOT_CHECKED`.
Vida does not infer tilt or azimuth from a 2D polygon.

## Gross and usable area

Gross area comes from the CRS-safe GIS metric engine.

Usable area applies:

- explicit edge setback;
- explicit hard exclusion zones;
- explicitly supplied hard obstacle footprints and their explicit buffers.

Soft exclusions are preserved and warned but are not silently subtracted.

## Obstacles

Only explicitly supplied obstacle geometry is used.

Obstacle source and optional height are retained. The rooftop orchestration does not invent a 3D
shading result solely because obstacle height exists.

Existing dedicated 3D shading engines remain separate and validated on their own contracts.

## Module source

Two modes are supported:

1. `PVModuleCatalogRecord`
2. explicit module dimensions/source

For catalog modules, existing verification status, catalog revision and confidence are preserved.

If module dimensions are absent:

`MODULE_DIMENSIONS_REQUIRED`

and the rooftop study is `BLOCKED`.

## Portrait and landscape

Portrait and landscape are two parameterizations of the same Vida packing engine.

The selected module's long and short physical dimensions are retained. The caller supplies an
explicit layout reference direction.

- PORTRAIT: long side follows the reference direction.
- LANDSCAPE: long side is rotated 90 degrees relative to that direction.

Both variants use the same CRS-safe usable geometry and the same packing engine.

Selection is deterministic:

1. greater module count;
2. if tied, greater packed-area coverage;
3. if still tied, PORTRAIT deterministic tie-break.

The result includes the selection reason.

## DC capacity

When module `pmax_w` is available:

`DC_kW = module_count * pmax_w / 1000`

When Pmax is unavailable, Vida still reports physical layout but returns:

- `dc_capacity_status = NOT_CHECKED`
- no fabricated DC kW;
- blocker `MODULE_PMAX_REQUIRED_FOR_DC_CAPACITY`.

## Study states

`READY`

The 2D layout, module Pmax/DC capacity and supplied roof-plane data are all available.

`PARTIAL`

Useful rooftop engineering output exists, but roof plane and/or DC capacity could not be checked due
to missing supported evidence.

`BLOCKED`

Required physical layout information is unavailable, for example missing module dimensions or zero
usable roof geometry.

## Evidence and confidence

The current model preserves rather than collapses evidence:

- roof geometry source/confidence;
- plane source;
- catalog ID/revision;
- module verification status/confidence;
- explicit module source;
- obstacle sources.

No arbitrary composite confidence score is invented. The later Evidence/Confidence normalization
phase can provide a universal interpretation layer without losing these detailed records.

## API boundary

Phase 16 exposes Rooftop Intelligence v2 through authenticated public surfaces:

- REST: `POST /v1/rooftop/analyze`
- MCP: `analyze_rooftop`

Both use the canonical `RooftopStudyRequest` and the same backend runtime. Phase 17 adds bounded
input/security enforcement and public-error redaction. Public exposure does not promote unsupported
satellite/LiDAR reconstruction, automatic obstacle detection, survey certification or structural
certification.

## Tests

Primary validation:

- `tests/test_rooftop_intelligence_v2.py`
- `tests/test_geospatial_facade.py`
- `tests/test_phase_h_layout_3d.py`
- `tests/test_phase_h_shading_3d.py`

Validated cases include:

- plane fit from explicit XYZ points;
- no plane inference without 3D points;
- usable area with obstacle/setback;
- portrait/landscape deterministic comparison;
- catalog module with missing dimensions fails closed;
- missing Pmax preserves layout but blocks DC-capacity calculation;
- source/evidence preservation.

## Limitations

Current runtime does not claim:

- automatic satellite roof extraction;
- automatic obstacle detection;
- automatic LiDAR reconstruction;
- structural roof certification;
- survey accuracy;
- automatic 3D shading from obstacle height inside the rooftop study;
- electrical string/inverter design inside this rooftop layer;
- provider credential availability merely from adapter presence.
