# Phase 8 - Bill / Consumption Intelligence

Phase audit date: 2026-10-02
Stabilized on: 2026-10-03
Project root: `D:\vida-pvsolar`
Branch: `vida-v1.1.0-rc2-hardening`
Mode: local development only. No deploy, push-to-main, merge-to-main, Render live change, or production DB mutation.

## Architecture

Phase 8 adds four deliberately separate layers:

1. Document ingestion and file validation.
2. Document extraction: native PDF first, optional OCR fallback.
3. Bill interpretation and independent validation.
4. Consumption history, calibration, and evidence-only tariff/cost intelligence.

The OCR engine is not coupled to bill interpretation. `app/adapters/ocr.py` exposes an engine-neutral boundary; Vida Core does not require PaddleOCR.

## Document Pipeline

Implemented flow:

```text
Bill file
  -> magic-byte validation
  -> size/page safety checks
  -> native PDF text extraction
  -> layout reconstruction
  -> conservative table extraction
  -> OCR fallback only when required
  -> Persian/Arabic normalization
  -> field extraction
  -> validation/confidence/review flags
  -> structured BillRecord
  -> optional explicit persistence
  -> consumption history / calibration
```

Supported document MIME types are PDF, JPEG, PNG, and TIFF. Native digital PDFs are parsed before OCR. Image documents require an available OCR adapter.

## OCR Policy

`bill_ocr` is **FOUNDATION_ONLY** because Core contains the adapter, health contract, OCR result schema, confidence/bounding-box handling, and fallback orchestration, but no PaddleOCR model/runtime is bundled.

Runtime states are explicit:

- `OCR_AVAILABLE`
- `OCR_UNAVAILABLE`

Unavailable OCR does not crash native PDF parsing.

## Persian Normalization

`app/services/bill_normalization.py` implements:

- Persian digits -> ASCII digits.
- Arabic-Indic digits -> ASCII digits.
- Arabic Yeh/Kaf normalization.
- Bidi-control removal.
- Persian thousands/decimal separator handling.
- Solar-Hijri and Gregorian date normalization through `jdatetime`.

Raw evidence remains separate from normalized values. For example, a raw value such as `۱٬۲۳۴` remains in provenance while the normalized numeric value becomes `1234.0`.

## Bill Schema

`app/platform/bills.py` defines optional fields for:

- utility / country / region / customer type.
- account, meter, bill, and payment identifiers.
- billing period and billing days.
- previous/current readings.
- meter multiplier and CT/PT ratios.
- total, peak, mid-peak, off-peak, and reactive energy.
- kW/kVA demand and contract demand.
- power factor.
- fixed, energy, demand, tax, other, and total charges.
- explicit currency.
- tariff evidence.
- verification status, confidence, provenance, and review flags.

Missing optional values remain unknown; they are never silently replaced with zero.

## Field Provenance

Important extracted fields carry:

- field name.
- raw label and raw value.
- normalized value.
- unit.
- page number.
- OCR bounding box when available.
- extraction method.
- source text.
- confidence.
- verification status / review flag.

OCR block reading order and bounding boxes are preserved so a future UI can highlight source evidence on the bill image.

## Validation

`app/services/bill_validation.py` independently checks:

- missing consumption.
- invalid/contradictory period dates.
- non-positive billing days.
- date-span versus billing-days tolerance.
- current versus previous meter readings.
- reading-derived consumption with meter multiplier / CT / PT.
- peak + mid-peak + off-peak reconciliation.
- charge-component versus total-cost reconciliation.
- explicit currency presence.
- tariff evidence presence.
- low-confidence fields.

Blocked date/period failures may reject a bill. Other conflicts normally force human review rather than inventing corrected values.

## Storage and Audit

A separate SQLite schema lives at `app/sql/bill_intelligence.sql`.

Tables cover:

- `bill_document`
- `bill_record`
- `bill_field_provenance`
- `bill_validation_issue`
- `bill_correction`
- `consumption_history`

Original extraction JSON is persisted when explicitly requested. Binary source documents are not stored in SQLite. Corrections are append-only and do not mutate the original extracted record.

Duplicate detection uses document SHA-256, bill identifier when available, and semantic account/meter + period + energy matching. Overlapping periods are preserved with review warnings and excluded from silent double-counting in history analysis.

## Consumption History

`app/services/consumption_history.py` calculates:

- coverage range.
- total kWh.
- average daily and monthly kWh.
- annualized kWh with MEASURED/ESTIMATED status.
- min/max and peak/low months.
- seasonality index.
- peak demand.
- effective blended cost per kWh.
- data completeness and confidence.
- missing-period, duplicate, overlap, and mixed-currency warnings.

Monthly attribution currently uses the normalized billing-period end month and is documented as such.

## Load Profile Calibration

`app/services/bill_profile_calibration.py` bridges structured bills to the Phase 7 profile calibrator.

A valid bill history is converted into monthly kWh targets and applied to an existing load-shape template. The calibrated result is marked `BILL_CALIBRATED` and `ESTIMATED`.

Confidence policy:

- fewer than 6 usable bills: 0.35 plus `INSUFFICIENT_HISTORY`.
- 6-11 usable bills: 0.60.
- 12+ usable bills: 0.75.
- measured source template can add 0.15, capped at 1.0.
- synthetic templates are flagged `PROFILE_SYNTHETIC`.

## Tariff / Cost Boundary

Phase 8 does not implement a jurisdictional tariff engine.

`app/services/tariff_extraction.py` exposes only explicit tariff evidence already present in a bill plus an effective blended cost when total amount and energy are known.

No silent Rial/Toman or FX conversion is performed.

## API

Implemented REST endpoints:

- `GET /v1/bills/status`
- `GET /v1/bills/ocr/status`
- `POST /v1/bills/analyze`
- `POST /v1/bills/parse`
- `POST /v1/bills/validate`
- `POST /v1/bills/persist`
- `GET /v1/bills/{bill_id}`
- `GET /v1/bills/{bill_id}/fields`
- `GET /v1/bills/{bill_id}/tariff`
- `POST /v1/bills/{bill_id}/correct`
- `POST /v1/consumption/history`
- `GET /v1/consumption/summary`
- `POST /v1/consumption/calibrate-profile`

Analyze/parse operations are read-only. Persistence happens only through the explicit persist endpoint.

## Error Codes

Machine-readable Phase 8 codes include:

`UNSUPPORTED_DOCUMENT_TYPE`, `DOCUMENT_TOO_LARGE`, `DOCUMENT_CORRUPTED`, `DOCUMENT_EMPTY`, `DOCUMENT_PAGE_LIMIT_EXCEEDED`, `OCR_UNAVAILABLE`, `OCR_LOW_CONFIDENCE`, `BILL_CONSUMPTION_MISSING`, `BILL_DATE_INVALID`, `BILL_PERIOD_INVALID`, `METER_READING_CONFLICT`, `ENERGY_COMPONENT_MISMATCH`, `TOTAL_COST_MISMATCH`, `UNKNOWN_CURRENCY`, `UNKNOWN_TARIFF`, `DUPLICATE_BILL`, and `OVERLAPPING_BILL_PERIOD`.

## Warning Codes

Relevant warning/review codes include:

`LOW_FIELD_CONFIDENCE`, `OCR_FALLBACK_USED`, `AMBIGUOUS_LABEL`, `AMBIGUOUS_UNIT`, `DATE_CALENDAR_INFERRED`, `TARIFF_NOT_IDENTIFIED`, `DEMAND_NOT_AVAILABLE`, `PROFILE_SYNTHETIC`, `INSUFFICIENT_HISTORY`, `MISSING_PERIOD`, `BILLING_DAYS_MISMATCH`, and `METER_MULTIPLIER_USED`.

## Tests

Phase 8 focused regression: **45 passed, 0 failed, 1 known Starlette warning**.

Full repository regression after Phase 8: **355 passed, 0 failed, 1 known Starlette warning**.

The warning is the existing Starlette TestClient use of the deprecated `anyio.abc.BlockingPortal` alias.

Coverage includes file safety, native PDF preference, OCR fallback, reading order, bounding boxes, Persian normalization, raw provenance, field extraction, currency handling, validation conflicts, duplicate/overlap handling, history summaries, 8760 profile calibration, SQLite persistence/corrections, interval-contract safety, and REST parse/persist separation.

## Capability Registry

After Phase 8:

- IMPLEMENTED: 52
- FOUNDATION_ONLY: 25
- NOT_IMPLEMENTED: 8
- Total: 85
- MCP tools: 28

New implemented capabilities:

- `bill_native_pdf_extraction`
- `persian_bill_normalization`
- `bill_field_extraction`
- `bill_validation`
- `bill_storage_audit`
- `consumption_history`
- `bill_profile_calibration`
- `bill_tariff_evidence_extraction`

New foundation-only capabilities:

- `bill_ocr`
- `smart_meter_interval_import`

## Known Limitations

Not claimed as implemented:

- bundled/live PaddleOCR runtime.
- production-certified Iran utility-specific parsers.
- universal support for every utility bill layout.
- geometric semantic PDF table engine.
- smart-meter / AMI connectors.
- production CSV/Excel interval importer.
- regulated tariff database.
- real-time utility API.
- automatic bill retrieval.
- machine-learned field extraction.
- human-review frontend.
- meter rollover model.

## Future Work

Phase 8 is stabilized before starting Phase 9. The next roadmap phase is:

```text
Phase 9
GIS / Site Intelligence / Solar Resource / Site Suitability
```

Phase 9 must preserve the Phase 8 provenance, read-only analysis, confidence, and no-silent-assumption rules.


Focused Phase 8 result: **44 passed, 0 failed, 1 known Starlette warning**.

Final repository-wide regression: **355 passed, 0 failed, 1 known Starlette warning**. `pip check` reports no broken requirements and `git diff --check` reports no whitespace errors (only Windows LF→CRLF notices).
