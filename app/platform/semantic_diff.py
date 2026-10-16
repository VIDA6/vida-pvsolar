"""Wave 2 Part C — Semantic Engineering Diff contracts.

This module defines the semantic projection only. Structural revision comparison
remains app.platform.evidence.revision_diff(), and dependency propagation remains
KnowledgeGraph.impact().
"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import Field

from .evidence import Revision
from .graph import KnowledgeGraph
from .models import Identifier, Model
from .reproducibility import Sha256, sha256_structured


SemanticChangeType = Literal["ADDED", "REMOVED", "CHANGED"]


class SemanticEngineeringDiffRequest(Model):
    before: Revision
    after: Revision
    graph: KnowledgeGraph | None = None
    representation_only_fields: set[str] = Field(default_factory=set)


class SemanticEngineeringChange(Model):
    change_type: SemanticChangeType
    subject_id: Identifier
    subject_type: str = Field(min_length=1, max_length=128)

    before_revision: int | None = Field(default=None, ge=1, strict=True)
    after_revision: int | None = Field(default=None, ge=1, strict=True)

    before_hash: Sha256 | None = None
    after_hash: Sha256 | None = None
    before_semantic_hash: Sha256 | None = None
    after_semantic_hash: Sha256 | None = None

    direct_impact: list[Identifier] = Field(default_factory=list, max_length=10000)
    transitive_impact: list[Identifier] = Field(default_factory=list, max_length=10000)
    stale_dependents: list[Identifier] = Field(default_factory=list, max_length=10000)


class SemanticEngineeringDiffResult(Model):
    before_revision: int = Field(ge=1, strict=True)
    after_revision: int = Field(ge=1, strict=True)

    before_hash: Sha256
    after_hash: Sha256
    before_semantic_hash: Sha256
    after_semantic_hash: Sha256

    structural_changes: list[dict[str, Any]] = Field(default_factory=list, max_length=100000)
    changes: list[SemanticEngineeringChange] = Field(default_factory=list, max_length=100000)
    changed_reference_ids: list[Identifier] = Field(default_factory=list, max_length=100000)

    def semantic_hash(self) -> str:
        return sha256_structured(self)
