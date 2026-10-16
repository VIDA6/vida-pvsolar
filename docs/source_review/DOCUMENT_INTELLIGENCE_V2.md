# Document / Datasheet Intelligence v2

Date: 2026-10-05

## Scope

Document Intelligence v2 reuses the existing Vida document, datasheet, bill-ingestion and OCR
contracts. It does not create a parallel document model.

Primary runtime components:

- `app/platform/document_intelligence.py`
- `app/platform/datasheets.py`
- `app/services/document_intelligence.py`
- `app/services/datasheet_pipeline.py`
- `app/services/datasheet_parameters.py`
- `app/adapters/pdf_text.py`
- `app/adapters/ocr.py`

## General document ingestion

Supported MIME contracts:

- application/pdf
- image/jpeg
- image/png
- image/tiff

Default safety bounds:

- maximum file size: 20 MiB
- maximum pages: 100
- native-PDF text sufficiency threshold: 80 characters

The defaults are configurable with:

- `VIDA_DOCUMENT_MAX_FILE_BYTES`
- `VIDA_DOCUMENT_MAX_PAGES`
- `VIDA_DOCUMENT_NATIVE_TEXT_MIN_CHARS`

Filename input is treated as a basename, not a filesystem path. Path traversal and NUL-containing
filenames are rejected.

Encrypted PDFs are rejected.

## Native-first PDF behavior

PDF processing uses `pypdf==6.19.0` already present in the runtime.

Order:

1. parse PDF without executing scripts/actions;
2. extract native text;
3. inspect conservative whitespace-layout tables;
4. collect embedded image-object metadata;
5. use native text when the configured sufficiency threshold is met;
6. call OCR only when native text is insufficient.

OCR is never invoked merely because an OCR service happens to be configured.

When native text is sufficient and OCR is not probed:

`ocr_status = OCR_NOT_CHECKED`

This is distinct from OCR_UNAVAILABLE.

## OCR boundary

OCR remains an optional engine-neutral service boundary.

Vida Core does not bundle PaddleOCR or another OCR engine.

The optional HTTP adapter must first return a successful current health result before OCR extraction
is attempted.

States remain explicit:

- OCR_AVAILABLE
- OCR_UNAVAILABLE
- OCR_NOT_CHECKED

Configuration alone does not produce OCR_AVAILABLE.

Static capability status remains FOUNDATION_ONLY until a concrete deployed OCR provider/runtime is
selected and validated. A provider that requires external authorization may later be separately
classified EXTERNAL_CREDENTIAL_REQUIRED.

## Markdown and structured JSON

`analyze_document()` returns a `DocumentAnalysisResult` containing:

- typed `DocumentExtraction`;
- deterministic Markdown;
- structured JSON;
- datasheet detection.

Markdown preserves explicit page markers and emits conservative table representations and figure
references.

Structured JSON retains:

- document metadata/hash;
- page text/method/confidence;
- tables/cell coordinates;
- embedded figure metadata;
- extraction-method flags;
- OCR state;
- warnings.

## Tables

Table extraction from PDF native layout is conservative whitespace-based reconstruction.

Each cell preserves:

- page;
- table index;
- row;
- column;
- text;
- confidence;
- extraction method.

This is not semantic table understanding.

## Figures

Embedded PDF image objects are recorded as `DocumentFigure`.

Currently preserved:

- page;
- figure index;
- artifact reference;
- SHA-256 when bytes are available;
- media type when identifiable;
- extraction method.

Bounding box and caption remain NULL when the native PDF object API does not provide reliable values.

Vida does not claim semantic figure interpretation, chart understanding or image-caption inference.

## Datasheet detection

Datasheet/equipment-type detection is deterministic rule coverage over supported engineering labels.

Supported classes:

- PV_MODULE
- INVERTER
- BATTERY
- UNKNOWN

Manufacturer and model are not inferred from filenames.

They are populated only from explicitly supplied candidate lists when an exact text match exists.

The returned detection confidence is transparent rule coverage, not a calibrated probability.

## Concrete supported equipment parameter extraction

`RegexDatasheetParameterExtractor` is a conservative concrete extractor.

It emits a parameter only when both a supported label and supported unit are explicit.

Native-text observations are initially MEDIUM confidence.
OCR observations are initially LOW confidence.
Neither becomes VERIFIED merely because extraction succeeded.

Supported PV-module fields include explicit labels for:

- Pmax, Voc, Vmp, Isc, Imp;
- module efficiency;
- Pmax/Voc/Vmp/Isc temperature coefficients;
- maximum system voltage;
- maximum series fuse;
- L/W/thickness dimensions;
- weight.

Supported inverter fields include explicit labels for:

- rated AC power;
- maximum DC voltage;
- startup voltage;
- MPPT range and MPPT count;
- maximum input current and maximum Isc per MPPT;
- AC voltage;
- frequency;
- maximum and Euro efficiency;
- explicit W/H/D dimensions;
- weight.

Supported battery fields include explicit labels for:

- minimum/nominal/maximum voltage;
- Ah capacity;
- nominal/usable energy;
- continuous/peak power;
- maximum charge/discharge current;
- maximum charge power;
- DoD;
- SOC range;
- round-trip efficiency;
- cycle life;
- series/parallel limits;
- explicit W/H/D dimensions;
- weight.

Unlisted fields remain unextracted/unknown. The extractor does not fill missing fields from chemistry,
similar models or generic engineering defaults.

## Provenance

Every `ExtractedParameter` preserves:

- normalized parameter name/value/unit;
- page;
- raw label;
- raw value;
- extraction method;
- verification status;
- confidence.

The Phase 11 canonical-evidence adapter can translate these records to the common evidence vocabulary
without deleting the detailed provenance.

## Validation and conflicts

Extracted values are checked against the actual typed equipment schema.

When a value violates schema bounds:

- the observation is preserved;
- verification_status becomes CONFLICTING;
- a schema-bound conflict is recorded.

When multiple distinct values for one parameter are extracted:

- all observations remain present;
- the parameter is marked CONFLICTING;
- no value silently wins.

When an optional supplied catalog record disagrees:

- the extracted value remains;
- the catalog value remains;
- a catalog conflict is recorded;
- neither is overwritten.

Catalog comparison requires matching equipment type, manufacturer and model.

A structured extraction with conflicts is not reported as a clean EXTRACTED model specification.

## Public API boundary

The backend document analyzer and supported parameter extractor are implemented.

Phase 16 exposes authenticated public surfaces using the canonical typed contracts:

- REST: `POST /v1/documents/analyze`
- REST: `POST /v1/datasheets/extract`
- MCP: `document_analyze`
- MCP: `datasheet_extract`

Authentication/authorization, bounded payloads, path-safe filenames and public failure mapping are
handled by the shared Phase 16/17 surface. OCR remains a separate FOUNDATION_ONLY runtime boundary,
and automatic official-source datasheet ingestion remains NOT_IMPLEMENTED.

Existing bill ingestion routes/contracts remain unchanged.

## Capability classification

- `document_intelligence_v2`: IMPLEMENTED
- `datasheet_parameter_extraction_v2`: IMPLEMENTED for the documented supported label/unit subset
- `datasheet_intelligence_foundation`: FOUNDATION_ONLY for the broader universal document/datasheet space
- `ocr_runtime`: FOUNDATION_ONLY

## Tests

Primary validation:

- `tests/test_document_intelligence_v2.py`
- `tests/test_datasheet_parameter_extraction_v2.py`
- `tests/test_datasheet_pipeline.py`
- `tests/test_bill_ingestion.py`
- `tests/test_evidence_confidence_normalization.py`

The tests cover native-first extraction, OCR fallback, OCR_NOT_CHECKED semantics, file/path limits,
tables, figures, Markdown/JSON, datasheet detection, PV/inverter/battery extraction, schema-bound
validation, extraction conflicts, catalog conflicts and provenance retention.

## Non-claims

Phase 13 does not claim:

- universal datasheet parsing across all manufacturers/formats;
- semantic figure/chart understanding;
- automatic OCR availability;
- OCR correctness merely from service configuration;
- silent catalog updates from extracted values;
- extraction-based VERIFIED catalog status;
- reading encrypted PDFs;
- automatic interpretation of unsupported units/labels;
- public document upload exposure before the later API/MCP/security phases.
