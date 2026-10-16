import pytest

from app.adapters.pandapipes import (
    GasSolverError,
    pandapipes_dependency_available,
    run_pandapipes_pipeflow,
)
from app.platform.gas import (
    GasCompressor,
    GasExternalGrid,
    GasJunction,
    GasNetwork,
    GasNetworkStudyRequest,
    GasPipe,
    GasSink,
    GasSource,
)


pytestmark = pytest.mark.skipif(
    not pandapipes_dependency_available(),
    reason="isolated pandapipes runtime unavailable",
)


def simple_network():
    return GasNetwork(
        network_id="gas.runtime.simple",
        fluid="methane",
        junctions=[
            GasJunction(
                junction_id="j0",
                nominal_pressure_bar=30,
                temperature_k=288.15,
            ),
            GasJunction(
                junction_id="j1",
                nominal_pressure_bar=30,
                temperature_k=288.15,
            ),
        ],
        pipes=[
            GasPipe(
                pipe_id="p1",
                from_junction="j0",
                to_junction="j1",
                length_km=10,
                inner_diameter_mm=300,
                roughness_mm=0.05,
            )
        ],
        sinks=[
            GasSink(
                sink_id="sink",
                junction_id="j1",
                mass_flow_kg_s=4,
            )
        ],
        external_grids=[
            GasExternalGrid(
                external_grid_id="eg",
                junction_id="j0",
                pressure_bar=30,
                temperature_k=288.15,
            )
        ],
        source="ANALYTICAL METHANE FIXTURE",
    )


def test_isolated_pandapipes_runtime_converges_with_expected_pressure_drop():
    result = run_pandapipes_pipeflow(
        GasNetworkStudyRequest(
            study_id="gas.simple",
            network=simple_network(),
        )
    )

    assert result.status == "CONVERGED"
    assert result.converged is True
    assert result.solver == "pandapipes"
    assert result.solver_version == "0.15.0"
    assert result.requested_sink_mass_flow_kg_s == pytest.approx(4)
    assert result.solved_sink_mass_flow_kg_s == pytest.approx(4)
    assert result.external_grid_supply_mass_flow_kg_s == pytest.approx(4)
    assert result.mass_balance_residual_kg_s == pytest.approx(0, abs=1e-10)

    j0 = next(x for x in result.junctions if x.junction_id == "j0")
    j1 = next(x for x in result.junctions if x.junction_id == "j1")
    assert j0.pressure_bar == pytest.approx(30.0, rel=1e-8)
    assert j1.pressure_bar == pytest.approx(29.677044, rel=2e-6)

    pipe = result.pipes[0]
    assert pipe.mass_flow_kg_s == pytest.approx(4.0, rel=1e-8)
    assert pipe.pressure_drop_bar == pytest.approx(0.322956, rel=2e-6)
    assert pipe.velocity_m_s is not None
    assert pipe.velocity_m_s > 0


def test_explicit_source_and_external_grid_supply_close_mass_balance():
    net = simple_network().model_copy(
        update={
            "pipes": [
                GasPipe(
                    pipe_id="p1",
                    from_junction="j0",
                    to_junction="j1",
                    length_km=1,
                    inner_diameter_mm=300,
                    roughness_mm=0.05,
                )
            ],
            "sources": [
                GasSource(
                    source_id="source",
                    junction_id="j0",
                    mass_flow_kg_s=1,
                )
            ],
        }
    )
    result = run_pandapipes_pipeflow(
        GasNetworkStudyRequest(study_id="gas.source", network=net)
    )

    assert result.converged is True
    assert result.explicit_source_mass_flow_kg_s == pytest.approx(1)
    assert result.external_grid_supply_mass_flow_kg_s == pytest.approx(3)
    assert result.solved_sink_mass_flow_kg_s == pytest.approx(4)
    assert result.mass_balance_residual_kg_s == pytest.approx(0, abs=1e-10)


def test_compressor_runtime_reports_pressure_gain_and_power():
    net = GasNetwork(
        network_id="gas.runtime.compressor",
        fluid="methane",
        junctions=[
            GasJunction(
                junction_id="j0",
                nominal_pressure_bar=30,
                temperature_k=288.15,
            ),
            GasJunction(
                junction_id="j1",
                nominal_pressure_bar=36,
                temperature_k=288.15,
            ),
            GasJunction(
                junction_id="j2",
                nominal_pressure_bar=36,
                temperature_k=288.15,
            ),
        ],
        pipes=[
            GasPipe(
                pipe_id="p1",
                from_junction="j1",
                to_junction="j2",
                length_km=5,
                inner_diameter_mm=300,
                roughness_mm=0.05,
            )
        ],
        compressors=[
            GasCompressor(
                compressor_id="c1",
                from_junction="j0",
                to_junction="j1",
                pressure_ratio=1.2,
            )
        ],
        sinks=[
            GasSink(
                sink_id="sink",
                junction_id="j2",
                mass_flow_kg_s=2,
            )
        ],
        external_grids=[
            GasExternalGrid(
                external_grid_id="eg",
                junction_id="j0",
                pressure_bar=30,
                temperature_k=288.15,
            )
        ],
        source="COMPRESSOR TEST FIXTURE",
    )

    result = run_pandapipes_pipeflow(
        GasNetworkStudyRequest(study_id="gas.comp", network=net)
    )

    assert result.converged is True
    assert len(result.compressors) == 1
    comp = result.compressors[0]
    assert comp.mass_flow_kg_s == pytest.approx(2, rel=1e-8)
    assert comp.p_from_bar == pytest.approx(30, rel=1e-8)
    assert comp.p_to_bar > comp.p_from_bar
    assert comp.delta_p_bar > 6
    assert comp.power_mw is not None
    assert comp.power_mw > 0


def test_disconnected_sink_is_invalid_topology_not_false_success():
    net = GasNetwork(
        network_id="gas.runtime.island",
        fluid="methane",
        junctions=[
            GasJunction(
                junction_id="j0",
                nominal_pressure_bar=30,
                temperature_k=288.15,
            ),
            GasJunction(
                junction_id="j1",
                nominal_pressure_bar=30,
                temperature_k=288.15,
            ),
        ],
        sinks=[
            GasSink(
                sink_id="sink",
                junction_id="j1",
                mass_flow_kg_s=1,
            )
        ],
        external_grids=[
            GasExternalGrid(
                external_grid_id="eg",
                junction_id="j0",
                pressure_bar=30,
                temperature_k=288.15,
            )
        ],
        source="ISLAND FIXTURE",
    )

    result = run_pandapipes_pipeflow(
        GasNetworkStudyRequest(study_id="gas.island", network=net)
    )

    assert result.status == "INVALID_TOPOLOGY"
    assert result.converged is False
    assert result.junctions == []
    assert any(w.startswith("UNSUPPLIED_GAS_ELEMENTS:") for w in result.warnings)


def test_unsupported_fluid_fails_closed():
    net = simple_network().model_copy(update={"fluid": "made_up_gas"})
    with pytest.raises(GasSolverError, match="OUT_OF_DOMAIN"):
        run_pandapipes_pipeflow(
            GasNetworkStudyRequest(study_id="gas.badfluid", network=net)
        )


def test_bidirectional_mode_remains_explicitly_not_validated():
    result = run_pandapipes_pipeflow(
        GasNetworkStudyRequest(
            study_id="gas.bidirectional",
            network=simple_network(),
            mode="BIDIRECTIONAL",
        )
    )

    assert result.status == "MODE_NOT_VALIDATED"
    assert result.converged is False


def test_converged_operating_point_does_not_claim_maximum_deliverability():
    result = run_pandapipes_pipeflow(
        GasNetworkStudyRequest(
            study_id="gas.limit",
            network=simple_network(),
        )
    )

    joined = " ".join(result.limitations).lower()
    assert "does not establish maximum network deliverability" in joined
    assert "not a computed maximum deliverability limit" in joined
