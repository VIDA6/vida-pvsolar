"""Render deterministic Explainable Engineering output from EngineeringTrace."""
from __future__ import annotations

from ..auth import Principal
from ..platform.engineering_explanation import (
    EngineeringExplanation,
    EngineeringExplanationAccessContext,
    EngineeringExplanationRequest,
)
from ..platform.engineering_trace import EngineeringTraceRequest
from .engineering_trace import build_engineering_trace
from .enterprise_security import (
    assert_same_project,
    assert_same_revision,
    authorize_enterprise_resource,
)


def _statement(trace) -> str:
    status_text = (
        trace.result_reference.status
        if trace.result_reference.status is not None
        else "UNSPECIFIED"
    )
    method_reference = trace.method_reference
    if method_reference is None:
        return (
            f"{trace.subject_id} records a {status_text} result; "
            "method metadata is not available."
        )
    if method_reference.version is None:
        return (
            f"{trace.subject_id} records a {status_text} result produced by "
            f"method {method_reference.method}."
        )
    return (
        f"{trace.subject_id} records a {status_text} result produced by method "
        f"{method_reference.method} version {method_reference.version}."
    )


def _map_trace_error(exc: ValueError) -> ValueError:
    mapping = {
        "TRACE_CALCULATION_NOT_FOUND": "EXPLANATION_CALCULATION_NOT_FOUND",
        "TRACE_SUBJECT_GRAPH_NODE_NOT_FOUND": "EXPLANATION_SUBJECT_GRAPH_NODE_NOT_FOUND",
        "TRACE_ENGINE_REFERENCE_NOT_FOUND": "EXPLANATION_ENGINE_REFERENCE_NOT_FOUND",
        "TRACE_PROJECT_CONTEXT_MISMATCH": "EXPLANATION_PROJECT_CONTEXT_MISMATCH",
        "TRACE_RESULT_NOT_AVAILABLE": "EXPLANATION_RESULT_NOT_AVAILABLE",
    }
    code = str(exc)
    return ValueError(mapping.get(code, code))


def explain_engineering_result(
    request: EngineeringExplanationRequest,
) -> EngineeringExplanation:
    try:
        trace = build_engineering_trace(
            EngineeringTraceRequest.model_validate(
                request.model_dump(mode="python")
            )
        )
    except ValueError as exc:
        raise _map_trace_error(exc) from exc

    return EngineeringExplanation(
        project_id=trace.project_id,
        study_id=trace.study_id,
        subject_id=trace.subject_id,
        subject_type=trace.subject_type,
        revision=trace.revision,
        statement=_statement(trace),
        input_references=trace.input_references,
        method_reference=trace.method_reference,
        engine_reference=trace.engine_reference,
        result_reference=trace.result_reference,
        evidence_references=trace.evidence_references,
        validation_references=trace.validation_references,
        dependency_references=trace.dependency_references,
        assumptions=trace.assumptions,
        check_references=trace.check_references,
        warnings=trace.warnings,
        limitations=trace.limitations,
    )



def explain_engineering_result_authorized(
    principal: Principal,
    *,
    context: EngineeringExplanationAccessContext,
    request: EngineeringExplanationRequest,
) -> EngineeringExplanation:
    authorize_enterprise_resource(
        principal,
        tenant_id=context.tenant_id,
        project_id=context.project_id,
    )
    assert_same_project(
        context.project_id,
        request.package.project_id,
    )
    assert_same_revision(
        context.revision,
        request.package.revision,
    )
    return explain_engineering_result(request)
