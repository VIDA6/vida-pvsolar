from __future__ import annotations

import pytest

from app.platform.engineering_explanation import EngineeringExplanationRequest
from app.platform.package import EngineeringPackage
from app.services.engineering_explanation import explain_engineering_result
from app.services.engineering_pipeline import run_engineering_pipeline
from app.platform.engineering_pipeline import UnifiedEngineeringPipelineRequest

from test_enterprise_wave1_pv_bess_golden import (
    PROJECT_ID,
    STUDY_ID,
    _design,
)


@pytest.fixture(scope="module")
def enterprise():
    design = _design()
    pipeline = run_engineering_pipeline(
        UnifiedEngineeringPipelineRequest(
            study_id=STUDY_ID,
            project_id=PROJECT_ID,
            site_reference="site.enterprise.pv-bess",
            design=design,
        )
    )
    assert pipeline.engineering_package is not None
    package = EngineeringPackage.model_validate(pipeline.engineering_package)
    return design, pipeline, package


def _by_domain(package: EngineeringPackage, domain: str) -> dict:
    rows = [item for item in package.calculation_register if item["domain"] == domain]
    assert len(rows) == 1
    return rows[0]


def _explain(package, manifest, calculation):
    return explain_engineering_result(
        EngineeringExplanationRequest(
            package=package,
            calculation_id=calculation["calculation_id"],
            study_manifest=manifest,
        )
    )


def test_enterprise_inverter_explanation_uses_real_electrical_checks_and_engine(enterprise):
    _design_obj, pipeline, package = enterprise
    calculation = _by_domain(package, "electrical")

    explanation = _explain(package, pipeline.study_manifest, calculation)

    assert explanation.engine_reference is not None
    assert explanation.engine_reference.engine_id == "vida.electrical"
    assert explanation.method_reference is not None
    assert explanation.check_references
    assert any(item.category == "inverter_ac_nominal_power" for item in explanation.check_references)
    assert any(item.category == "dc_ac_ratio" for item in explanation.check_references)
    assert explanation.confidence_basis == "STRUCTURED_PROVENANCE_ONLY"


def test_enterprise_energy_explanation_uses_real_yield_calculation(enterprise):
    _design_obj, pipeline, package = enterprise
    calculation = _by_domain(package, "yield")

    explanation = _explain(package, pipeline.study_manifest, calculation)

    assert explanation.engine_reference is not None
    assert explanation.engine_reference.engine_id == "vida.yield"
    assert explanation.result_reference.result_hash
    assert explanation.result_reference.status in {"PASS", "WARNING", "NOT_CHECKED"}
    assert explanation.method_reference is not None


def test_enterprise_financial_explanation_uses_real_finance_calculation(enterprise):
    _design_obj, pipeline, package = enterprise
    calculation = _by_domain(package, "finance")

    explanation = _explain(package, pipeline.study_manifest, calculation)

    assert explanation.engine_reference is not None
    assert explanation.engine_reference.engine_id == "vida.finance"
    assert explanation.result_reference.result_hash
    assert explanation.method_reference is not None
    assert all(item.status == "ASSUMED" for item in explanation.assumptions)


def test_enterprise_bess_behavior_explanation_is_simulation_not_fake_sizing(enterprise):
    design, pipeline, package = enterprise
    calculation = _by_domain(package, "simulation")

    explanation = _explain(package, pipeline.study_manifest, calculation)

    assert design.simulation is not None
    assert design.simulation.battery is not None
    assert explanation.engine_reference is not None
    assert explanation.engine_reference.engine_id == "vida.simulation"
    assert explanation.subject_type == "SIMULATION"
    assert "sizing" not in explanation.statement.lower()


def test_enterprise_pv_sizing_explanation_fails_closed_without_canonical_calculation(enterprise):
    _design_obj, pipeline, package = enterprise

    with pytest.raises(ValueError, match="EXPLANATION_CALCULATION_NOT_FOUND"):
        explain_engineering_result(
            EngineeringExplanationRequest(
                package=package,
                calculation_id="pv-sizing",
                study_manifest=pipeline.study_manifest,
            )
        )


def test_enterprise_cable_selection_explanation_fails_closed_without_cable_design(enterprise):
    _design_obj, pipeline, package = enterprise

    assert not any(component.kind == "CABLE" for component in package.topology.components)

    with pytest.raises(ValueError, match="EXPLANATION_CALCULATION_NOT_FOUND"):
        explain_engineering_result(
            EngineeringExplanationRequest(
                package=package,
                calculation_id="cable-selection",
                study_manifest=pipeline.study_manifest,
            )
        )
