"""Safe native PDF text/layout adapter using pypdf; no script/action execution."""
from __future__ import annotations

import hashlib
import io
import re
from dataclasses import dataclass

from pypdf import PdfReader

from ..platform.document_intelligence import (
    DocumentFigure, DocumentProcessingError, DocumentTable, TableCell,
)


@dataclass(frozen=True)
class NativePdfPage:
    page: int
    text: str
    layout_text: str


class PypdfNativeAdapter:
    def extract(self, payload: bytes, *, max_pages: int) -> list[NativePdfPage]:
        try:
            reader = PdfReader(io.BytesIO(payload), strict=False)
            if reader.is_encrypted:
                raise DocumentProcessingError(
                    'DOCUMENT_CORRUPTED',
                    'Encrypted PDFs are not accepted by the read-only document parser.',
                )
            if len(reader.pages) > max_pages:
                raise DocumentProcessingError(
                    'DOCUMENT_PAGE_LIMIT_EXCEEDED',
                    f'PDF has {len(reader.pages)} pages; limit is {max_pages}.',
                )
            pages: list[NativePdfPage] = []
            for index, page in enumerate(reader.pages, start=1):
                try:
                    text = page.extract_text() or ''
                    layout = page.extract_text(
                        extraction_mode='layout',
                        layout_mode_space_vertically=False,
                    ) or ''
                except Exception as exc:
                    raise DocumentProcessingError(
                        'DOCUMENT_CORRUPTED',
                        f'PDF page {index} text extraction failed: {type(exc).__name__}.',
                    ) from None
                pages.append(NativePdfPage(index, text, layout))
            if not pages:
                raise DocumentProcessingError(
                    'DOCUMENT_CORRUPTED', 'PDF contains no pages.'
                )
            return pages
        except DocumentProcessingError:
            raise
        except Exception as exc:
            raise DocumentProcessingError(
                'DOCUMENT_CORRUPTED',
                f'PDF could not be parsed: {type(exc).__name__}.',
            ) from None


_TABLE_SPLIT = re.compile(r'\s{2,}')


def extract_layout_tables(pages: list[NativePdfPage]) -> list[DocumentTable]:
    """Conservative whitespace-layout table detector.

    This is not a semantic table-recognition engine. It preserves rows/cells only
    when pypdf layout text contains repeated multi-column whitespace structure.
    """
    tables: list[DocumentTable] = []
    for page in pages:
        rows: list[list[str]] = []
        for line in page.layout_text.splitlines():
            cells = [c.strip() for c in _TABLE_SPLIT.split(line.strip()) if c.strip()]
            if len(cells) >= 2:
                rows.append(cells)
        if len(rows) < 2:
            continue
        max_cols = max(len(row) for row in rows)
        stable_rows = [row for row in rows if len(row) >= 2]
        if len(stable_rows) < 2 or max_cols < 2:
            continue
        cells_out: list[TableCell] = []
        for row_index, row in enumerate(stable_rows):
            for col_index, value in enumerate(row):
                cells_out.append(TableCell(
                    page=page.page, table_index=0, row=row_index,
                    column=col_index, text=value, confidence=0.75,
                    extraction_method='TABLE_EXTRACTION',
                ))
        tables.append(DocumentTable(
            page=page.page, table_index=0, cells=cells_out
        ))
    return tables


_IMAGE_MEDIA_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".jp2": "image/jp2",
    ".tif": "image/tiff",
    ".tiff": "image/tiff",
    ".bmp": "image/bmp",
}


def extract_embedded_figures(
    payload: bytes,
    *,
    max_pages: int,
    max_figures: int = 10000,
) -> list[DocumentFigure]:
    """Extract embedded PDF image-object metadata without semantic interpretation."""
    if max_figures < 1:
        raise ValueError("max_figures must be positive")
    try:
        reader = PdfReader(io.BytesIO(payload), strict=False)
        if reader.is_encrypted:
            raise DocumentProcessingError(
                "DOCUMENT_CORRUPTED",
                "Encrypted PDFs are not accepted by the read-only document parser.",
            )
        if len(reader.pages) > max_pages:
            raise DocumentProcessingError(
                "DOCUMENT_PAGE_LIMIT_EXCEEDED",
                f"PDF has {len(reader.pages)} pages; limit is {max_pages}.",
            )
        figures: list[DocumentFigure] = []
        for page_index, page in enumerate(reader.pages, start=1):
            try:
                images = page.images
                for image_index, image in enumerate(images):
                    if len(figures) >= max_figures:
                        raise DocumentProcessingError(
                            "DOCUMENT_PAGE_LIMIT_EXCEEDED",
                            f"Embedded figure count exceeds {max_figures}.",
                        )
                    data = bytes(getattr(image, "data", b""))
                    if not data:
                        continue
                    name = str(getattr(image, "name", "") or "")
                    suffix = ""
                    if "." in name:
                        suffix = "." + name.rsplit(".", 1)[-1].lower()
                    figures.append(
                        DocumentFigure(
                            page=page_index,
                            figure_index=image_index,
                            bounding_box=None,
                            caption=None,
                            artifact_reference=(
                                f"pdf-embedded://page/{page_index}/image/{image_index}"
                            ),
                            sha256=hashlib.sha256(data).hexdigest(),
                            media_type=_IMAGE_MEDIA_TYPES.get(suffix),
                            extraction_method="PDF_IMAGE_OBJECT",
                        )
                    )
            except DocumentProcessingError:
                raise
            except Exception:
                # An unsupported image object should not invalidate otherwise readable text.
                continue
        return figures
    except DocumentProcessingError:
        raise
    except Exception as exc:
        raise DocumentProcessingError(
            "DOCUMENT_CORRUPTED",
            f"PDF embedded-image inspection failed: {type(exc).__name__}.",
        ) from None
