"""Wave 2 canonical structured engineering trace contracts.

EngineeringTrace is provenance/lineage data only. It contains no generated
engineering rationale, no hidden model reasoning, and no natural-language
causality beyond explicit canonical records.
"""
from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import Field

from .graph import NodeType
from .models import Identifier, Model
from .package import EngineeringPackage
from .reproducibility import EngineSnapshot, Sha256, StudyManifest, sha256_structured


NonEmpty = Annotated[str, Field(min_length=1, max_length=2048)]


class EngineeringMethodReference(Model):
    method: NonEmpty
    version: str | None = Field(default=None, max_length=128)


class EngineeringResultReference(Model):
    result_id: Identifier
    result_hash: Sha256
    status: str | None = Field(default=None, max_length=128)


class EngineeringAssumptionReference(Model):
    statement: NonEmpty
    status: Literal["ASSUMED"] = "ASSUMED"


class EngineeringCheckReference(Model):
    category: NonEmpty
    status: Literal["PASS", "WARNING", "FAIL", "NOT_CHECKED"]
    calculated_value: Any = None
    limit: Any = None
    reason: NonEmpty
    source: NonEmpty


class EngineeringTraceRequest(Model):
    package: EngineeringPackage
    calculation_id: Identifier
    study_manifest: StudyManifest
    engine_id: Identifier | None = None


class EngineeringTrace(Model):
    project_id: Identifier
    study_id: Identifier
    subject_id: Identifier
    subject_type: NodeType
    revision: int = Field(ge=1, strict=True)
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

    def semantic_hash(self) -> str:
        return sha256_structured(self)
