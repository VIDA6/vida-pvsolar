import pytest
from pydantic import ValidationError

from app.adapters.tespy import run_tespy_network
from app.adapters.tespy_vapor_cycle import run_tespy_vapor_compression_cycle
from app.platform.thermal import (
    ThermalComponent,
    ThermalConnection,
    ThermalNetwork,
    ThermalNetworkStudyRequest,
    VaporCompressionCycleRequest,
)


def cycle(mass_flow=1.0):
    return VaporCompressionCycleRequest(
        study_id="vcc.r134a",
        working_fluid="R134a",
        mass_flow_kg_s=mass_flow,
        evaporating_pressure_bar=3.0,
        condensing_pressure_bar=10.0,
        compressor_isentropic_efficiency=0.8,
        condenser_pressure_ratio=0.98,
        evaporator_pressure_ratio=0.98,
        source="TESPY ANALYTICAL SCREENING CASE",
    )


def test_vapor_compression_cycle_reproduces_validated_tespy_case():
    result = run_tespy_vapor_compression_cycle(cycle())

    assert result.solver == "TESPy"
    assert result.solver_version == "0.11.2"
    assert result.compressor_power_w == pytest.approx(
        31812.12749,
        rel=2e-6,
    )
    assert result.condenser_heat_rejection_w == pytest.approx(
        175311.42127,
        rel=2e-6,
    )
    assert result.evaporator_heat_absorption_w == pytest.approx(
        143499.29378,
        rel=2e-6,
    )
    assert result.heating_cop == pytest.approx(5.51083612, rel=2e-6)
    assert result.cooling_cop == pytest.approx(4.51083612, rel=2e-6)
    assert result.energy_balance_residual_w == pytest.approx(0, abs=1e-6)
    assert result.heating_cop == pytest.approx(
        result.cooling_cop + 1.0,
        rel=1e-10,
    )


def test_cycle_states_preserve_saturated_evaporator_and_condenser_boundaries():
    result = run_tespy_vapor_compression_cycle(cycle())
    states = {state.state_id: state for state in result.states}

    assert states["1_evaporator_outlet"].pressure_bar == pytest.approx(3)
    assert states["1_evaporator_outlet"].quality == pytest.approx(1)
    assert states["3_condenser_outlet"].pressure_bar == pytest.approx(10)
    assert states["3_condenser_outlet"].quality == pytest.approx(0)
    assert states["4_valve_outlet"].enthalpy_kj_per_kg == pytest.approx(
        states["3_condenser_outlet"].enthalpy_kj_per_kg,
        rel=1e-10,
    )


def test_mass_flow_scales_power_and_heat_but_not_cop():
    base = run_tespy_vapor_compression_cycle(cycle(1.0))
    double = run_tespy_vapor_compression_cycle(cycle(2.0))

    assert double.compressor_power_w == pytest.approx(
        2 * base.compressor_power_w,
        rel=1e-8,
    )
    assert double.condenser_heat_rejection_w == pytest.approx(
        2 * base.condenser_heat_rejection_w,
        rel=1e-8,
    )
    assert double.evaporator_heat_absorption_w == pytest.approx(
        2 * base.evaporator_heat_absorption_w,
        rel=1e-8,
    )
    assert double.heating_cop == pytest.approx(base.heating_cop, rel=1e-10)
    assert double.cooling_cop == pytest.approx(base.cooling_cop, rel=1e-10)


def test_cycle_requires_condensing_pressure_above_evaporating_pressure():
    with pytest.raises(
        ValidationError,
        match="condensing pressure > evaporating pressure",
    ):
        VaporCompressionCycleRequest(
            study_id="bad",
            working_fluid="R134a",
            mass_flow_kg_s=1,
            evaporating_pressure_bar=10,
            condensing_pressure_bar=3,
            compressor_isentropic_efficiency=0.8,
            source="TEST",
        )


def test_cycle_efficiency_and_pressure_ratios_are_bounded():
    with pytest.raises(ValidationError):
        VaporCompressionCycleRequest(
            study_id="bad.eta",
            working_fluid="R134a",
            mass_flow_kg_s=1,
            evaporating_pressure_bar=3,
            condensing_pressure_bar=10,
            compressor_isentropic_efficiency=1.1,
            source="TEST",
        )

    with pytest.raises(ValidationError):
        VaporCompressionCycleRequest(
            study_id="bad.pr",
            working_fluid="R134a",
            mass_flow_kg_s=1,
            evaporating_pressure_bar=3,
            condensing_pressure_bar=10,
            compressor_isentropic_efficiency=0.8,
            condenser_pressure_ratio=1.1,
            source="TEST",
        )


def test_generic_heat_pump_component_remains_fail_closed():
    net = ThermalNetwork(
        network_id="generic.hp",
        components=[
            ThermalComponent(component_id="source", kind="SOURCE"),
            ThermalComponent(component_id="hp", kind="HEAT_PUMP"),
            ThermalComponent(component_id="sink", kind="SINK"),
        ],
        connections=[
            ThermalConnection(
                connection_id="c1",
                from_component="source",
                from_port="out1",
                to_component="hp",
                to_port="in1",
                fluid="water",
                mass_flow_kg_s=1,
                temperature_k=300,
                pressure_bar=1,
            ),
            ThermalConnection(
                connection_id="c2",
                from_component="hp",
                from_port="out1",
                to_component="sink",
                to_port="in1",
                fluid="water",
            ),
        ],
        source="TEST",
    )
    result = run_tespy_network(
        ThermalNetworkStudyRequest(
            study_id="generic.hp",
            network=net,
        )
    )
    assert result.status == "UNSUPPORTED_COMPONENT"
    assert result.converged is False
