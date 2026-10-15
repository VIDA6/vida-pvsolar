import pytest

from app.adapters.tespy import run_tespy_network
from app.platform.thermal import (
    ThermalComponent,
    ThermalConnection,
    ThermalNetwork,
    ThermalNetworkStudyRequest,
)


def turbine_network():
    return ThermalNetwork(
        network_id="thermal.turbine.runtime",
        components=[
            ThermalComponent(component_id="source", kind="SOURCE"),
            ThermalComponent(
                component_id="turbine",
                kind="TURBINE",
                parameters={"efficiency": 0.85},
            ),
            ThermalComponent(component_id="sink", kind="SINK"),
        ],
        connections=[
            ThermalConnection(
                connection_id="c1",
                from_component="source",
                from_port="out1",
                to_component="turbine",
                to_port="in1",
                fluid="water",
                mass_flow_kg_s=1,
                pressure_bar=10,
                temperature_k=500,
            ),
            ThermalConnection(
                connection_id="c2",
                from_component="turbine",
                from_port="out1",
                to_component="sink",
                to_port="in1",
                fluid="water",
                pressure_bar=1,
            ),
        ],
        source="TESPY TURBINE GOLDEN",
    )


def test_tespy_turbine_runtime_converges_and_reports_output_power():
    result = run_tespy_network(
        ThermalNetworkStudyRequest(
            study_id="tespy.turbine",
            network=turbine_network(),
        )
    )

    assert result.status == "CONVERGED"
    assert result.converged is True
    turbine = result.component_results["turbine"]

    assert turbine["efficiency"] == pytest.approx(0.85, rel=1e-9)
    assert turbine["pressure_ratio"] == pytest.approx(0.1, rel=1e-9)

    # TESPy sign convention: turbine shaft power is negative.
    assert turbine["power_w"] == pytest.approx(
        -352977.8653,
        rel=2e-5,
    )
    assert turbine["power_output_w"] == pytest.approx(
        352977.8653,
        rel=2e-5,
    )
    assert result.max_component_mass_balance_residual_kg_s < 1e-10
    assert result.max_component_energy_balance_residual_w < 1e-5


def test_tespy_turbine_outlet_state_matches_validated_runtime_case():
    result = run_tespy_network(
        ThermalNetworkStudyRequest(
            study_id="tespy.turbine.outlet",
            network=turbine_network(),
        )
    )

    outlet = next(
        item for item in result.connections if item.connection_id == "c2"
    )
    assert outlet.pressure_bar == pytest.approx(1.0, rel=1e-8)
    assert outlet.temperature_k == pytest.approx(
        372.75593,
        rel=2e-5,
    )
    assert outlet.enthalpy_kj_per_kg == pytest.approx(
        2538.24043,
        rel=2e-5,
    )


def test_turbine_requires_explicit_isentropic_efficiency():
    net = turbine_network().model_copy(
        update={
            "components": [
                ThermalComponent(component_id="source", kind="SOURCE"),
                ThermalComponent(component_id="turbine", kind="TURBINE"),
                ThermalComponent(component_id="sink", kind="SINK"),
            ]
        }
    )

    with pytest.raises(
        ValueError,
        match="MISSING_COMPONENT_PARAMETER",
    ):
        run_tespy_network(
            ThermalNetworkStudyRequest(
                study_id="tespy.turbine.noeta",
                network=net,
            )
        )


def test_turbine_pressure_ratio_must_not_exceed_one():
    net = turbine_network().model_copy(
        update={
            "components": [
                ThermalComponent(component_id="source", kind="SOURCE"),
                ThermalComponent(
                    component_id="turbine",
                    kind="TURBINE",
                    parameters={
                        "efficiency": 0.85,
                        "pressure_ratio": 1.2,
                    },
                ),
                ThermalComponent(component_id="sink", kind="SINK"),
            ]
        }
    )

    with pytest.raises(
        ValueError,
        match="pressure_ratio must be <= 1",
    ):
        run_tespy_network(
            ThermalNetworkStudyRequest(
                study_id="tespy.turbine.badpr",
                network=net,
            )
        )
