from __future__ import annotations

import pytest

from app.adapters.pdf_text import NativePdfPage
from app.platform.document_intelligence import (
    OCRBlock, OCRPage, OCRResult, OcrHealth, DocumentProcessingError,
)
from app.services.bill_ingestion import (
    extract_bill_document, safe_filename, sniff_mime, validate_payload,
)
from tests.bill_fixtures import fixture_bbox


class FakePdf:
    def __init__(self, pages):
        self.pages = pages

    def extract(self, payload: bytes, *, max_pages: int):
        if len(self.pages) > max_pages:
            raise DocumentProcessingError(
                "DOCUMENT_PAGE_LIMIT_EXCEEDED", "fixture page limit"
            )
        return self.pages


class FakeOCR:
    def __init__(self, *, available=True):
        self.available = available

    def health(self):
        return OcrHealth(
            status="OCR_AVAILABLE" if self.available else "OCR_UNAVAILABLE",
            provider="fixture-ocr",
        )

    def extract(self, payload: bytes, *, filename: str, mime_type: str):
        if not self.available:
            raise DocumentProcessingError("OCR_UNAVAILABLE", "fixture")
        blocks = [
            OCRBlock(
                text="Consumption: 1234 kWh", page=1,
                bounding_box=fixture_bbox(), confidence=.96,
                language="fa", reading_order=1,
            ),
            OCRBlock(
                text="Electricity bill", page=1,
                confidence=.98, language="en", reading_order=0,
            ),
        ]
        return OCRResult(
            engine="fixture", pages=[OCRPage(page=1, blocks=blocks)],
            mean_confidence=.97, languages=["fa", "en"],
        )
def test_sniff_pdf():
    assert sniff_mime(b"%PDF-1.7 fixture") == "application/pdf"


def test_sniff_png():
    assert sniff_mime(b"\x89PNG\r\n\x1a\nfixture") == "image/png"


def test_sniff_jpeg_and_tiff():
    assert sniff_mime(b"\xff\xd8\xfffixture") == "image/jpeg"
    assert sniff_mime(b"II*\x00fixture") == "image/tiff"


def test_empty_document_is_controlled_error():
    with pytest.raises(DocumentProcessingError) as exc:
        validate_payload(b"", max_file_bytes=100)
    assert exc.value.code == "DOCUMENT_EMPTY"


def test_oversized_document_is_controlled_error():
    with pytest.raises(DocumentProcessingError) as exc:
        validate_payload(b"%PDF-" + b"x" * 100, max_file_bytes=20)
    assert exc.value.code == "DOCUMENT_TOO_LARGE"


def test_unsupported_document_is_controlled_error():
    with pytest.raises(DocumentProcessingError) as exc:
        sniff_mime(b"not-a-supported-file")
    assert exc.value.code == "UNSUPPORTED_DOCUMENT_TYPE"


def test_filename_is_path_sanitized():
    assert safe_filename(r"..\secret\bill.pdf") == "bill.pdf"
    assert safe_filename("../secret/bill.pdf") == "bill.pdf"
    assert safe_filename(r"..\secret/mixed\bill.pdf") == "bill.pdf"
    assert safe_filename("..") == "bill-document"


def test_native_pdf_is_preferred_over_ocr_when_text_is_sufficient():
    pdf = FakePdf([
        NativePdfPage(
            1,
            "Electricity bill Consumption 1234 kWh",
            "Electricity bill Consumption 1234 kWh",
        )
    ])
    result = extract_bill_document(
        b"%PDF-fixture", filename="bill.pdf",
        max_file_bytes=1000, max_pages=10, min_native_text_chars=10,
        pdf=pdf, ocr=FakeOCR(),
    )
    assert result.native_text_used is True
    assert result.ocr_used is False
    assert "NATIVE_TEXT" in result.extraction_methods


def test_layout_table_extraction_is_preserved():
    pdf = FakePdf([
        NativePdfPage(
            1,
            "Consumption 1234 kWh\nDays 30",
            "Consumption    1234 kWh\nDays           30",
        )
    ])
    result = extract_bill_document(
        b"%PDF-fixture", filename="bill.pdf",
        max_file_bytes=1000, max_pages=10, min_native_text_chars=5,
        pdf=pdf, ocr=FakeOCR(),
    )
    assert result.table_extraction_used is True
    assert len(result.tables) == 1
    assert result.tables[0].cells[0].extraction_method == "TABLE_EXTRACTION"


def test_native_text_shortfall_falls_back_to_ocr_and_preserves_reading_order():
    pdf = FakePdf([NativePdfPage(1, "", "")])
    result = extract_bill_document(
        b"%PDF-fixture", filename="bill.pdf",
        max_file_bytes=1000, max_pages=10, min_native_text_chars=10,
        pdf=pdf, ocr=FakeOCR(),
    )
    assert result.ocr_used is True
    assert result.pages[0].text.splitlines()[0] == "Electricity bill"
    assert result.pages[0].blocks[0].bounding_box is not None
    assert "OCR_FALLBACK_USED" in result.warnings


def test_image_without_ocr_returns_controlled_unavailable_error():
    with pytest.raises(DocumentProcessingError) as exc:
        extract_bill_document(
            b"\x89PNG\r\n\x1a\nfixture", filename="bill.png",
            max_file_bytes=1000, max_pages=10, min_native_text_chars=10,
            ocr=FakeOCR(available=False),
        )
    assert exc.value.code == "OCR_UNAVAILABLE"
