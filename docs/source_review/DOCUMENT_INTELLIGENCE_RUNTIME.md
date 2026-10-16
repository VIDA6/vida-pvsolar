# Document Intelligence Runtime v2

Date: 2026-10-05

## Scope

Vida reuses the existing document and datasheet models. No parallel document schema is introduced.

Primary runtime:

- `app/platform/document_intelligence.py`
- `app/services/document_intelligence.py`
- `app/adapters/pdf_text.py`
- `app/adapters/ocr.py`
- `app/platform/datasheets.py`
- `app/services/datasheet_pipeline.py`

## Native-first policy

For PDF input the order is:

1. native PDF text extraction with pypdf;
2. conservative layout/table extraction;
3. embedded-image metadata extraction;
4. OCR only when native text is below the configured sufficiency threshold.

Text-native PDFs do not probe or call OCR when native text is sufficient.

## Supported input types

Canonical MIME types:

- application/pdf
- image/jpeg
- image/png
- image/tiff

Image documents require an OCR adapter.

File payloads are bounded by configured byte and page limits. Filenames must be basename-only and
must not contain path traversal.

## Canonical extraction

`DocumentExtraction` preserves:

- document metadata and SHA-256;
- page text;
- per-page extraction method/confidence;
- table cells with page/table/row/column;
- figure metadata/artifact references;
- native/table/OCR flags;
- extraction methods;
- warnings.

`DocumentAnalysisResult` adds:

- deterministic Markdown;
- deterministic structured JSON;
- datasheet detection result.

## Tables

The bundled table path is intentionally conservative.

It detects repeated multi-column whitespace structure in pypdf layout text and preserves cell
coordinates.

It does not claim:

- semantic table reconstruction;
- merged-cell understanding;
- arbitrary scanned-table extraction without OCR;
- perfect bounding boxes.

## Figures

The PDF adapter records embedded PDF image objects with:

- page;
- figure index;
- artifact reference;
- SHA-256;
- media type where inferable;
- extraction method.

Caption and bounding box remain NULL when not actually detected.

No semantic figure interpretation is claimed.

## Markdown

Markdown is deterministic and contains:

- document title;
- explicit page markers;
- page headings/paragraphs where detectable;
- extracted tables;
- figure references.

Heading detection is heuristic and is not presented as perfect semantic reconstruction.

## Structured JSON

Structured JSON follows the canonical document schema and includes:

- metadata;
- pages;
- tables;
- figures;
- extraction method/status flags;
- warnings.

Arbitrary LLM-generated keys are not introduced.

## Datasheet detection

Detection is rule-based and transparent.

Supported equipment classes:

- PV_MODULE
- INVERTER
- BATTERY
- UNKNOWN

Evidence can include:

- supported parameter labels;
- first line/document-title evidence;
- exact manufacturer candidate match;
- exact model candidate match.

Filename alone is not used to infer manufacturer/model identity.

Detection confidence is deterministic rule coverage, not a calibrated probability.

## Datasheet parameter extraction boundary

Existing `DatasheetExtraction` and `ExtractedParameter` remain authoritative for typed equipment
parameter extraction.

Parameter records preserve:

- raw label;
- raw value;
- normalized value;
- unit;
- page;
- extraction method;
- verification status;
- confidence.

General document extraction is IMPLEMENTED. Supported deterministic equipment-parameter extraction
for the validated label/unit set is also IMPLEMENTED through
`datasheet_parameter_extraction_v2`. Broader universal datasheet understanding remains bounded by
the FOUNDATION_ONLY datasheet-intelligence foundation; automatic official-source discovery/ingestion
is NOT_IMPLEMENTED.

## OCR

Vida Core does not bundle an OCR engine.

`HttpOCRServiceAdapter` is an optional engine-neutral service boundary.

OCR state is:

- OCR_AVAILABLE only after a successful current health check;
- OCR_UNAVAILABLE when no service is configured/reachable;
- OCR_NOT_CHECKED when sufficient native PDF text means OCR was not needed.

Configuration alone never becomes an OCR_AVAILABLE claim.

If a future OCR provider requires credentials, that concrete provider must be classified separately.

## Capability maturity

- `document_intelligence_v2`: IMPLEMENTED
- `datasheet_parameter_extraction_v2`: IMPLEMENTED for the validated deterministic label/unit set
- `datasheet_intelligence_foundation`: FOUNDATION_ONLY for broader universal parsing
- `automatic_datasheet_ingestion`: NOT_IMPLEMENTED
- `ocr_runtime`: FOUNDATION_ONLY

Phase 16 exposes authenticated public surfaces:

- REST: `POST /v1/documents/analyze`, `POST /v1/datasheets/extract`
- MCP: `document_analyze`, `datasheet_extract`

These surfaces do not promote OCR or automatic ingestion maturity.

## Tests

Primary validation:

- `tests/test_document_intelligence_v2.py`
- `tests/test_datasheet_pipeline.py`
- `tests/test_equipment_ingestion.py`

Validated behaviors include native-first extraction, OCR fail-closed behavior, image OCR path,
bounded file/path safety, deterministic Markdown/JSON, conservative table coordinates, embedded
figure metadata, and filename-independent datasheet identity handling.
