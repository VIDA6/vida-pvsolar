"""Private, bounded Tesseract OCR. No uploaded bytes leave this host."""
from __future__ import annotations

import csv
import io
import os
import shutil
import subprocess
import tempfile
import threading
import time
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

from ..platform.document_intelligence import (
    BoundingBox, DocumentProcessingError, OCRBlock, OCRLine, OCRPage, OCRResult, OCRToken, OcrHealth,
)

MAX_PIXELS = 25_000_000
MAX_TSV_BYTES = 2_000_000
_PROCESSING = threading.BoundedSemaphore(1)


@lru_cache(maxsize=8)
def local_health(tessdata_dir: str = "") -> OcrHealth:
    if not shutil.which("tesseract") or not shutil.which("pdftoppm"):
        return OcrHealth(status="OCR_UNAVAILABLE", provider="tesseract-local", detail="OCR binaries are missing.")
    command = ["tesseract"] + (["--tessdata-dir", tessdata_dir] if tessdata_dir else [])
    try:
        result = subprocess.run(command + ["--list-langs"], capture_output=True, timeout=3, check=True)
        languages = set(result.stdout.decode("utf-8", errors="replace").splitlines())
        if {"fas", "eng"} <= languages:
            return OcrHealth(status="OCR_AVAILABLE", provider="tesseract-local")
    except (OSError, subprocess.SubprocessError):
        pass
    return OcrHealth(status="OCR_UNAVAILABLE", provider="tesseract-local", detail="Persian/English OCR data are missing.")


class LocalTesseractOCRAdapter:
    def __init__(self, *, tessdata_dir: str = "", timeout_seconds: float = 30, max_pages: int = 20):
        self.tessdata_dir = tessdata_dir
        self.timeout = max(.1, min(60.0, timeout_seconds))
        self.max_pages = max_pages

    def health(self) -> OcrHealth:
        return local_health(self.tessdata_dir)

    @staticmethod
    def _run(command: list[str], deadline: float) -> bytes:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise DocumentProcessingError("OCR_UNAVAILABLE", "OCR time limit exceeded.")
        try:
            result = subprocess.run(command, capture_output=True, timeout=remaining, check=True,
                                    env={**os.environ, "OMP_THREAD_LIMIT": "1"})
        except (OSError, subprocess.SubprocessError):
            raise DocumentProcessingError("OCR_UNAVAILABLE", "OCR processing failed or timed out.") from None
        if len(result.stdout) > MAX_TSV_BYTES:
            raise DocumentProcessingError("DOCUMENT_TOO_LARGE", "OCR output exceeds limit.")
        return result.stdout

    @staticmethod
    def _image(payload: bytes, output: Path) -> tuple[int, int]:
        from PIL import Image, ImageOps
        try:
            with Image.open(io.BytesIO(payload)) as image:
                if image.width * image.height > MAX_PIXELS or getattr(image, "n_frames", 1) != 1:
                    raise DocumentProcessingError("DOCUMENT_TOO_LARGE", "Image pixel/frame limit exceeded.")
                image.load()
                image = ImageOps.exif_transpose(image).convert("RGB")
                image.save(output, format="PNG")
                return image.size
        except DocumentProcessingError:
            raise
        except Exception:
            raise DocumentProcessingError("DOCUMENT_CORRUPTED", "Image could not be decoded.") from None

    @staticmethod
    def _page(tsv: bytes, page_number: int, width: int, height: int) -> OCRPage:
        groups = defaultdict(list)
        token_count = 0
        for row in csv.DictReader(io.StringIO(tsv.decode("utf-8", errors="replace")), delimiter="\t"):
            if row.get("level") != "5" or not str(row.get("text") or "").strip():
                continue
            if token_count >= 10000:
                raise DocumentProcessingError("DOCUMENT_TOO_LARGE", "OCR token limit exceeded.")
            try:
                x, y, w, h = (int(row[key]) for key in ("left", "top", "width", "height"))
                confidence = max(0, min(1, float(row["conf"]) / 100))
            except (KeyError, ValueError, TypeError):
                continue
            key = tuple(row.get(key) for key in ("block_num", "par_num", "line_num"))
            groups[key].append(OCRToken(text=row["text"].strip(), page=page_number,
                bounding_box=BoundingBox(x1=x, y1=y, x2=x+w, y2=y+h), confidence=confidence,
                language="fas+eng", reading_order=len(groups[key])))
            token_count += 1
        blocks = []
        for index, tokens in enumerate(groups.values()):
            parts = []
            for i, token in enumerate(tokens):
                if i:
                    previous = tokens[i-1].bounding_box
                    gap = token.bounding_box.x1 - previous.x2
                    parts.append("\t" if gap > max(30, height * .015) else " ")
                parts.append(token.text)
            text = "".join(parts)
            confidence = sum(token.confidence for token in tokens) / len(tokens)
            line = OCRLine(text=text, page=page_number, confidence=confidence, tokens=tokens,
                           language="fas+eng", reading_order=index)
            blocks.append(OCRBlock(text=text, page=page_number, confidence=confidence,
                                   lines=[line], language="fas+eng", reading_order=index))
        return OCRPage(page=page_number, width=width, height=height, blocks=blocks)

    def extract(self, payload: bytes, *, filename: str, mime_type: str) -> OCRResult:
        if not _PROCESSING.acquire(timeout=.1):
            raise DocumentProcessingError("OCR_UNAVAILABLE", "Local OCR is busy; retry the upload.")
        try:
            return self._extract(payload, filename=filename, mime_type=mime_type)
        finally:
            _PROCESSING.release()

    def _extract(self, payload: bytes, *, filename: str, mime_type: str) -> OCRResult:
        if self.health().status != "OCR_AVAILABLE":
            raise DocumentProcessingError("OCR_UNAVAILABLE", "Local OCR is unavailable.")
        deadline = time.monotonic() + self.timeout
        version_lines = self._run(["tesseract", "--version"], deadline).decode("utf-8", errors="replace").splitlines()
        version = version_lines[0][:120] if version_lines else None
        with tempfile.TemporaryDirectory(prefix="vida-ocr-") as directory:
            root = Path(directory)
            pages = []
            if mime_type == "application/pdf":
                from pypdf import PdfReader
                try:
                    reader = PdfReader(io.BytesIO(payload))
                    if reader.is_encrypted:
                        raise ValueError("encrypted")
                    count = len(reader.pages)
                except Exception:
                    raise DocumentProcessingError("DOCUMENT_CORRUPTED", "PDF cannot be rasterized.") from None
                if not 1 <= count <= self.max_pages:
                    raise DocumentProcessingError("DOCUMENT_PAGE_LIMIT_EXCEEDED", "PDF OCR page limit exceeded.")
                source = root / "input.pdf"
                source.write_bytes(payload)
            else:
                count = 1
            for number in range(1, count+1):
                image = root / "page.png"
                if mime_type == "application/pdf":
                    self._run(["pdftoppm", "-f", str(number), "-l", str(number), "-singlefile",
                        "-scale-to", "2500", "-r", "180", "-png", str(source), str(root / "page")], deadline)
                    width, height = self._image(image.read_bytes(), root / "ready.png")
                    image = root / "ready.png"
                else:
                    width, height = self._image(payload, image)
                command = ["tesseract", str(image), "stdout"]
                if self.tessdata_dir:
                    command += ["--tessdata-dir", self.tessdata_dir]
                data = self._run(command + ["-l", "fas+eng", "--psm", "6",
                    "-c", "tessedit_create_txt=0", "-c", "tessedit_create_tsv=1"], deadline)
                pages.append(self._page(data, number, width, height))
        confidences = [block.confidence for page in pages for block in page.blocks]
        return OCRResult(engine="tesseract-local", engine_version=version, pages=pages, languages=["fas", "eng"],
                         mean_confidence=sum(confidences)/len(confidences) if confidences else 0)
