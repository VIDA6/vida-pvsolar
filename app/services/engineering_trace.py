"""Build canonical structured engineering traces from existing Vida data."""
from __future__ import annotations

from typing import Any

from ..platform.engineering_trace import (
    EngineeringAssumptionReference,
    EngineeringCheckReference,
    EngineeringMethodReference,
    EngineeringResultReference,
    EngineeringTrace,
    EngineeringTraceRequest,
)
from ..platform.reproducibility import sha256_structured


def _calculation(package, calculation_id: str) -> dict[str, Any]:
    calculation = next(
        (
            item
            for item in package.calculation_register
            if item.get("calculation_id") == calculation_id
        ),
        None,
    )
    if calculation is None:
        raise ValueError("TRACE_CALCULATION_NOT_FOUND")
    return calculation


def _subject_node(package, calculation_id: str):
    node = next(
        (item for item in package.graph.nodes if item.node_id == calculation_id),
        None,
    )
    if node is None:
        raise ValueError("TRACE_SUBJECT_GRAPH_NODE_NOT_FOUND")
    return node


def _engine_reference(
    request: EngineeringTraceRequest,
    calculation: dict[str, Any],
):
    declared_engine_id = calculation.get("engine_id")
    engine_id = request.engine_id or declared_engine_id
    if engine_id is None:
        return None
    if not isinstance(engine_id, str) or not engine_id.strip():
        raise ValueError("TRACE_ENGINE_REFERENCE_INVALID")
    engine = next(
        (
            item
            for item in request.study_manifest.engines
            if item.engine_id == engine_id
        ),
        None,
    )
    if engine is None:
        raise ValueError("TRACE_ENGINE_REFERENCE_NOT_FOUND")
    return engine


def _method_reference(calculation: dict[str, Any]):
    method = calculation.get("method")
    if not isinstance(method, str) or not method.strip():
        return None
    version = calculation.get("method_version")
    return EngineeringMethodReference(
        method=method,
        version=str(version) if version is not None else None,
    )


def _lineage_evidence(
    request: EngineeringTraceRequest,
) -> tuple[list[str], list[str]]:
    known = {item.evidence_id for item in request.package.evidence}
    lineage = request.package.graph.trace(request.calculation_id)
    references: set[str] = set()
    limitations: set[str] = set()

    for node_id in lineage:
        if not node_id.startswith("evidence:"):
            continue
        evidence_id = node_id[len("evidence:") :]
        if evidence_id in known:
            references.add(evidence_id)
        else:
            limitations.add(
                f"EVIDENCE_REFERENCE_NOT_IN_PACKAGE:{evidence_id}"
            )
    return sorted(references), sorted(limitations)


def _validation_references(request: EngineeringTraceRequest) -> list[str]:
    token = f"result:{request.calculation_id}"
    return sorted(
        {
            item.evidence_id
            for item in request.study_manifest.validation_evidence
            if token in item.reference
        }
    )


def _dependency_references(request: EngineeringTraceRequest) -> list[str]:
    impact = request.package.graph.impact([request.calculation_id])
    return sorted(set(impact["stale_results"]))


def _check_references(calculation: dict[str, Any]) -> list[EngineeringCheckReference]:
    rows: list[EngineeringCheckReference] = []
    for item in calculation.get("checks", []):
        if not isinstance(item, dict):
            raise ValueError("TRACE_CHECK_RECORD_INVALID")
        rows.append(
            EngineeringCheckReference(
                category=str(item.get("category") or ""),
                status=item.get("status"),
                calculated_value=item.get("calculated_value"),
                limit=item.get("limit"),
                reason=str(item.get("reason") or ""),
                source=str(item.get("source") or ""),
            )
        )
    return sorted(rows, key=lambda item: (item.category, item.status, item.reason, item.source))


def build_engineering_trace(
    request: EngineeringTraceRequest,
) -> EngineeringTrace:
    package = request.package
    package.safe()

    if (
        request.study_manifest.project_id is not None
        and request.study_manifest.project_id != package.project_id
    ):
        raise ValueError("TRACE_PROJECT_CONTEXT_MISMATCH")

    calculation = _calculation(package, request.calculation_id)
    subject = _subject_node(package, request.calculation_id)

    if "result" not in calculation:
        raise ValueError("TRACE_RESULT_NOT_AVAILABLE")

    method_reference = _method_reference(calculation)
    engine_reference = _engine_reference(request, calculation)
    evidence_references, evidence_limitations = _lineage_evidence(request)
    validation_references = _validation_references(request)
    dependency_references = _dependency_references(request)

    assumptions = sorted(
        {
            str(item).strip()
            for item in calculation.get("assumptions", [])
            if str(item).strip()
        }
    )

    limitations = set(str(item) for item in package.limitations)
    limitations.update(
        str(item)
        for item in calculation.get("limitations", [])
        if str(item)
    )
    limitations.update(evidence_limitations)
    if method_reference is None:
        limitations.add("METHOD_REFERENCE_NOT_AVAILABLE")
    if engine_reference is None:
        limitations.add("ENGINE_REFERENCE_NOT_AVAILABLE")
    if not validation_references:
        limitations.add("VALIDATION_REFERENCE_NOT_AVAILABLE")

    input_references = sorted(
        {
            str(item)
            for item in calculation.get("input_references", [])
            if str(item)
        }
    )
    warnings = sorted(
        {
            str(item)
            for item in calculation.get("warnings", [])
            if str(item)
        }
    )
    check_references = _check_references(calculation)

    status = (
        str(calculation["status"])
        if calculation.get("status") is not None
        else None
    )

    return EngineeringTrace(
        project_id=package.project_id,
        study_id=request.study_manifest.study_id,
        subject_id=request.calculation_id,
        subject_type=subject.type,
        revision=subject.revision,
        input_references=input_references,
        method_reference=method_reference,
        engine_reference=engine_reference,
        result_reference=EngineeringResultReference(
            result_id=request.calculation_id,
            result_hash=sha256_structured(calculation["result"]),
            status=status,
        ),
        evidence_references=evidence_references,
        validation_references=validation_references,
        dependency_references=dependency_references,
        assumptions=[
            EngineeringAssumptionReference(statement=item)
            for item in assumptions
        ],
        check_references=check_references,
        warnings=warnings,
        limitations=sorted(limitations),
    )
