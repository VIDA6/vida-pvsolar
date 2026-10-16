"""Phase 8 bill-analysis orchestration: extraction -> interpretation -> validation."""
from __future__ import annotations

from ..adapters.ocr import HttpOCRServiceAdapter, OCRAdapter, UnavailableOCRAdapter
from ..config import settings
from ..platform.bills import BillAnalysisResult
from ..platform.document_intelligence import DocumentExtraction, OcrHealth
from .bill_ingestion import extract_bill_document, ocr_health
from .bill_parser import parse_bill
from .bill_validation import validate_bill


def configured_ocr_adapter() -> OCRAdapter:
    if settings.ocr_service_url:
        return HttpOCRServiceAdapter(
            settings.ocr_service_url,
            token=settings.ocr_service_token,
            timeout_seconds=settings.http_timeout_seconds,
        )
    return UnavailableOCRAdapter()


def ocr_status() -> OcrHealth:
    return ocr_health(configured_ocr_adapter())


def analyze_extraction(
    extraction: DocumentExtraction,
    *,
    country_hint: str | None = None,
    region_hint: str | None = None,
    timezone: str = 'Asia/Tehran',
) -> BillAnalysisResult:
    bill, is_bill, score, reasons = parse_bill(
        extraction,
        country_hint=country_hint,
        region_hint=region_hint,
        timezone=timezone,
    )
    validation = validate_bill(bill)
    bill = bill.model_copy(update={
        'verification_status': validation.status,
        'confidence': validation.confidence,
        'review_flags': list(dict.fromkeys([
            *bill.review_flags,
            *validation.review_flags,
        ])),
    })
    return BillAnalysisResult(
        is_electricity_bill=is_bill,
        classification_confidence=score,
        classification_reasons=reasons,
        document=extraction.document,
        document_extraction=extraction,
        bill=bill,
        validation=validation,
        document_sha256=extraction.document.sha256,
        extraction_warnings=extraction.warnings,
        persisted=False,
    )


def analyze_bytes(
    payload: bytes,
    *,
    filename: str,
    country_hint: str | None = None,
    region_hint: str | None = None,
    timezone: str = 'Asia/Tehran',
    ocr: OCRAdapter | None = None,
) -> BillAnalysisResult:
    extraction = extract_bill_document(
        payload,
        filename=filename,
        max_file_bytes=settings.bill_max_file_bytes,
        max_pages=settings.bill_max_pages,
        min_native_text_chars=settings.bill_native_text_min_chars,
        ocr=ocr or configured_ocr_adapter(),
    )
    return analyze_extraction(
        extraction,
        country_hint=country_hint,
        region_hint=region_hint,
        timezone=timezone,
    )
