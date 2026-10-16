import pytest

from app.platform.exergy import (
    ExergyBalanceRequest,
    ExergyComponentBalanceRequest,
    ExergyComponentDestruction,
    ExergyReferenceEnvironment,
    PhysicalExergyPropertyRequest,
    PhysicalExergyRequest,
)
from app.platform.thermal import FluidPropertyInput, FluidPropertyRequest
from app.services.exergy import (
    advanced_exergy_foundation,
    calculate_physical_exergy,
    calculate_physical_exergy_from_properties,
    evaluate_component_exergy_balance,
    evaluate_exergy_balance,
)
from app.services.thermophysical import evaluate_fluid_properties


def environment():
    return ExergyReferenceEnvironment(
        ambient_temperature_k=298.15,
        ambient_pressure_pa=101325.0,
        fluid="Water",
        property_backend="CoolProp 8.0.0",
        source="ANALYTICAL DEAD STATE",
    )


def test_property_backed_physical_exergy_matches_independent_coolprop_identity():
    env = environment()
    state = evaluate_fluid_properties(
        FluidPropertyRequest(
            fluid="Water",
            input_a=FluidPropertyInput(
                key="TEMPERATURE_K",
                value=400.0,
            ),
            input_b=FluidPropertyInput(
                key="PRESSURE_PA",
                value=200000.0,
            ),
            outputs=[
                "ENTHALPY_J_PER_KG",
                "ENTROPY_J_PER_KG_K",
            ],
        )
    )
    dead = evaluate_fluid_properties(
        FluidPropertyRequest(
            fluid="Water",
            input_a=FluidPropertyInput(
                key="TEMPERATURE_K",
                value=298.15,
            ),
            input_b=FluidPropertyInput(
                key="PRESSURE_PA",
                value=101325.0,
            ),
            outputs=[
                "ENTHALPY_J_PER_KG",
                "ENTROPY_J_PER_KG_K",
            ],
        )
    )

    expected = (
        state.values["ENTHALPY_J_PER_KG"]
        - dead.values["ENTHALPY_J_PER_KG"]
        - 298.15
        * (
            state.values["ENTROPY_J_PER_KG_K"]
            - dead.values["ENTROPY_J_PER_KG_K"]
        )
    )

    result = calculate_physical_exergy_from_properties(
        PhysicalExergyPropertyRequest(
            state_id="water.400k",
            state_temperature_k=400.0,
            state_pressure_pa=200000.0,
            reference_environment=env,
            mass_flow_kg_s=2.0,
            source="TEST",
        )
    )

    assert result.specific_physical_exergy_j_per_kg == pytest.approx(
        expected,
        rel=1e-10,
        abs=1e-6,
    )
    assert result.exergy_rate_kw == pytest.approx(expected * 2 / 1000)
    assert result.ambient_temperature_k == pytest.approx(298.15)
    assert result.ambient_pressure_pa == pytest.approx(101325)
    assert result.fluid == "Water"
    assert result.property_backend == "CoolProp 8.0.0"


def test_dead_state_has_zero_physical_exergy():
    env = environment()
    result = calculate_physical_exergy_from_properties(
        PhysicalExergyPropertyRequest(
            state_id="dead",
            state_temperature_k=env.ambient_temperature_k,
            state_pressure_pa=env.ambient_pressure_pa,
            reference_environment=env,
            mass_flow_kg_s=3,
            source="TEST",
        )
    )

    assert result.specific_physical_exergy_j_per_kg == pytest.approx(
        0.0,
        abs=1e-6,
    )
    assert result.exergy_rate_kw == pytest.approx(0.0, abs=1e-9)


def test_legacy_physical_exergy_warns_when_reference_environment_is_incomplete():
    result = calculate_physical_exergy(
        PhysicalExergyRequest(
            state_id="legacy",
            enthalpy_j_per_kg=500000,
            entropy_j_per_kg_k=1500,
            reference_enthalpy_j_per_kg=100000,
            reference_entropy_j_per_kg_k=500,
            ambient_temperature_k=300,
            source="TEST",
        )
    )

    assert "REFERENCE_ENVIRONMENT_METADATA_INCOMPLETE" in result.warnings


def test_component_exergy_balance_calculates_destruction_and_efficiency():
    result = evaluate_component_exergy_balance(
        ExergyComponentBalanceRequest(
            component_id="compressor",
            fuel_exergy_kw=100,
            product_exergy_kw=60,
            loss_exergy_kw=10,
            reference_environment=environment(),
            source="TEST",
        )
    )

    assert result.exergy_destruction_kw == pytest.approx(30)
    assert result.exergy_efficiency == pytest.approx(0.6)
    assert result.reference_environment.ambient_pressure_pa == pytest.approx(
        101325
    )


def test_reported_component_destruction_is_cross_checked_not_overwritten():
    result = evaluate_component_exergy_balance(
        ExergyComponentBalanceRequest(
            component_id="component",
            fuel_exergy_kw=100,
            product_exergy_kw=60,
            loss_exergy_kw=10,
            reported_exergy_destruction_kw=25,
            absolute_balance_tolerance_kw=0.1,
            reference_environment=environment(),
            source="TEST",
        )
    )

    assert result.exergy_destruction_kw == pytest.approx(30)
    assert result.reported_balance_residual_kw == pytest.approx(5)
    assert (
        "REPORTED_COMPONENT_DESTRUCTION_DOES_NOT_CLOSE_CALCULATED_BALANCE"
        in result.warnings
    )


def test_component_balance_rejects_product_plus_loss_above_fuel():
    with pytest.raises(
        ValueError,
        match=r"product \+ loss exceeds fuel",
    ):
        ExergyComponentBalanceRequest(
            component_id="bad",
            fuel_exergy_kw=100,
            product_exergy_kw=95,
            loss_exergy_kw=10,
            reference_environment=environment(),
            source="TEST",
        )


def test_system_balance_closes_component_destructions_with_explicit_tolerance():
    result = evaluate_exergy_balance(
        ExergyBalanceRequest(
            study_id="system",
            fuel_exergy_kw=100,
            product_exergy_kw=60,
            loss_exergy_kw=10,
            component_destructions=[
                ExergyComponentDestruction(
                    component_id="c1",
                    exergy_destruction_kw=20,
                    source="TEST",
                ),
                ExergyComponentDestruction(
                    component_id="c2",
                    exergy_destruction_kw=10,
                    source="TEST",
                ),
            ],
            reference_environment=environment(),
            absolute_balance_tolerance_kw=1e-6,
            source="TEST",
        )
    )

    assert result.exergy_destruction_kw == pytest.approx(30)
    assert result.component_destruction_sum_kw == pytest.approx(30)
    assert result.component_balance_residual_kw == pytest.approx(0)
    assert result.exergy_efficiency == pytest.approx(0.6)
    assert result.absolute_balance_tolerance_kw == pytest.approx(1e-6)
    assert "REFERENCE_ENVIRONMENT_NOT_ATTACHED_TO_SYSTEM_BALANCE" not in (
        result.warnings
    )


@pytest.mark.parametrize(
    "stage",
    [
        "AVOIDABLE_UNAVOIDABLE_SCHEMA",
        "ENDOGENOUS_EXOGENOUS_SCHEMA",
        "EXERGOECONOMIC_SCHEMA",
    ],
)
def test_advanced_exergy_stages_remain_foundation_only(stage):
    result = advanced_exergy_foundation(
        study_id="advanced",
        stage=stage,
        source="METHOD READINESS TEST",
    )

    assert result.status == "FOUNDATION_ONLY"
    assert result.required_inputs
    assert any(
        "no advanced exergy" in item.lower()
        for item in result.limitations
    )
