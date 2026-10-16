"""ANDES external-boundary payload.

ANDES is GPL-3.0. No ANDES code is copied or imported into Vida Core. This
module only exports a neutral description that an independently deployed
external service could consume after a separate legal/deployment decision.
"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import Field

from ..platform.dynamic_stability import DynamicStabilityStudyRequest
from ..platform.models import Model


class AndesExternalBoundaryPayload(Model):
    boundary: Literal["ANDES_EXTERNAL"] = "ANDES_EXTERNAL"
    source_license: Literal["GPL-3.0"] = "GPL-3.0"
    executable_in_vida_core: Literal[False] = False
    study_type: str
    network_case_id: str
    power_flow_case_id: str
    dynamic_models: list[dict[str, Any]]
    disturbances: list[dict[str, Any]]
    options: dict[str, Any]
    limitations: list[str] = Field(default_factory=list)


def build_andes_external_boundary_payload(
    request: DynamicStabilityStudyRequest,
) -> AndesExternalBoundaryPayload:
    return AndesExternalBoundaryPayload(
        study_type=request.study_type,
        network_case_id=request.network_case_id,
        power_flow_case_id=request.power_flow_case_id,
        dynamic_models=[
            model.model_dump(mode="json")
            for model in request.dynamic_models
        ],
        disturbances=[
            disturbance.model_dump(mode="json")
            for disturbance in request.disturbances
        ],
        options={
            "simulation_end_time_s": request.simulation_end_time_s,
            "nominal_frequency_hz": request.nominal_frequency_hz,
        },
        limitations=[
            "ANDES is GPL-3.0 and is not imported, vendored or executed inside Vida Core.",
            "This is an external-boundary contract only; no dynamic result is claimed.",
            "Dynamic model mapping, initialization, disturbance semantics and solver "
            "version must be validated before any external execution.",
        ],
    )


def assess_dynamic_stability_foundation(
    request: DynamicStabilityStudyRequest,
):
    blockers: list[str] = []
    if not request.dynamic_models:
        blockers.append("DYNAMIC_MODELS_NOT_SUPPLIED")
    if request.dynamic_models and not all(
        model.validated for model in request.dynamic_models
    ):
        blockers.append("UNVALIDATED_DYNAMIC_MODEL_PARAMETERS")

    from ..platform.dynamic_stability import DynamicStabilityFoundationAssessment

    return DynamicStabilityFoundationAssessment(
        study_id=request.study_id,
        study_type=request.study_type,
        dynamic_model_count=len(request.dynamic_models),
        validated_dynamic_model_count=sum(
            model.validated for model in request.dynamic_models
        ),
        disturbance_count=len(request.disturbances),
        data_sufficient_for_external_solver=not blockers,
        blockers=blockers,
        limitations=[
            "FOUNDATION_ONLY: no power-system dynamic equations are solved by Vida Core.",
            "A converged and compatible power-flow initialization is required externally.",
            "ANDES remains GPL-3.0 REFERENCE_ONLY / EXTERNAL_BOUNDARY.",
        ],
    )
