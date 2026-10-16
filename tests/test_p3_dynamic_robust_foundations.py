import pytest
from pydantic import ValidationError

from app.adapters.andes_boundary import (
    assess_dynamic_stability_foundation,
    build_andes_external_boundary_payload,
)
from app.platform.dynamic_stability import (
    DynamicDisturbance,
    DynamicModelReference,
    DynamicStabilityStudyRequest,
)
from app.platform.robust_optimization import (
    OptimizationScenario,
    RobustOptimizationFoundationRequest,
    UncertainParameter,
)
from app.services.robust_optimization import (
    assess_robust_optimization_foundation,
)


def _validated_model():
    return DynamicModelReference(
        asset_id="gen1",
        model_family="SYNCHRONOUS_MACHINE",
        parameter_set_id="dyn.gen1.v1",
        source="TEST FIXTURE",
        validated=True,
    )


def _disturbance():
    return DynamicDisturbance(
        disturbance_id="trip",
        disturbance_type="GENERATOR_TRIP",
        start_time_s=1.0,
        target_ids=["gen1"],
        source="TEST FIXTURE",
    )


def test_time_domain_requires_horizon_and_disturbance():
    with pytest.raises(ValidationError, match="simulation_end_time_s"):
        DynamicStabilityStudyRequest(
            study_id="dyn.bad",
            study_type="TIME_DOMAIN",
            network_case_id="network",
            power_flow_case_id="pf",
            dynamic_models=[_validated_model()],
            disturbances=[_disturbance()],
            nominal_frequency_hz=50,
            source="fixture",
        )

    with pytest.raises(ValidationError, match="at least one disturbance"):
        DynamicStabilityStudyRequest(
            study_id="dyn.bad2",
            study_type="TIME_DOMAIN",
            network_case_id="network",
            power_flow_case_id="pf",
            dynamic_models=[_validated_model()],
            simulation_end_time_s=10,
            nominal_frequency_hz=50,
            source="fixture",
        )


def test_dynamic_disturbance_clearing_cannot_precede_start():
    with pytest.raises(ValidationError, match="cannot precede"):
        DynamicDisturbance(
            disturbance_id="fault",
            disturbance_type="FAULT",
            start_time_s=1,
            clearing_time_s=0.5,
            target_ids=["bus1"],
            source="fixture",
        )


def test_andes_boundary_is_explicitly_non_executable_gpl_external():
    request = DynamicStabilityStudyRequest(
        study_id="dyn",
        study_type="TIME_DOMAIN",
        network_case_id="network",
        power_flow_case_id="pf",
        dynamic_models=[_validated_model()],
        disturbances=[_disturbance()],
        simulation_end_time_s=10,
        nominal_frequency_hz=50,
        source="TEST FIXTURE",
    )
    payload = build_andes_external_boundary_payload(request)

    assert payload.boundary == "ANDES_EXTERNAL"
    assert payload.source_license == "GPL-3.0"
    assert payload.executable_in_vida_core is False
    assert payload.study_type == "TIME_DOMAIN"
    assert payload.options["simulation_end_time_s"] == pytest.approx(10)


def test_dynamic_foundation_requires_validated_dynamic_parameters():
    request = DynamicStabilityStudyRequest(
        study_id="dyn.unvalidated",
        study_type="SMALL_SIGNAL",
        network_case_id="network",
        power_flow_case_id="pf",
        dynamic_models=[
            DynamicModelReference(
                asset_id="gen1",
                model_family="SYNCHRONOUS_MACHINE",
                parameter_set_id="dyn.gen1",
                source="fixture",
                validated=False,
            )
        ],
        nominal_frequency_hz=50,
        source="fixture",
    )
    result = assess_dynamic_stability_foundation(request)

    assert result.status == "FOUNDATION_ONLY"
    assert result.data_sufficient_for_external_solver is False
    assert "UNVALIDATED_DYNAMIC_MODEL_PARAMETERS" in result.blockers


def test_dynamic_foundation_can_be_ready_for_external_solver_without_claiming_result():
    request = DynamicStabilityStudyRequest(
        study_id="dyn.ready",
        study_type="SMALL_SIGNAL",
        network_case_id="network",
        power_flow_case_id="pf",
        dynamic_models=[_validated_model()],
        nominal_frequency_hz=50,
        source="fixture",
    )
    result = assess_dynamic_stability_foundation(request)

    assert result.data_sufficient_for_external_solver is True
    assert result.status == "FOUNDATION_ONLY"


def _uncertain_parameters():
    return [
        UncertainParameter(
            name="demand_multiplier",
            nominal=1.0,
            lower=0.9,
            upper=1.2,
            unit="pu",
            source="TEST FIXTURE",
        ),
        UncertainParameter(
            name="fuel_price",
            nominal=50,
            lower=30,
            upper=80,
            unit="USD/MWh_fuel",
            source="TEST FIXTURE",
        ),
    ]


def test_stochastic_mode_requires_explicit_probabilities_summing_to_one():
    with pytest.raises(ValidationError, match="explicit probabilities"):
        RobustOptimizationFoundationRequest(
            study_id="stoch.bad",
            mode="STOCHASTIC",
            objective_name="system_cost",
            decision_variable_ids=["build_pv_mw"],
            uncertain_parameters=_uncertain_parameters(),
            scenarios=[
                OptimizationScenario(
                    scenario_id="s1",
                    parameter_values={"demand_multiplier": 1.0},
                    source="fixture",
                )
            ],
            source="fixture",
        )

    with pytest.raises(ValidationError, match="sum to 1"):
        RobustOptimizationFoundationRequest(
            study_id="stoch.bad2",
            mode="STOCHASTIC",
            objective_name="system_cost",
            decision_variable_ids=["build_pv_mw"],
            uncertain_parameters=_uncertain_parameters(),
            scenarios=[
                OptimizationScenario(
                    scenario_id="s1",
                    parameter_values={"demand_multiplier": 1.0},
                    probability=0.7,
                    source="fixture",
                ),
                OptimizationScenario(
                    scenario_id="s2",
                    parameter_values={"demand_multiplier": 1.2},
                    probability=0.2,
                    source="fixture",
                ),
            ],
            source="fixture",
        )


def test_stochastic_foundation_accepts_explicit_probability_measure_only():
    request = RobustOptimizationFoundationRequest(
        study_id="stoch",
        mode="STOCHASTIC",
        objective_name="system_cost",
        decision_variable_ids=["build_pv_mw", "build_bess_mwh"],
        uncertain_parameters=_uncertain_parameters(),
        scenarios=[
            OptimizationScenario(
                scenario_id="base",
                parameter_values={
                    "demand_multiplier": 1.0,
                    "fuel_price": 50,
                },
                probability=0.6,
                source="fixture",
            ),
            OptimizationScenario(
                scenario_id="stress",
                parameter_values={
                    "demand_multiplier": 1.2,
                    "fuel_price": 80,
                },
                probability=0.4,
                source="fixture",
            ),
        ],
        risk_measure="EXPECTED_VALUE",
        source="fixture",
    )
    result = assess_robust_optimization_foundation(request)

    assert result.status == "FOUNDATION_ONLY"
    assert result.uncertainty_dimension == 2
    assert result.scenario_count == 2
    assert result.data_sufficient_for_future_solver is True


def test_scenario_mode_without_scenarios_is_not_ready():
    request = RobustOptimizationFoundationRequest(
        study_id="scenario.empty",
        mode="SCENARIO",
        objective_name="system_cost",
        decision_variable_ids=["build_pv_mw"],
        uncertain_parameters=_uncertain_parameters(),
        source="fixture",
    )
    result = assess_robust_optimization_foundation(request)

    assert result.data_sufficient_for_future_solver is False
    assert "SCENARIO_SET_NOT_SUPPLIED" in result.blockers


def test_scenario_cannot_inject_unknown_uncertain_parameter():
    with pytest.raises(ValidationError, match="unknown parameters"):
        RobustOptimizationFoundationRequest(
            study_id="bad.parameter",
            mode="SCENARIO",
            objective_name="system_cost",
            decision_variable_ids=["build_pv_mw"],
            uncertain_parameters=_uncertain_parameters(),
            scenarios=[
                OptimizationScenario(
                    scenario_id="s1",
                    parameter_values={"unknown": 1.0},
                    source="fixture",
                )
            ],
            source="fixture",
        )
