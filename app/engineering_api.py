"""Authenticated computation-only REST surfaces for mature engineering capabilities."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from .platform.api_surface import (
    DatasheetExtractRequest,
    DiagramGenerateRequest,
    DocumentAnalyzeRequest,
)
from .platform.document_intelligence import DocumentProcessingError
from .platform.engineering_pipeline import UnifiedEngineeringPipelineRequest
from .platform.rooftop import RooftopStudyRequest
from .services import api_surface, rooftop_intelligence
from .services.engineering_pipeline import run_engineering_pipeline
from .security import safe_public_error_detail


router = APIRouter()


def _request_error(exc: Exception) -> HTTPException:
    if isinstance(exc, DocumentProcessingError):
        status = {
            "DOCUMENT_TOO_LARGE": 413,
            "UNSUPPORTED_DOCUMENT_TYPE": 415,
            "OCR_UNAVAILABLE": 503,
            "DOCUMENT_PAGE_LIMIT_EXCEEDED": 413,
        }.get(exc.code, 400)
        return HTTPException(status_code=status, detail=exc.code)
    if isinstance(exc, (ValueError, TypeError)):
        return HTTPException(
            status_code=400,
            detail=safe_public_error_detail(exc, "Invalid engineering request"),
        )
    return HTTPException(status_code=500, detail="Engineering request could not be processed")


@router.post("/v1/rooftop/analyze")
def analyze_rooftop(data: RooftopStudyRequest):
    try:
        return rooftop_intelligence.analyze_rooftop(data).model_dump(mode="json")
    except Exception as exc:
        raise _request_error(exc) from None


@router.post("/v1/documents/analyze")
def document_analyze(data: DocumentAnalyzeRequest):
    try:
        return api_surface.document_analyze(data)
    except Exception as exc:
        raise _request_error(exc) from None


@router.post("/v1/datasheets/extract")
def datasheet_extract(data: DatasheetExtractRequest):
    try:
        return api_surface.datasheet_extract(data)
    except Exception as exc:
        raise _request_error(exc) from None


@router.post("/v1/diagrams/generate")
def diagram_generate(data: DiagramGenerateRequest):
    try:
        return api_surface.diagram_generate(data)
    except Exception as exc:
        raise _request_error(exc) from None


@router.post("/v1/engineering/pipeline/run")
def engineering_pipeline_run(data: UnifiedEngineeringPipelineRequest):
    try:
        return run_engineering_pipeline(data).model_dump(mode="json")
    except Exception as exc:
        raise _request_error(exc) from None
