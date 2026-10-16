"""Optional OCR-service boundary. PaddleOCR is not a Vida Core dependency."""
from __future__ import annotations

from typing import Protocol

import httpx

from ..platform.document_intelligence import (
    DocumentProcessingError, OCRResult, OcrHealth,
)


class OCRAdapter(Protocol):
    def health(self) -> OcrHealth: ...
    def extract(self, payload: bytes, *, filename: str, mime_type: str) -> OCRResult: ...


class UnavailableOCRAdapter:
    def health(self) -> OcrHealth:
        return OcrHealth(
            status='OCR_UNAVAILABLE',
            detail='No optional OCR service is configured.',
        )

    def extract(self, payload: bytes, *, filename: str, mime_type: str) -> OCRResult:
        raise DocumentProcessingError(
            'OCR_UNAVAILABLE', 'No optional OCR service is configured.'
        )


class HttpOCRServiceAdapter:
    """Generic JSON OCR service adapter.

    The remote service may use PaddleOCR or another engine, but it must return
    the engine-neutral OCRResult schema.
    """
    def __init__(self, base_url: str, *, token: str = '', timeout_seconds: float = 25.0):
        if not base_url.strip():
            raise ValueError('OCR service URL is required')
        self.base_url = base_url.rstrip('/')
        self.token = token
        self.timeout = timeout_seconds

    def _headers(self) -> dict[str, str]:
        return {'Authorization': f'Bearer {self.token}'} if self.token else {}

    def health(self) -> OcrHealth:
        try:
            response = httpx.get(
                f'{self.base_url}/health',
                headers=self._headers(),
                timeout=min(self.timeout, 5.0),
            )
            response.raise_for_status()
            provider = None
            try:
                provider = response.json().get('provider')
            except Exception:
                provider = None
            return OcrHealth(
                status='OCR_AVAILABLE',
                provider=provider or 'optional-http-ocr-service',
            )
        except Exception as exc:
            return OcrHealth(
                status='OCR_UNAVAILABLE',
                provider='optional-http-ocr-service',
                detail=f'Health check failed: {type(exc).__name__}',
            )

    def extract(self, payload: bytes, *, filename: str, mime_type: str) -> OCRResult:
        try:
            response = httpx.post(
                f'{self.base_url}/ocr',
                files={'file': (filename, payload, mime_type)},
                headers=self._headers(),
                timeout=self.timeout,
            )
            response.raise_for_status()
            return OCRResult.model_validate(response.json())
        except DocumentProcessingError:
            raise
        except Exception as exc:
            raise DocumentProcessingError(
                'OCR_UNAVAILABLE',
                f'OCR service request failed: {type(exc).__name__}.',
            ) from None
