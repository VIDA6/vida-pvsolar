from __future__ import annotations

from io import BytesIO

import pytest
from PIL import Image
from pydantic import ValidationError
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from app.adapters.pdf_text import NativePdfPage, extract_embedded_figures, extract_layout_tables
from app.platform.document_intelligence import (
    DocumentProcessingError,
    OCRBlock,
    OCRPage,
    OCRResult,
    OcrHealth,
)
from app.services.document_intelligence import analyze_document


def text_pdf(text: str) -> bytes:
    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    font = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"),
        NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
    })
    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({
            NameObject("/F1"): writer._add_object(font)
        })
    })
    stream = DecodedStreamObject()
    safe = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream.set_data(
        f"BT /F1 12 Tf 72 720 Td ({safe}) Tj ET".encode("latin-1")
    )
    page[NameObject("/Contents")] = writer._add_object(stream)
    buffer = BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def image_pdf() -> bytes:
    image = Image.new("RGB", (32, 32), "white")
    buffer = BytesIO()
    image.save(buffer, format="PDF")
    return buffer.getvalue()


def png_bytes() -> bytes:
    image = Image.new("RGB", (16, 16), "white")
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


class NeverProbeOCR:
    def health(self):
        raise AssertionError("OCR health must not be probed for sufficient native PDF text")

    def extract(self, payload: bytes, *, filename: str, mime_type: str):
        raise AssertionError("OCR extraction must not run")


class FakeOCR:
    def __init__(self, available: bool = True):
        self.available = available
        self.calls = 0

    def health(self):
        return OcrHealth(
            status="OCR_AVAILABLE" if self.available else "OCR_UNAVAILABLE",
            provider="fixture-ocr",
            detail=None if self.available else "fixture unavailable",
        )

    def extract(self, payload: bytes, *, filename: str, mime_type: str):
        self.calls += 1
        return OCRResult(
            engine="fixture",
            engine_version="1",
            mean_confidence=0.9,
            pages=[
                OCRPage(
                    page=1,
                    blocks=[
                        OCRBlock(
                            text=(
                                "Demo Solar D-620 Pmax 620 W Voc 50.2 V "
                                "Vmp 42.1 V Isc 15 A Imp 14 A Module Efficiency"
                            ),
                            page=1,
                            confidence=0.9,
                            reading_order=0,
                        )
                    ],
                )
            ],
            languages=["en"],
        )


def test_native_pdf_is_used_before_ocr_and_status_is_not_checked():
    payload = text_pdf(
        "Demo Solar D-620 Pmax 620 W Voc 50.2 V Vmp 42.1 V "
        "Isc 15 A Imp 14 A Module Efficiency 22 percent Maximum System Voltage 1500 V"
    )
    result = analyze_document(
        payload,
        filename="datasheet.pdf",
        mime_type="application/pdf",
        ocr=NeverProbeOCR(),
        manufacturer_candidates=["Demo Solar"],
        model_candidates=["D-620"],
        min_native_text_chars=20,
    )
    assert result.extraction.native_text_used is True
    assert result.extraction.ocr_used is False
    assert result.extraction.ocr_status == "OCR_NOT_CHECKED"
    assert result.extraction.extraction_methods[0] == "NATIVE_TEXT"
    assert "<!-- page:1 -->" in result.markdown
    assert result.structured_json["schema_version"] == "1.0"
    assert result.datasheet_detection.is_likely_datasheet is True
    assert result.datasheet_detection.equipment_type == "PV_MODULE"
    assert result.datasheet_detection.manufacturer == "Demo Solar"
    assert result.datasheet_detection.model == "D-620"


def test_image_document_requires_ocr_and_uses_engine_neutral_result():
    ocr = FakeOCR()
    result = analyze_document(
        png_bytes(),
        filename="scan.png",
        mime_type="image/png",
        ocr=ocr,
    )
    assert ocr.calls == 1
    assert result.extraction.ocr_used is True
    assert result.extraction.ocr_status == "OCR_AVAILABLE"
    assert result.extraction.pages[0].method == "OCR"
    assert "Demo Solar" in result.extraction.pages[0].text


def test_image_document_without_ocr_fails_closed():
    with pytest.raises(DocumentProcessingError) as exc:
        analyze_document(
            png_bytes(),
            filename="scan.png",
            mime_type="image/png",
        )
    assert exc.value.code == "OCR_UNAVAILABLE"


def test_filename_path_and_size_boundaries_are_rejected():
    payload = text_pdf("hello " * 500)
    with pytest.raises(DocumentProcessingError):
        analyze_document(
            payload,
            filename="../secret.pdf",
            mime_type="application/pdf",
            min_native_text_chars=1,
        )
    with pytest.raises(DocumentProcessingError) as exc:
        analyze_document(
            payload,
            filename="safe.pdf",
            mime_type="application/pdf",
            max_file_bytes=1024,
            min_native_text_chars=1,
        )
    assert exc.value.code == "DOCUMENT_TOO_LARGE"


def test_conservative_table_extraction_preserves_cell_coordinates():
    tables = extract_layout_tables([
        NativePdfPage(
            page=2,
            text="A B",
            layout_text="Parameter    Value    Unit\nPmax         620      W",
        )
    ])
    assert len(tables) == 1
    table = tables[0]
    assert table.page == 2
    assert table.table_index == 0
    assert {(c.row, c.column, c.text) for c in table.cells} >= {
        (0, 0, "Parameter"),
        (0, 1, "Value"),
        (1, 0, "Pmax"),
        (1, 1, "620"),
    }


def test_embedded_pdf_image_object_produces_figure_metadata_only():
    figures = extract_embedded_figures(image_pdf(), max_pages=10)
    assert figures
    figure = figures[0]
    assert figure.page == 1
    assert figure.figure_index == 0
    assert figure.sha256 is not None
    assert figure.artifact_reference.startswith("pdf-embedded://page/1/image/0")
    assert figure.bounding_box is None
    assert figure.caption is None
    assert figure.extraction_method == "PDF_IMAGE_OBJECT"


def test_image_pdf_with_ocr_keeps_figure_metadata_and_does_not_claim_caption():
    result = analyze_document(
        image_pdf(),
        filename="image-only.pdf",
        mime_type="application/pdf",
        ocr=FakeOCR(),
        min_native_text_chars=10,
    )
    assert result.extraction.ocr_used
    assert result.extraction.figures
    assert result.extraction.figures[0].caption is None


def test_datasheet_detection_does_not_infer_identity_from_filename():
    payload = text_pdf(
        "Pmax 620 W Voc 50.2 V Vmp 42.1 V Isc 15 A Imp 14 A Module Efficiency"
    )
    result = analyze_document(
        payload,
        filename="Demo-Solar-D-620.pdf",
        mime_type="application/pdf",
        min_native_text_chars=10,
    )
    assert result.datasheet_detection.equipment_type == "PV_MODULE"
    assert result.datasheet_detection.manufacturer is None
    assert result.datasheet_detection.model is None
    assert any(
        "candidates were not supplied" in warning
        for warning in result.datasheet_detection.warnings
    )
