from __future__ import annotations

import hashlib
from datetime import date, datetime, timedelta, timezone

from app.platform.bills import (
    BillAnalysisResult, BillRecord, NormalizedDate,
)
from app.platform.document_intelligence import (
    BoundingBox, DocumentExtraction, DocumentMetadata, DocumentPage,
    OCRBlock,
)
from app.platform.loads import LoadProfileResult, ProfilePoint
from app.services.bill_validation import validate_bill


def make_extraction(
    text: str = "Electricity bill\nConsumption: 1234 kWh",
    *,
    ocr: bool = False,
    blocks: list[OCRBlock] | None = None,
    warnings: list[str] | None = None,
) -> DocumentExtraction:
    payload = text.encode("utf-8")
    digest = hashlib.sha256(payload).hexdigest()
    method = "OCR" if ocr else "NATIVE_TEXT"
    return DocumentExtraction(
        document=DocumentMetadata(
            document_id=f"doc.{digest[:24]}",
            sha256=digest,
            filename="fixture.pdf",
            mime_type="application/pdf",
            size_bytes=max(1, len(payload)),
            ingested_at=datetime.now(timezone.utc),
            page_count=1,
        ),
        pages=[DocumentPage(
            page=1,
            text=text,
            method=method,
            confidence=.95,
            blocks=blocks or [],
        )],        tables=[],
        native_text_used=not ocr,
        layout_reconstruction_used=False,
        table_extraction_used=False,
        ocr_used=ocr,
        ocr_status="OCR_AVAILABLE" if ocr else "OCR_UNAVAILABLE",
        extraction_methods=[method],
        warnings=warnings or [],
    )


def make_bill(
    *,
    month: int = 1,
    kwh: float = 1000.0,
    total: float | None = 2_000_000.0,
    currency: str = "IRR",
    account_id: str = "acct.fixture",
    meter_id: str = "meter.fixture",
    bill_id: str | None = None,
    confidence: float = .95,
) -> BillRecord:
    start = date(2026, month, 1)
    next_month = date(2027, 1, 1) if month == 12 else date(2026, month + 1, 1)
    end = next_month - timedelta(days=1)
    days = (end - start).days + 1
    return BillRecord(
        bill_id=bill_id or f"bill.fixture.{month}",
        document_id=f"doc.fixture.{month}",
        account_id=account_id,
        meter_id=meter_id,
        billing_period_start=NormalizedDate(
            raw_date=start.isoformat(), calendar="GREGORIAN",
            normalized_date=start, timezone="UTC", confidence=1.0,
        ),
        billing_period_end=NormalizedDate(
            raw_date=end.isoformat(), calendar="GREGORIAN",
            normalized_date=end, timezone="UTC", confidence=1.0,
        ),        billing_days=days,
        consumption_kwh=kwh,
        maximum_demand_kw=10.0 + month,
        total_amount=total,
        currency=currency,
        source_type="USER_INPUT",
        confidence=confidence,
        verification_status="UNVERIFIED",
    )


def make_analysis(
    bill: BillRecord | None = None,
    extraction: DocumentExtraction | None = None,
) -> BillAnalysisResult:
    extraction = extraction or make_extraction()
    bill = bill or make_bill()
    bill = bill.model_copy(update={"document_id": extraction.document.document_id})
    validation = validate_bill(bill)
    bill = bill.model_copy(update={
        "verification_status": validation.status,
        "confidence": validation.confidence,
        "review_flags": validation.review_flags,
    })
    return BillAnalysisResult(
        is_electricity_bill=True,
        classification_confidence=.95,
        classification_reasons=["TEST_FIXTURE"],
        document=extraction.document,
        document_extraction=extraction,
        bill=bill,
        validation=validation,
        document_sha256=extraction.document.sha256,
        extraction_warnings=list(extraction.warnings),
    )


def make_hourly_template(year: int = 2026) -> LoadProfileResult:
    start = datetime(year, 1, 1, tzinfo=timezone.utc)
    hours = 8784 if year % 4 == 0 else 8760
    points = [
        ProfilePoint(
            timestamp=start + timedelta(hours=i),
            power_kw=1.0,
            energy_kwh=1.0,
            quality="CALCULATED",
        )
        for i in range(hours)
    ]
    return LoadProfileResult(
        profile_type="DETERMINISTIC",
        resolution="HOURLY",
        timezone="UTC",
        source_type="ESTIMATED",
        confidence="MEDIUM",
        points=points,
        total_energy_kwh=float(hours),
        peak_kw=1.0,
        instantaneous_peak_kw=1.0,
        peak_hourly_kw=1.0,
        day_energy_kwh=float(hours) / 2,
        night_energy_kwh=float(hours) / 2,
        critical_energy_kwh=0.0,
        noncritical_energy_kwh=float(hours),
        load_factor=1.0,
        complete_for_simulation=True,
        assumptions=["TEST_FIXTURE constant hourly template"],
        warnings=[],
    )


def fixture_bbox() -> BoundingBox:
    return BoundingBox(
        x1=.1, y1=.2, x2=.8, y2=.3,
        coordinate_space="NORMALIZED",
    )
