# Evidence / Confidence Normalization Model

Date: 2026-10-05

## Purpose

Vida already contains several detailed provenance models. Phase 11 does **not** replace them.

The higher-level canonical interpretation layer lives in:

- `app/platform/evidence.py`

and is consumed by selected high-value workflows while detailed domain provenance remains intact.

## Canonical evidence origins

The universal interpretation vocabulary is exactly:

- `MEASURED`
- `DERIVED`
- `ASSUMED`
- `USER_PROVIDED`
- `EXTERNAL_SOURCE`
- `NOT_CHECKED`

These values describe **origin**, not verification quality.

A source may be EXTERNAL_SOURCE and still be UNVERIFIED.
A value may be DERIVED and still have LOW confidence.
Origin, quality and confidence remain separate concepts.

## CanonicalEvidence

`CanonicalEvidence` exposes:

- origin;
- evidence_type;
- source;
- source_reference;
- quality;
- confidence;
- timezone-aware timestamp;
- revision;
- value;
- unit;
- method;
- limitations;
- notes.

Secret-field safety and finite-value safety reuse the existing evidence/package protection path.

Naive timestamps are rejected.

## Required mappings

Explicit mappings include:

| Detailed type | Canonical origin |
|---|---|
| MEASURED_DATA | MEASURED |
| USER_INPUT | USER_PROVIDED |
| ASSUMPTION | ASSUMED |
| DERIVED_VALUE | DERIVED |
| CALCULATION | DERIVED |
| EXTERNAL_PROVIDER | EXTERNAL_SOURCE |
| MANUFACTURER_DATASHEET | EXTERNAL_SOURCE |

Additional existing Vida aliases are mapped only where the meaning is unambiguous.

Examples:

- SURVEY -> MEASURED
- USER_DRAWN / COORDINATE_LIST / GEOJSON_UPLOAD -> USER_PROVIDED
- ENGINEERING_DEFAULT -> ASSUMED
- SIMULATION -> DERIVED
- OFFICIAL_MANUFACTURER / MANUFACTURER_MANUAL / CERTIFICATION -> EXTERNAL_SOURCE

Ambiguous labels remain `NOT_CHECKED`.

Examples intentionally **not** guessed:

- DATABASE
- CATALOG
- ESTIMATED
- unknown/custom labels

## Existing Evidence model

The original `app/platform/models.py::Evidence` remains authoritative for its current detailed
records.

`canonical_from_evidence()` provides the interpretation layer without deleting or rewriting the
source object.

## GIS / Rooftop

`GeometrySource` can be normalized with `canonical_from_geometry_source()`.

Rooftop Intelligence v2 now exposes both:

- its original detailed `RooftopEvidenceSummary`;
- `canonical_evidence`.

Canonical rooftop evidence covers:

- roof geometry source;
- optional measured/supplied roof-plane source;
- selected module source;
- obstacle sources;
- derived gross/usable-area results;
- derived DC capacity when Pmax is evidenced.

Missing roof-plane evidence remains NOT_CHECKED in the rooftop domain result rather than being
invented.

## Equipment catalog

`EquipmentProvenance` remains the detailed catalog source model.

`canonical_from_equipment_provenance()` preserves:

- source type/reference;
- verification status;
- confidence;
- last verification timestamp;
- document revision;
- requested value/unit/method.

Manufacturer and recognized external datasets map to EXTERNAL_SOURCE.
USER_SUPPLIED maps to USER_PROVIDED.
ENGINEERING_DEFAULT maps to ASSUMED.

## PV design / compatibility

`CompatibilityEvidence` remains unchanged.

`canonical_from_compatibility_evidence()` provides a high-level origin while preserving detailed
verification/confidence.

Examples:

- USER_INPUT -> USER_PROVIDED
- MEASURED -> MEASURED
- DERIVED -> DERIVED
- MANUFACTURER_DATASHEET -> EXTERNAL_SOURCE
- ENGINEERING_DEFAULT -> ASSUMED
- generic DATABASE/CATALOG -> NOT_CHECKED unless a more specific source record is available

## Datasheet extraction

`canonical_from_extracted_parameter()` preserves:

- extracted value;
- normalized unit;
- parameter verification/confidence;
- extraction method;
- page;
- raw label;
- raw value;
- document manufacturer/model/source reference/revision.

A manufacturer datasheet is EXTERNAL_SOURCE, but it is not automatically VERIFIED.

## StudyManifest

The Phase 5 StudyManifest schema is not silently changed.

`canonical_validation_evidence()` and `study_manifest_evidence()` interpret existing manifest
validation references and assumptions.

Mapping:

- GOLDEN_TEST -> DERIVED
- ANALYTICAL_BENCHMARK -> DERIVED
- CROSS_SOLVER -> DERIVED
- REFERENCE_DATASET -> EXTERNAL_SOURCE
- ENGINEERING_REVIEW -> NOT_CHECKED unless a more specific source record exists
- declared StudyManifest assumptions -> ASSUMED

This preserves reproducibility hashes/schema while adding a reusable interpretation path.

## EvidenceBackedValue

`EvidenceBackedValue` is a reusable result envelope for future externally visible engineering
outputs.

It contains:

- value;
- unit;
- origin;
- confidence;
- evidence_reference;
- method;
- limitations.

It is intended for incremental adoption rather than a one-shot rewrite of every API.

## Current adoption boundary

Phase 11 starts normalization in the requested priority areas:

- GIS / rooftop;
- equipment provenance;
- PV compatibility evidence;
- StudyManifest validation/assumptions;
- datasheet extraction.

Not every historical response contract has been rewritten to `EvidenceBackedValue`.
That retrofit should occur only where a public or orchestration surface is being actively upgraded.

## Tests

Primary validation:

- `tests/test_evidence_confidence_normalization.py`
- `tests/test_rooftop_intelligence_v2.py`
- `tests/test_reproducibility_contract.py`
- `tests/test_platform_core.py`
- `tests/test_platform_security.py`

Tests assert exact required mappings, ambiguity fallback, timestamp safety, value/unit preservation,
datasheet raw/page/method retention, StudyManifest origin semantics, and rooftop exposure of
canonical evidence.
