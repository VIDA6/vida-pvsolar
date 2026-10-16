"""Semantic interpretation over existing revision and graph infrastructure."""
from __future__ import annotations

import json
from typing import Any

from ..platform.evidence import revision_diff
from ..platform.reproducibility import sha256_structured
from ..platform.semantic_diff import (
    SemanticEngineeringChange,
    SemanticEngineeringDiffRequest,
    SemanticEngineeringDiffResult,
)


# Repository-observed canonical/stable identity fields.
_STABLE_ID_FIELDS = (
    "component_id",
    "asset_id",
    "requirement_id",
    "reference_id",
    "calculation_id",
    "evidence_id",
    "node_id",
    "study_id",
    "traceability_id",
    "subject_id",
)

_ID_TYPE_DEFAULTS = {
    "component_id": "ASSET",
    "asset_id": "ASSET",
    "requirement_id": "REQUIREMENT",
    "reference_id": "REFERENCE",
    "calculation_id": "CALCULATION",
    "evidence_id": "EVIDENCE",
    "node_id": "NODE",
    "study_id": "STUDY",
    "traceability_id": "REQUIREMENT_TRACEABILITY",
    "subject_id": "SUBJECT",
}

# Only collections whose repository/domain conventions make ordering irrelevant
# are normalized as sets. Unknown collections remain order-sensitive.
_ORDER_INSENSITIVE_RECORD_COLLECTIONS = {
    "components",
    "assets",
    "requirements",
    "references",
    "affected",
}

_ORDER_INSENSITIVE_SCALAR_COLLECTIONS = {
    "evidence_ids",
    "review_evidence_ids",
    "changed_artifact_ids",
}

_ORDER_INSENSITIVE_LINK_COLLECTIONS = {
    "links",
}


def _identity(record: dict[str, Any]) -> tuple[str, str] | None:
    for field in _STABLE_ID_FIELDS:
        value = record.get(field)
        if not isinstance(value, str) or not value:
            continue

        if field == "reference_id":
            # RequirementTraceLink uses {stage, reference_id} as a pointer to a
            # canonical reference; it is not itself a subject definition.
            # CanonicalTraceReference carries project/site context and/or
            # revision/content hash metadata.
            defining_fields = {
                "tenant_id",
                "project_id",
                "site_id",
                "revision",
                "content_hash",
            }
            if not (defining_fields & set(record)):
                continue

        return field, value
    return None


def _normalize_string(value: str) -> str:
    # C1 representation normalization: insignificant whitespace only.
    return " ".join(value.split())


def _representation_metadata_fields(record: dict[str, Any]) -> set[str]:
    # Reuse existing repository semantic-payload conventions rather than
    # inventing a global timestamp policy.
    if "traceability_id" in record:
        return {"created_at", "updated_at"}
    if "change_id" in record and "affected" in record:
        return {"created_at"}
    return set()


def _normalize(
    value: Any,
    *,
    representation_only_fields: set[str],
    field_name: str | None = None,
) -> Any:
    if isinstance(value, dict):
        normalized: dict[str, Any] = {}
        metadata_fields = _representation_metadata_fields(value)
        for key, item in value.items():
            if key in representation_only_fields or key in metadata_fields:
                continue
            # Revision metadata is history/identity metadata, not engineering meaning.
            if key in {"revision", "supersedes_revision"}:
                continue
            normalized[key] = _normalize(
                item,
                representation_only_fields=representation_only_fields,
                field_name=key,
            )
        return normalized

    if isinstance(value, list):
        items = [
            _normalize(
                item,
                representation_only_fields=representation_only_fields,
                field_name=None,
            )
            for item in value
        ]

        if field_name in _ORDER_INSENSITIVE_SCALAR_COLLECTIONS:
            return sorted(items, key=lambda item: sha256_structured(item))

        if field_name in _ORDER_INSENSITIVE_LINK_COLLECTIONS:
            if all(isinstance(item, dict) for item in items):
                return sorted(
                    items,
                    key=lambda item: (
                        str(item.get("stage") or ""),
                        str(item.get("reference_id") or ""),
                    ),
                )
            return items

        if field_name in _ORDER_INSENSITIVE_RECORD_COLLECTIONS:
            if items and all(
                isinstance(item, dict) and _identity(item) is not None
                for item in items
            ):
                return sorted(
                    items,
                    key=lambda item: (_identity(item)[0], _identity(item)[1]),
                )

        # Unknown collections remain order-sensitive. This prevents a semantic
        # layer from erasing real engineering sequence such as dispatch order,
        # string assignment, time series, or ordered control steps.
        return items

    if isinstance(value, str):
        return _normalize_string(value)

    return value

def _subjects(payload: Any) -> dict[str, dict[str, Any]]:
    found: dict[str, dict[str, Any]] = {}

    def walk(value: Any) -> None:
        if isinstance(value, dict):
            identity = _identity(value)
            if identity is not None:
                _field, subject_id = identity
                if subject_id in found:
                    raise ValueError(f"DUPLICATE_STABLE_SUBJECT_ID:{subject_id}")
                found[subject_id] = value
            for item in value.values():
                walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)

    walk(payload)
    return found


def _subject_type(
    record: dict[str, Any],
    *,
    graph_node_type: str | None = None,
) -> str:
    if graph_node_type is not None:
        return graph_node_type
    identity = _identity(record)
    if identity is None:
        return "SUBJECT"
    field, _subject_id = identity
    candidate = record.get("kind") or record.get("type")
    if isinstance(candidate, str) and candidate.strip():
        return candidate.strip()
    return _ID_TYPE_DEFAULTS[field]


def _subject_revision(
    record: dict[str, Any],
    *,
    fallback_revision: int,
) -> int:
    value = record.get("revision")
    if isinstance(value, int) and not isinstance(value, bool) and value >= 1:
        return value
    return fallback_revision


def _semantic_hash(
    value: Any,
    *,
    representation_only_fields: set[str],
) -> str:
    return sha256_structured(
        _normalize(
            value,
            representation_only_fields=representation_only_fields,
        )
    )


def _impact_for(request: SemanticEngineeringDiffRequest, subject_id: str):
    if request.graph is None:
        return [], [], []
    # The canonical KnowledgeGraph contract owns unknown-node validation,
    # traversal, and stale propagation. Do not pre-filter or duplicate it here.
    impact = request.graph.impact([subject_id])
    return (
        list(impact["direct_dependencies"]),
        list(impact["transitive_dependencies"]),
        list(impact["stale_results"]),
    )


def compare_engineering_revisions(
    request: SemanticEngineeringDiffRequest,
) -> SemanticEngineeringDiffResult:
    # Mandatory existing structural-diff source. We intentionally do not rebuild
    # structural revision comparison here.
    structural_changes = revision_diff(request.before, request.after)

    before_payload = json.loads(request.before.payload_json)
    after_payload = json.loads(request.after.payload_json)

    before_subjects = _subjects(before_payload)
    after_subjects = _subjects(after_payload)

    changes: list[SemanticEngineeringChange] = []
    graph_node_types = (
        {node.node_id: node.type for node in request.graph.nodes}
        if request.graph is not None
        else {}
    )
    all_ids = sorted(set(before_subjects) | set(after_subjects))

    for subject_id in all_ids:
        before_subject = before_subjects.get(subject_id)
        after_subject = after_subjects.get(subject_id)

        before_raw_hash = (
            sha256_structured(before_subject)
            if before_subject is not None
            else None
        )
        after_raw_hash = (
            sha256_structured(after_subject)
            if after_subject is not None
            else None
        )
        before_semantic = (
            _semantic_hash(
                before_subject,
                representation_only_fields=request.representation_only_fields,
            )
            if before_subject is not None
            else None
        )
        after_semantic = (
            _semantic_hash(
                after_subject,
                representation_only_fields=request.representation_only_fields,
            )
            if after_subject is not None
            else None
        )

        change_type = None
        if before_subject is None:
            change_type = "ADDED"
        elif after_subject is None:
            change_type = "REMOVED"
        elif before_semantic != after_semantic:
            change_type = "CHANGED"

        if change_type is None:
            continue

        direct, transitive, stale = _impact_for(request, subject_id)
        reference = after_subject if after_subject is not None else before_subject
        changes.append(
            SemanticEngineeringChange(
                change_type=change_type,
                subject_id=subject_id,
                subject_type=_subject_type(
                    reference,
                    graph_node_type=graph_node_types.get(subject_id),
                ),
                before_revision=(
                    _subject_revision(
                        before_subject,
                        fallback_revision=request.before.revision,
                    )
                    if before_subject is not None
                    else None
                ),
                after_revision=(
                    _subject_revision(
                        after_subject,
                        fallback_revision=request.after.revision,
                    )
                    if after_subject is not None
                    else None
                ),
                before_hash=before_raw_hash,
                after_hash=after_raw_hash,
                before_semantic_hash=before_semantic,
                after_semantic_hash=after_semantic,
                direct_impact=direct,
                transitive_impact=transitive,
                stale_dependents=stale,
            )
        )

    before_semantic_hash = _semantic_hash(
        before_payload,
        representation_only_fields=request.representation_only_fields,
    )
    after_semantic_hash = _semantic_hash(
        after_payload,
        representation_only_fields=request.representation_only_fields,
    )

    if before_semantic_hash != after_semantic_hash and not changes:
        raise ValueError("SEMANTIC_SUBJECT_ID_REQUIRED")

    return SemanticEngineeringDiffResult(
        before_revision=request.before.revision,
        after_revision=request.after.revision,
        before_hash=request.before.payload_hash,
        after_hash=request.after.payload_hash,
        before_semantic_hash=before_semantic_hash,
        after_semantic_hash=after_semantic_hash,
        structural_changes=structural_changes,
        changes=changes,
        changed_reference_ids=sorted(item.subject_id for item in changes),
    )
