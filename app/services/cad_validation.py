"""Independent CAD syntax/semantic validation helpers."""
from __future__ import annotations

from ..platform.cad import CADBlockReference, CADDocument, CADLine, CADPolygon, CADPolyline


def validate_cad_document(document: CADDocument) -> dict:
    issues: list[dict] = []
    layers = {item.name for item in document.layers}

    for entity in document.entities:
        if entity.layer not in layers:
            issues.append({"code": "UNKNOWN_LAYER", "entity_id": entity.entity_id})
        if isinstance(entity, CADLine) and entity.start == entity.end:
            issues.append({"code": "ZERO_LENGTH", "entity_id": entity.entity_id})
        if isinstance(entity, CADPolygon) and len(entity.points) < 3:
            issues.append({"code": "INVALID_POLYGON", "entity_id": entity.entity_id})
        if isinstance(entity, CADPolyline) and len(entity.points) < 2:
            issues.append({"code": "INVALID_POLYLINE", "entity_id": entity.entity_id})

    known_blocks = {item.block_name for item in document.blocks}
    for entity in document.entities:
        if (
            isinstance(entity, CADBlockReference)
            and entity.block_name not in known_blocks
        ):
            issues.append({
                "code": "UNKNOWN_BLOCK_REFERENCE",
                "entity_id": entity.entity_id,
            })

    return {
        "valid": not issues,
        "issues": issues,
        "entity_count": len(document.entities),
        "layer_count": len(document.layers),
        "geometry_hash": document.geometry_hash(),
        "semantic_hash": document.semantic_hash(),
        "engineering_validation": "SEPARATE_CANONICAL_REFERENCE_VALIDATION_REQUIRED",
    }
