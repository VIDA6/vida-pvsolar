import pytest

from app.adapters.tespy import (
    ThermalSolverError,
    run_tespy_network,
    tespy_dependency_available,
)
from app.platform.thermal import (
    FluidPropertyInput,
    FluidPropertyRequest,
    ThermalComponent,
    ThermalConnection,
    ThermalNetwork,
    ThermalNetworkStudyRequest,
)
from app.services.thermophysical import evaluate_fluid_properties


pytestmark = pytest.mark.skipif(
    not tespy_dependency_available(),
    reason="TESPy runtime dependency unavailable",
)


def pump_network():
    return ThermalNetwork(
        network_id="thermal.pump",
        components=[
            ThermalComponent(component_id="source", kind="SOURCE"),
            ThermalComponent(
                component_id="pump",
                kind="PUMP",
                parameters={"efficiency": 0.8},
            ),
            ThermalComponent(component_id="sink", kind="SINK"),
        ],
        connections=[
            ThermalConnection(
                connection_id="c1",
                from_component="source",
                from_port="out1",
                to_component="pump",
                to_port="in1",
                fluid="water",
                mass_flow_kg_s=2,
                temperature_k=300,
                pressure_bar=1,
            ),
            ThermalConnection(
                connection_id="c2",
                from_component="pump",
                from_port="out1",
                to_component="sink",
                to_port="in1",
                fluid="water",
                pressure_bar=3,
            ),
        ],
        source="TESPY PUMP GOLDEN",
    )


def compressor_network():
    return ThermalNetwork(
        network_id="thermal.compressor",
        components=[
            ThermalComponent(component_id="source", kind="SOURCE"),
            ThermalComponent(
                component_id="compressor",
                kind="COMPRESSOR",
                parameters={
                    "efficiency": 0.82,
                    "pressure_ratio": 3.0,
                },
            ),
            ThermalComponent(component_id="sink", kind="SINK"),
        ],
        connections=[
            ThermalConnection(
                connection_id="c1",
                from_component="source",
                from_port="out1",
                to_component="compressor",
                to_port="in1",
                fluid="air",
                mass_flow_kg_s=1,
                temperature_k=300,
                pressure_bar=1,
            ),
            ThermalConnection(
                connection_id="c2",
                from_component="compressor",
                from_port="out1",
                to_component="sink",
                to_port="in1",
                fluid="air",
            ),
        ],
        source="TESPY COMPRESSOR GOLDEN",
    )


def heat_exchanger_network():
    return ThermalNetwork(
        network_id="thermal.simple_hx",
        components=[
            ThermalComponent(component_id="source", kind="SOURCE"),
            ThermalComponent(
                component_id="hx",
                kind="HEAT_EXCHANGER",
                parameters={
                    "tespy_model": "SIMPLE_SINGLE_STREAM",
                    "pressure_ratio": 0.98,
                },
            ),
            ThermalComponent(component_id="sink", kind="SINK"),
        ],
        connections=[
            ThermalConnection(
                connection_id="c1",
                from_component="source",
                from_port="out1",
                to_component="hx",
                to_port="in1",
                fluid="water",
                mass_flow_kg_s=1,
                temperature_k=350,
                pressure_bar=3,
            ),
            ThermalConnection(
                connection_id="c2",
                from_component="hx",
                from_port="out1",
                to_component="sink",
                to_port="in1",
                fluid="water",
                temperature_k=330,
            ),
        ],
        source="TESPY SIMPLE HX GOLDEN",
    )


def test_tespy_pump_runtime_converges_and_closes_component_balances():
    result = run_tespy_network(
        ThermalNetworkStudyRequest(
            study_id="tespy.pump",
            network=pump_network(),
        )
    )

    assert result.status == "CONVERGED"
    assert result.converged is True
    assert result.solver == "TESPy"
    assert result.solver_version == "0.11.2"
    assert result.max_component_mass_balance_residual_kg_s < 1e-10
    assert result.max_component_energy_balance_residual_w < 1e-6

    pump = result.component_results["pump"]
    assert pump["efficiency"] == pytest.approx(0.8, rel=1e-9)
    assert pump["pressure_ratio"] == pytest.approx(3.0, rel=1e-9)
    assert pump["power_w"] == pytest.approx(501.70545, rel=2e-5)


def test_tespy_pump_output_matches_direct_coolprop_property_cross_check():
    result = run_tespy_network(
        ThermalNetworkStudyRequest(
            study_id="tespy.pump.coolprop",
            network=pump_network(),
        )
    )
    outlet = next(x for x in result.connections if x.connection_id == "c2")

    props = evaluate_fluid_properties(
        FluidPropertyRequest(
            fluid="Water",
            input_a=FluidPropertyInput(
                key="TEMPERATURE_K",
                value=outlet.temperature_k,
            ),
            input_b=FluidPropertyInput(
                key="PRESSURE_PA",
                value=outlet.pressure_bar * 1e5,
            ),
            outputs=["ENTHALPY_J_PER_KG"],
        )
    )

    assert outlet.enthalpy_kj_per_kg * 1000 == pytest.approx(
        props.values["ENTHALPY_J_PER_KG"],
        rel=2e-6,
    )


def test_tespy_compressor_runtime_reports_power_efficiency_and_outlet_state():
    result = run_tespy_network(
        ThermalNetworkStudyRequest(
            study_id="tespy.compressor",
            network=compressor_network(),
        )
    )

    assert result.converged is True
    comp = result.component_results["compressor"]
    assert comp["efficiency"] == pytest.approx(0.82, rel=1e-9)
    assert comp["pressure_ratio"] == pytest.approx(3.0, rel=1e-9)
    assert comp["power_w"] == pytest.approx(135511.89, rel=2e-5)

    outlet = next(x for x in result.connections if x.connection_id == "c2")
    assert outlet.pressure_bar == pytest.approx(3.0, rel=1e-8)
    assert outlet.temperature_k == pytest.approx(434.17614, rel=2e-5)
    assert result.max_component_energy_balance_residual_w < 1e-6


def test_tespy_simple_heat_exchanger_runtime_reports_heat_duty_and_pressure_ratio():
    result = run_tespy_network(
        ThermalNetworkStudyRequest(
            study_id="tespy.hx",
            network=heat_exchanger_network(),
        )
    )

    assert result.converged is True
    hx = result.component_results["hx"]
    assert hx["pressure_ratio"] == pytest.approx(0.98, rel=1e-9)
    assert hx["heat_duty_w"] == pytest.approx(-83767.306, rel=2e-5)
    assert result.max_component_mass_balance_residual_kg_s < 1e-10
    assert result.max_component_energy_balance_residual_w < 1e-6


def test_unsupported_component_kind_remains_non_executable():
    net = ThermalNetwork(
        network_id="thermal.heatpump",
        components=[
            ThermalComponent(component_id="source", kind="SOURCE"),
            ThermalComponent(component_id="heatpump", kind="HEAT_PUMP"),
            ThermalComponent(component_id="sink", kind="SINK"),
        ],
        connections=[
            ThermalConnection(
                connection_id="c1",
                from_component="source",
                from_port="out1",
                to_component="heatpump",
                to_port="in1",
                fluid="water",
                mass_flow_kg_s=1,
                pressure_bar=3,
                temperature_k=330,
            ),
            ThermalConnection(
                connection_id="c2",
                from_component="heatpump",
                from_port="out1",
                to_component="sink",
                to_port="in1",
                fluid="water",
            ),
        ],
        source="UNSUPPORTED TEST",
    )

    result = run_tespy_network(
        ThermalNetworkStudyRequest(study_id="tespy.heatpump", network=net)
    )
    assert result.status == "UNSUPPORTED_COMPONENT"
    assert result.converged is False
    assert result.connections == []


def test_offdesign_mode_remains_explicitly_not_validated():
    result = run_tespy_network(
        ThermalNetworkStudyRequest(
            study_id="tespy.offdesign",
            network=pump_network(),
            mode="OFFDESIGN",
        )
    )
    assert result.status == "MODE_NOT_VALIDATED"
    assert result.converged is False


def test_pump_requires_explicit_efficiency():
    net = pump_network().model_copy(
        update={
            "components": [
                ThermalComponent(component_id="source", kind="SOURCE"),
                ThermalComponent(component_id="pump", kind="PUMP"),
                ThermalComponent(component_id="sink", kind="SINK"),
            ]
        }
    )
    with pytest.raises(
        ThermalSolverError,
        match="MISSING_COMPONENT_PARAMETER",
    ):
        run_tespy_network(
            ThermalNetworkStudyRequest(study_id="tespy.noeta", network=net)
        )


def test_heat_exchanger_requires_explicit_single_stream_runtime_model():
    net = heat_exchanger_network().model_copy(
        update={
            "components": [
                ThermalComponent(component_id="source", kind="SOURCE"),
                ThermalComponent(
                    component_id="hx",
                    kind="HEAT_EXCHANGER",
                    parameters={"pressure_ratio": 0.98},
                ),
                ThermalComponent(component_id="sink", kind="SINK"),
            ]
        }
    )
    with pytest.raises(
        ThermalSolverError,
        match="HEAT_EXCHANGER_MODEL_REQUIRED",
    ):
        run_tespy_network(
            ThermalNetworkStudyRequest(study_id="tespy.hx.nomodel", network=net)
        )


def test_overdetermined_connection_state_is_rejected_before_solver():
    net = pump_network()
    c1 = net.connections[0].model_copy(
        update={"enthalpy_kj_per_kg": 100.0}
    )
    net = net.model_copy(update={"connections": [c1, net.connections[1]]})

    with pytest.raises(
        ThermalSolverError,
        match="OVERDETERMINED_CONNECTION_STATE",
    ):
        run_tespy_network(
            ThermalNetworkStudyRequest(
                study_id="tespy.overdetermined",
                network=net,
            )
        )
