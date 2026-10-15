# Phase 18 — Cross-feature Golden Validation

Date: 2026-10-05

## Purpose

Phase 18 validates that independently implemented Vida capabilities preserve the same engineering
meaning when exercised together.

The suite is intentionally cross-feature. It does not merely rerun isolated unit tests.

Primary test:
- `tests/test_phase18_cross_feature_goldens.py`

## Golden A — Rooftop

Fixture:
- explicit 20 m x 20 m projected roof;
- surveyed obstacle;
- 1 m edge setback;
- explicit 1 m x 2 m, 500 W module;
- surveyed 3D plane points.

Validated:
- gross area = 400 m²;
- usable area is positive and below gross area;
- fitted tilt ~= 5.710593°;
- fitted azimuth ~= 270°;
- selected layout count matches selected layout artifact;
- DC capacity = module_count x 0.5 kW;
- no guessed Pmax or geometry.

## Golden B — CRS equivalence

The same physical 100 m x 100 m polygon is evaluated:
- directly in EPSG:32639;
- after transformation to EPSG:4326.

Validated:
- projected reference area = 10,000 m²;
- geographic-route area/perimeter agree within explicit local-projection tolerance;
- no degree-as-metre approximation.

## Golden C — Evidence origins

A rooftop result combines:
- USER_DRAWN roof;
- USER_DRAWN explicit module;
- SURVEY roof-plane points;
- derived DC capacity.

Validated canonical origins:
- USER_PROVIDED;
- MEASURED;
- DERIVED.

The calculated DC-capacity evidence remains DERIVED and preserves the explicit module-Pmax method.

## Golden D — Datasheet extraction

A controlled manufacturer datasheet text fixture validates:
- Pmax;
- Voc;
- dimensions;
- weight;
- source priority;
- source reference;
- raw value/page;
- extraction method;
- UNVERIFIED status.

No parameter is promoted to VERIFIED merely because it was parsed successfully.

## Golden E — Diagram determinism

Equivalent GridNetwork inputs with reordered collections must produce identical:
- canonical JSON;
- Mermaid.

Validated:
- source-linked BUS / GRID_SOURCE / LOAD / GENERATOR / BESS nodes;
- no invented BREAKER / SWITCH / METER / INVERTER / PV_ARRAY;
- generator/storage engineering references remain exact.

## Golden F — End-to-end engineering pipeline

A real DesignRequirements fixture plus GridNetwork is run through the unified engineering pipeline.

Validated consistency among:
- Design Compiler;
- EngineeringPackage;
- finance;
- topology/grid diagrams;
- deterministic Markdown report;
- StudyManifest;
- input/result artifact hashes.

Important maturity invariant:
- specific-yield design does not silently become an hourly simulation;
- SIMULATION remains NOT_CHECKED when no hourly simulation exists;
- report generation does not upgrade unchecked engineering domains.

## Results

Cross-feature golden file:
- 6 passed
- 0 failed
- 2.49s

Combined regression with the specialist suites:
- 66 passed
- 0 failed
- 14.67s

Specialist suites included:
- rooftop intelligence;
- geospatial facade;
- evidence/confidence normalization;
- datasheet parameter extraction;
- diagram API;
- engineering pipeline;
- unified engineering pipeline.

## Conclusion

The six required cross-feature golden cases are implemented and green.

The golden suite fixes engineering meaning at subsystem boundaries rather than relying only on local
unit-test success.
