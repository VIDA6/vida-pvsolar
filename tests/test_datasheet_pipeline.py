from datetime import datetime, timezone

import pytest

from app.platform.datasheets import DatasheetDocument, ExtractedParameter
from app.services.datasheet_pipeline import (
    build_structured_extraction, extract_document_text,
)


class Native:
    def __init__(self, pages):
        self.pages = pages
    def extract_pages(self, payload):
        return self.pages


class Tables:
    def __init__(self, rows):
        self.rows = rows
    def extract_tables(self, payload):
        return self.rows


class OCR:
    def __init__(self, pages):
        self.pages = pages
    def extract_pages(self, payload):
        return self.pages


class Extractor:
    def extract(self, *, document, text):
        return [
            ExtractedParameter(
                parameter_name='pmax_w', value=620, normalized_value='620',
                unit='W', page=1, raw_label='Pmax', raw_value='620 W',
                extraction_method='NATIVE_TEXT_REGEX_V1',
            )
        ]
def document(source_type='MANUFACTURER_DATASHEET'):
    return DatasheetDocument(
        document_id='doc.demo.620', equipment_type='PV_MODULE',
        manufacturer='Demo Solar', model='D-620',
        source_type=source_type, source_reference='fixture',
        sha256='a' * 64,
        downloaded_at=datetime(2026, 10, 2, tzinfo=timezone.utc),
        page_count=1, pages=['placeholder'],
    )


def test_native_text_and_tables_are_used_before_ocr():
    bundle = extract_document_text(
        b'pdf-bytes',
        native_text=Native(['Demo Solar D-620 ' + ('spec ' * 30)]),
        tables=Tables(['Pmax | 620 W']),
        ocr=OCR(['OCR SHOULD NOT BE USED']),
        min_native_text_chars=80,
    )
    assert bundle.text_method == 'NATIVE_TEXT_WITH_TABLES'
    assert bundle.native_text_used
    assert bundle.table_parser_used
    assert not bundle.ocr_used
    assert bundle.tables == ['Pmax | 620 W']


def test_ocr_is_isolated_fallback_when_native_text_is_insufficient():
    bundle = extract_document_text(
        b'scanned-pdf',
        native_text=Native(['x']),
        tables=Tables([]),
        ocr=OCR(['Demo Solar D-620 scanned datasheet']),
        min_native_text_chars=80,
    )
    assert bundle.text_method == 'OCR_FALLBACK'
    assert bundle.ocr_used
    assert bundle.pages[0].startswith('Demo Solar')
def test_structured_extraction_preserves_document_and_source_provenance():
    doc = document()
    text = extract_document_text(
        b'pdf-bytes',
        native_text=Native(['Demo Solar D-620 ' + ('spec ' * 30)]),
        min_native_text_chars=20,
    )
    result = build_structured_extraction(
        doc, text, Extractor(), parser_version='structured-v1'
    )
    assert result.status == 'EXTRACTED'
    assert result.exact_model_found
    assert result.manufacturer_found
    assert result.source_priority == 2
    assert result.parameters[0].page == 1


def test_missing_ocr_is_explicit_when_no_usable_native_text_exists():
    with pytest.raises(ValueError, match='no OCR adapter'):
        extract_document_text(
            b'scanned',
            native_text=Native([]),
            min_native_text_chars=20,
        )
