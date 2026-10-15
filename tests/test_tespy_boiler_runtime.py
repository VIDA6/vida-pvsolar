import pytest

from app.adapters.tespy import ThermalSolverError, run_tespy_network
from app.platform.thermal import (
    ThermalComponent,
    ThermalConnection,
    ThermalNetwork,
    ThermalNetworkStudyRequest,
)


def boiler_network():
    return ThermalNetwork(
        network_id="thermal.boiler.runtime",
        components=[
            ThermalComponent(component_id="source", kind="SOURCE"),
            ThermalComponent(
                component_id="boiler",
                kind="BOILER",
                parameters={
                    "tespy_model": "SIMPLE_HEATER",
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
                to_component="boiler",
                to_port="in1",
                fluid="water",
                mass_flow_kg_s=1,
                temperature_k=330,
                pressure_bar=3,
            ),
            ThermalConnection(
                connection_id="c2",
                from_component="boiler",
                from_port="out1",
                to_component="sink",
                to_port="in1",
                fluid="water",
                temperature_k=350,
            ),
        ],
        source="TESPY BOILER GOLDEN",
    )


def test_tespy_boiler_runtime_converges_with_positive_heat_duty():
    result = run_tespy_network(
        ThermalNetworkStudyRequest(
            study_id="tespy.boiler",
            network=boiler_network(),
        )
    )

    assert result.status == "CONVERGED"
    boiler = result.component_results["boiler"]
    assert boiler["heat_duty_w"] == pytest.approx(
        83757.40807,
        rel=2e-5,
    )
    assert boiler["pressure_ratio"] == pytest.approx(0.98, rel=1e-9)
    assert result.max_component_mass_balance_residual_kg_s < 1e-10
    assert result.max_component_energy_balance_residual_w < 1e-5


def test_tespy_boiler_outlet_state_matches_runtime_case():
    result = run_tespy_network(
        ThermalNetworkStudyRequest(
            study_id="tespy.boiler.outlet",
            network=boiler_network(),
        )
    )
    outlet = next(
        item for item in result.connections if item.connection_id == "c2"
    )

    assert outlet.temperature_k == pytest.approx(350.0, rel=1e-9)
    assert outlet.pressure_bar == pytest.approx(2.94, rel=1e-9)
    assert outlet.enthalpy_kj_per_kg == pytest.approx(
        321.9938245,
        rel=2e-5,
    )


def test_boiler_requires_explicit_runtime_model():
    net = boiler_network().model_copy(
        update={
            "components": [
                ThermalComponent(component_id="source", kind="SOURCE"),
                ThermalComponent(component_id="boiler", kind="BOILER"),
                ThermalComponent(component_id="sink", kind="SINK"),
            ]
        }
    )

    with pytest.raises(
        ThermalSolverError,
        match="BOILER_MODEL_REQUIRED",
    ):
        run_tespy_network(
            ThermalNetworkStudyRequest(
                study_id="tespy.boiler.nomodel",
                network=net,
            )
        )


def test_boiler_rejects_nonpositive_declared_heat_duty():
    net = boiler_network().model_copy(
        update={
            "components": [
                ThermalComponent(component_id="source", kind="SOURCE"),
                ThermalComponent(
                    component_id="boiler",
                    kind="BOILER",
                    parameters={
                        "tespy_model": "SIMPLE_HEATER",
                        "heat_duty_w": -1000,
                    },
                ),
                ThermalComponent(component_id="sink", kind="SINK"),
            ]
        }
    )

    with pytest.raises(
        ThermalSolverError,
        match="heat_duty_w must be > 0",
    ):
        run_tespy_network(
            ThermalNetworkStudyRequest(
                study_id="tespy.boiler.badq",
                network=net,
            )
        )


def test_boiler_runtime_rejects_solved_negative_heat_duty():
    net = boiler_network()
    # Force the declared BOILER to cool instead of heat.
    c2 = net.connections[1].model_copy(update={"temperature_k": 310})
    net = net.model_copy(update={"connections": [net.connections[0], c2]})

    with pytest.raises(
        ThermalSolverError,
        match="BOILER_HEAT_DUTY_NOT_POSITIVE",
    ):
        run_tespy_network(
            ThermalNetworkStudyRequest(
                study_id="tespy.boiler.cooling",
                network=net,
            )
        )
