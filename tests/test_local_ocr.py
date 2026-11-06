"""Local OCR contract tests; opt-in tests below execute real Tesseract/Poppler."""
import io
import os
from pathlib import Path
from unittest.mock import Mock

import pytest
from PIL import Image, ImageDraw, ImageFont

from app.adapters.local_ocr import LocalTesseractOCRAdapter, local_health
from app.platform.document_intelligence import DocumentProcessingError, OCRBlock, OCRPage, OCRResult, OcrHealth
from app.services.document_intelligence import analyze_document
from app.panel import assistant_files


def tsv():
    return ("level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
            "5\t1\t1\t1\t1\t1\t10\t20\t100\t20\t92\tPmax\n"
            "5\t1\t1\t1\t1\t2\t300\t20\t70\t20\t85\t580\n").encode()


def test_tsv_preserves_units_positions_confidence_and_columns():
    page = LocalTesseractOCRAdapter._page(tsv(), 3, 1000, 1500)
    assert page.page == 3 and page.blocks[0].text == "Pmax\t580"
    token = page.blocks[0].lines[0].tokens[1]
    assert token.text == "580" and token.page == 3
    assert token.confidence == .85 and token.bounding_box.x1 == 300


def test_available_local_engine_is_selected_without_an_external_service(monkeypatch):
    monkeypatch.delenv("VIDA_OCR_SERVICE_URL", raising=False)
    monkeypatch.setattr(assistant_files, "local_health", lambda *a, **k: OcrHealth(
        status="OCR_AVAILABLE", provider="tesseract-local"))
    assert isinstance(assistant_files._ocr_adapter(), LocalTesseractOCRAdapter)
    assert assistant_files.capability()["image_text"] is True


def test_corrupt_image_and_frame_limits_are_not_success(tmp_path):
    with pytest.raises(DocumentProcessingError):
        LocalTesseractOCRAdapter._image(b"not an image", tmp_path / "x.png")


def test_deadline_rejected_before_starting_a_process():
    with pytest.raises(DocumentProcessingError) as caught:
        LocalTesseractOCRAdapter._run(["tesseract", "--version"], 0)
    assert caught.value.code == "OCR_UNAVAILABLE"


def test_oversized_pixels_rejected_before_decoding(monkeypatch, tmp_path):
    from unittest.mock import MagicMock
    image = MagicMock(width=10000, height=10000, n_frames=1)
    manager = MagicMock()
    manager.__enter__.return_value = image
    monkeypatch.setattr(Image, "open", lambda _: manager)
    with pytest.raises(DocumentProcessingError) as caught:
        LocalTesseractOCRAdapter._image(b"mock-header-only", tmp_path / "x.png")
    assert caught.value.code == "DOCUMENT_TOO_LARGE"
    image.load.assert_not_called()


def pdf_bytes(image=None, native_first=False):
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
    writer = PdfWriter()
    if native_first:
        page = writer.add_blank_page(width=600, height=800)
        font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"), NameObject("/BaseFont"): NameObject("/Helvetica")})
        page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({
            NameObject("/F1"): writer._add_object(font)})})
        stream = DecodedStreamObject()
        stream.set_data(("BT /F1 12 Tf 40 750 Td (Native digital cover: " + "verified text "*8 + ") Tj ET").encode())
        page[NameObject("/Contents")] = writer._add_object(stream)
    if image:
        raster_pdf = io.BytesIO()
        with Image.open(io.BytesIO(image)) as bitmap:
            bitmap.convert("RGB").save(raster_pdf, format="PDF", resolution=150)
        for page in PdfReader(raster_pdf).pages:
            writer.add_page(page)
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


def test_mixed_pdf_ocr_selects_only_missing_page_and_preserves_page_number():
    image = io.BytesIO()
    Image.new("RGB", (50, 50), "white").save(image, format="PNG")
    adapter = Mock()
    adapter.health.return_value = OcrHealth(status="OCR_AVAILABLE")
    def extract(payload, **kwargs):
        from pypdf import PdfReader
        assert len(PdfReader(io.BytesIO(payload)).pages) == 1
        return OCRResult(engine="test-contract", mean_confidence=.9, pages=[
            OCRPage(page=1, blocks=[OCRBlock(page=1, text="Pmax 580 W", confidence=.9, reading_order=0)])])
    adapter.extract.side_effect = extract
    result = analyze_document(pdf_bytes(image.getvalue(), native_first=True), filename="mixed.pdf",
        mime_type="application/pdf", ocr=adapter, min_native_text_chars=1)
    assert [page.method for page in result.extraction.pages] == ["NATIVE_TEXT", "OCR"]
    assert result.extraction.pages[1].page == 2
    assert result.extraction.pages[1].blocks[0].page == 2
    assert "Native digital cover" in result.extraction.pages[0].text
    assert "page:2" in result.markdown
    adapter.extract.assert_called_once()


def test_failed_scan_keeps_digital_cover_and_reports_unread_page():
    image = io.BytesIO()
    Image.new("RGB", (50, 50), "white").save(image, format="PNG")
    result = analyze_document(pdf_bytes(image.getvalue(), native_first=True), filename="mixed.pdf",
        mime_type="application/pdf", min_native_text_chars=1)
    assert result.extraction.pages[0].text
    assert not result.extraction.pages[1].text
    assert any("2" in warning for warning in result.extraction.warnings)


def sample_image(kind):
    font_file = os.getenv("VIDA_TEST_FONT", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
    if not Path(font_file).exists():
        pytest.skip("A Persian-capable test font is required")
    font = ImageFont.truetype(font_file, 54)
    image = Image.new("RGB", (1800, 1100), "white")
    draw = ImageDraw.Draw(image)
    if kind == "panel":
        lines = ["SYNTHETIC PANEL DATASHEET", "Model       TEST-580", "Pmax        580 W",
                 "Voc           52.1 V", "Isc            14.2 A"]
        for i, text in enumerate(lines):
            draw.text((80, 60 + 140*i), text, font=font, fill="black")
    else:
        lines = ["نمونه آزمایشی قبض برق", "مصرف انرژی: 1250 kWh", "توان پیک: 15 kW", "مبلغ آزمایشی: 250000 ریال"]
        if kind == "persian":
            lines = ["آزمایش خواندن متن فارسی", "انرژی خورشیدی و ذخیره ساز", "توان پنل 580 وات است"]
        for i, text in enumerate(lines):
            draw.text((1700, 60 + 160*i), text, font=font, fill="black", direction="rtl", anchor="ra")
    output = io.BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


@pytest.fixture()
def real_adapter():
    if os.getenv("VIDA_LOCAL_OCR_LIVE") != "1":
        pytest.skip("Real OCR requires VIDA_LOCAL_OCR_LIVE=1; it does not use a model API")
    directory = os.getenv("VIDA_OCR_TESSDATA_DIR", "")
    if local_health(directory).status != "OCR_AVAILABLE":
        pytest.skip("Real Persian/English OCR binaries and language files are required")
    return LocalTesseractOCRAdapter(tessdata_dir=directory)


@pytest.mark.parametrize("kind,expected", [
    ("persian", ["فارسی", "580"]),
    ("panel", ["TEST-580", "580", "52.1", "14.2"]),
    ("bill", ["قبض", "1250", "15", "250000"]),
])
def test_real_image_ocr_preserves_required_terms_and_numbers(real_adapter, kind, expected):
    result = real_adapter.extract(sample_image(kind), filename=kind+".png", mime_type="image/png")
    text = "\n".join(block.text for page in result.pages for block in page.blocks)
    for term in expected:
        assert term in text
    assert result.engine == "tesseract-local" and result.pages[0].blocks


def test_real_scanned_and_mixed_pdf(real_adapter):
    payload = pdf_bytes(sample_image("panel"), native_first=True)
    result = analyze_document(payload, filename="mixed-real.pdf", mime_type="application/pdf",
                              ocr=real_adapter, min_native_text_chars=1)
    assert [page.method for page in result.extraction.pages] == ["NATIVE_TEXT", "OCR"]
    assert "580" in result.extraction.pages[1].text
    assert "52.1" in result.extraction.pages[1].text
    assert result.extraction.pages[1].page == 2


def test_real_panel_upload_body_requires_numeric_confirmation(real_adapter, monkeypatch):
    monkeypatch.setattr(assistant_files, "_ocr_adapter", lambda: real_adapter)
    mime, result = assistant_files.extract("panel.png", sample_image("panel"))
    assert mime == "image/png" and result["ocr_used"]
    assert result["requires_confirmation"] and result["status"] == "PARTIAL"
    assert "580" in result["text"] and result["pages"][0]["page"] == 1


def test_real_private_upload_cache_and_cross_owner_denial(real_adapter, monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    from app.main import app
    from app.panel.db import reset_ready_cache
    for key, value in {"VIDA_PANEL_DB_PATH": str(tmp_path / "panel.sqlite3"),
        "VIDA_PANEL_SECRET": "ocr-test-secret", "VIDA_PANEL_DEV_OUTBOX": "true",
        "VIDA_PANEL_OUTBOX_DIR": str(tmp_path / "outbox"), "VIDA_ENVIRONMENT": "development",
        "VIDA_AI_LLM_PROVIDER": "none"}.items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv("RENDER", raising=False)
    reset_ready_cache()
    def login(email):
        client = TestClient(app)
        headers = {"X-VIDA-Panel": "1"}
        assert client.post("/panel/api/auth/email/request", json={"email": email}, headers=headers).status_code == 202
        code = (tmp_path / "outbox" / (email+".txt")).read_text().strip()
        response = client.post("/panel/api/auth/email/verify", json={"email": email, "code": code}, headers=headers)
        assert response.status_code == 200
        headers["X-CSRF-Token"] = response.json()["csrf_token"]
        return client, headers
    first, headers = login("owner@example.com")
    other, other_headers = login("other@example.com")
    adapter = Mock(wraps=real_adapter)
    monkeypatch.setattr(assistant_files, "_ocr_adapter", lambda: adapter)
    image = sample_image("panel")
    one = first.post("/panel/api/files", headers=headers, files={"file": ("panel.png", image, "image/png")})
    assert one.status_code == 200, one.text
    assert "580" in one.json()["text_excerpt"] and one.json()["requires_confirmation"]
    two = first.post("/panel/api/files", headers=headers, files={"file": ("panel.png", image, "image/png")})
    assert two.status_code == 200 and adapter.extract.call_count == 1
    assert one.json()["id"] != two.json()["id"]
    denied = other.get("/panel/api/files/" + one.json()["id"], headers=other_headers)
    assert denied.status_code == 404
    three = other.post("/panel/api/files", headers=other_headers, files={"file": ("panel.png", image, "image/png")})
    assert three.status_code == 200 and adapter.extract.call_count == 2
    reset_ready_cache()
