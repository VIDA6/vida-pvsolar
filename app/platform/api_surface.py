"""Typed public-surface request contracts shared by REST and MCP."""
from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field, model_validator

from .datasheets import DatasheetDocument, DocumentTextBundle
from .document_intelligence import DocumentMime
from .grid import GridNetwork
from .models import Identifier, Model
from .professional import SCADAArchitecture


class DocumentAnalyzeRequest(Model):
    filename: Annotated[str, Field(min_length=1, max_length=512)]
    mime_type: DocumentMime
    content_base64: Annotated[str, Field(min_length=4, max_length=28_000_000)]
    manufacturer_candidates: list[Annotated[str, Field(min_length=1, max_length=256)]] = Field(
        default_factory=list, max_length=200
    )
    model_candidates: list[Annotated[str, Field(min_length=1, max_length=256)]] = Field(
        default_factory=list, max_length=500
    )


class DatasheetExtractRequest(Model):
    document: DatasheetDocument
    text: DocumentTextBundle
    parser_version: Annotated[str, Field(min_length=1, max_length=128)] = "vida-regex-v2"


class DiagramGenerateRequest(Model):
    diagram_type: Literal["SLD", "SCADA_ARCHITECTURE", "PROJECT_WORKFLOW"]
    output_format: Literal["JSON", "MERMAID", "BOTH"] = "BOTH"
    grid_network: GridNetwork | None = None
    scada_architecture: SCADAArchitecture | None = None
    workflow_id: Identifier | None = None
    stage_references: dict[str, Annotated[str, Field(min_length=1, max_length=1024)]] = Field(
        default_factory=dict
    )

    @model_validator(mode="after")
    def one_source(self):
        if len(self.stage_references) > 50:
            raise ValueError("stage_references exceeds supported limit")
        if self.diagram_type == "SLD":
            if self.grid_network is None:
                raise ValueError("SLD requires grid_network")
            if self.scada_architecture is not None or self.workflow_id is not None or self.stage_references:
                raise ValueError("SLD accepts only grid_network source")
        elif self.diagram_type == "SCADA_ARCHITECTURE":
            if self.scada_architecture is None:
                raise ValueError("SCADA_ARCHITECTURE requires scada_architecture")
            if self.grid_network is not None or self.workflow_id is not None or self.stage_references:
                raise ValueError("SCADA_ARCHITECTURE accepts only scada_architecture source")
        else:
            if self.workflow_id is None or not self.stage_references:
                raise ValueError("PROJECT_WORKFLOW requires workflow_id and stage_references")
            if self.grid_network is not None or self.scada_architecture is not None:
                raise ValueError("PROJECT_WORKFLOW accepts only workflow references")
        return self
