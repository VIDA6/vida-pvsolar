"""Shared REST/MCP execution helpers for mature Phase 16 surfaces."""
from __future__ import annotations

import base64
import binascii

from ..platform.api_surface import (
    DatasheetExtractRequest,
    DiagramGenerateRequest,
    DocumentAnalyzeRequest,
)
from .bill_analysis import configured_ocr_adapter
from .datasheet_parameters import RegexDatasheetParameterExtractor
from .datasheet_pipeline import build_structured_extraction
from .diagram import (
    diagram_from_grid_network,
    diagram_from_scada_architecture,
    diagram_json,
    diagram_mermaid,
    project_workflow_diagram,
)
from .document_intelligence import analyze_document


def document_analyze(data: DocumentAnalyzeRequest) -> dict:
    try:
        payload = base64.b64decode(data.content_base64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("content_base64 must be valid canonical base64") from exc
    result = analyze_document(
        payload,
        filename=data.filename,
        mime_type=data.mime_type,
        ocr=configured_ocr_adapter(),
        manufacturer_candidates=data.manufacturer_candidates,
        model_candidates=data.model_candidates,
    )
    return result.model_dump(mode="json")


def datasheet_extract(data: DatasheetExtractRequest) -> dict:
    result = build_structured_extraction(
        data.document,
        data.text,
        RegexDatasheetParameterExtractor(),
        parser_version=data.parser_version,
    )
    return result.model_dump(mode="json")


def diagram_generate(data: DiagramGenerateRequest) -> dict:
    if data.diagram_type == "SLD":
        diagram = diagram_from_grid_network(data.grid_network)
    elif data.diagram_type == "SCADA_ARCHITECTURE":
        diagram = diagram_from_scada_architecture(data.scada_architecture)
    else:
        diagram = project_workflow_diagram(
            data.workflow_id,
            data.stage_references,
        )

    output = {
        "diagram": diagram.model_dump(mode="json"),
        "format": data.output_format,
    }
    if data.output_format in {"JSON", "BOTH"}:
        output["json"] = diagram_json(diagram)
    if data.output_format in {"MERMAID", "BOTH"}:
        output["mermaid"] = diagram_mermaid(diagram)
    return output
