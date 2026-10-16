"""Wave 2 structured Explainable Engineering presentation contract.

Canonical explanations are deterministic projections of EngineeringTrace.
They do not store hidden model reasoning or invent engineering causality.
"""
from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field

from .engineering_trace import (
    EngineeringAssumptionReference,
    EngineeringCheckReference,
    EngineeringMethodReference,
    EngineeringResultReference,
    EngineeringTraceRequest,
)
from .graph import NodeType
from .models import Identifier, Model
from .reproducibility import EngineSnapshot, sha256_structured


NonEmpty = Annotated[str, Field(min_length=1, max_length=2048)]

# Backward-compatible public names for the explanation layer.
ExplanationMethodReference = EngineeringMethodReference
ExplanationResultReference = EngineeringResultReference
ExplanationAssumption = EngineeringAssumptionReference


class EngineeringExplanationRequest(EngineeringTraceRequest):
    pass


class EngineeringExplanationAccessContext(Model):
    tenant_id: Identifier
    project_id: Identifier
    revision: int = Field(ge=1, strict=True)


class EngineeringExplanation(Model):
    project_id: Identifier
    study_id: Identifier
    subject_id: Identifier
    subject_type: NodeType
    revision: int = Field(ge=1, strict=True)
    statement: NonEmpty
    input_references: list[str] = Field(default_factory=list, max_length=10000)
    method_reference: EngineeringMethodReference | None = None
    engine_reference: EngineSnapshot | None = None
    result_reference: EngineeringResultReference
    evidence_references: list[Identifier] = Field(default_factory=list, max_length=10000)
    validation_references: list[Identifier] = Field(default_factory=list, max_length=10000)
    dependency_references: list[Identifier] = Field(default_factory=list, max_length=10000)
    assumptions: list[EngineeringAssumptionReference] = Field(default_factory=list, max_length=1000)
    check_references: list[EngineeringCheckReference] = Field(default_factory=list, max_length=10000)
    warnings: list[str] = Field(default_factory=list, max_length=1000)
    limitations: list[str] = Field(default_factory=list, max_length=1000)
    confidence_basis: Literal["STRUCTURED_PROVENANCE_ONLY"] = "STRUCTURED_PROVENANCE_ONLY"

    def semantic_hash(self) -> str:
        return sha256_structured(self)
