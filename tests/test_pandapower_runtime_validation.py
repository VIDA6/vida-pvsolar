import pytest

from app.adapters.pandapower import (
    GridSolverError,
    run_pandapower_power_flow,
)
from app.platform.grid import (
    GridBus,
    GridExternalGrid,
    GridGenerator,
    GridLine,
    GridLoad,
    GridNetwork,
    GridStorage,
    GridTransformer2W,
    PowerFlowRequest,
)


def line_network(method="AC_NR"):
    network = GridNetwork(
        network_id="grid.runtime.line",
        frequency_hz=50,
        buses=[
            GridBus(bus_id="b0", nominal_voltage_kv=20),
            GridBus(bus_id="b1", nominal_voltage_kv=20),
        ],
        lines=[
            GridLine(
                line_id="l1",
                from_bus="b0",
                to_bus="b1",
                length_km=1,
                r_ohm_per_km=0.4,
                x_ohm_per_km=0.08,
                c_nf_per_km=210,
                max_current_ka=0.4,
            )
        ],
        loads=[
            GridLoad(
                load_id="load",
                bus_id="b1",
                p_mw=0.1,
                q_mvar=0.02,
            )
        ],
        generators=[
            GridGenerator(
                generator_id="pv",
                bus_id="b1",
                kind="STATIC_GENERATOR",
                p_mw=0.03,
                q_mvar=0,
            )
        ],
        storage=[
            GridStorage(
                storage_id="battery",
                bus_id="b1",
                p_mw=0.01,
                energy_capacity_mwh=0.1,
                soc_fraction=0.5,
            )
        ],
        external_grids=[
            GridExternalGrid(
                external_grid_id="slack",
                bus_id="b0",
                voltage_pu=1.0,
            )
        ],
        source="ANALYTICAL TEST FIXTURE",
    )
    return PowerFlowRequest(
        study_id=f"pf.{method.lower()}",
        network=network,
        method=method,
    )


def test_ac_runtime_converges_and_normalizes_balances_losses_and_limits():
    result = run_pandapower_power_flow(line_network())

    assert result.status == "CONVERGED"
    assert result.converged is True
    assert result.solver == "pandapower"
    assert result.solver_version == "3.5.5"
    assert result.iterations is not None
    assert len(result.buses) == 2
    assert len(result.branches) == 1
    assert all(bus.within_voltage_limits for bus in result.buses)
    assert result.branches[0].within_loading_limit is True
    assert result.total_active_loss_mw is not None
    assert result.total_active_loss_mw > 0
    assert abs(result.active_power_balance_residual_mw) < 1e-9
    assert abs(result.reactive_power_balance_residual_mvar) < 1e-9
    assert result.source == "ANALYTICAL TEST FIXTURE"


def test_storage_positive_power_uses_charging_consumption_convention():
    result = run_pandapower_power_flow(line_network())
    # Load 0.10 MW - PV 0.03 MW + storage charge 0.01 MW = 0.08 MW
    # plus small line losses supplied by the external grid.
    b0 = next(bus for bus in result.buses if bus.bus_id == "b0")
    assert b0.p_mw == pytest.approx(
        -(0.08 + result.total_active_loss_mw),
        abs=1e-9,
    )


def test_transformer_runtime_converges_and_reports_transformer_loading():
    network = GridNetwork(
        network_id="grid.runtime.trafo",
        buses=[
            GridBus(bus_id="hv", nominal_voltage_kv=20),
            GridBus(bus_id="lv", nominal_voltage_kv=0.4),
        ],
        transformers=[
            GridTransformer2W(
                transformer_id="t1",
                hv_bus="hv",
                lv_bus="lv",
                rated_power_mva=0.4,
                hv_voltage_kv=20,
                lv_voltage_kv=0.4,
                short_circuit_voltage_percent=6,
                copper_loss_voltage_percent=1.2,
                iron_loss_kw=0.8,
                no_load_current_percent=0.25,
                phase_shift_degree=0,
            )
        ],
        loads=[
            GridLoad(
                load_id="load",
                bus_id="lv",
                p_mw=0.05,
                q_mvar=0.01,
            )
        ],
        external_grids=[
            GridExternalGrid(
                external_grid_id="slack",
                bus_id="hv",
            )
        ],
        source="ANALYTICAL TRANSFORMER FIXTURE",
    )
    result = run_pandapower_power_flow(
        PowerFlowRequest(study_id="pf.trafo", network=network)
    )

    assert result.converged is True
    branch = result.branches[0]
    assert branch.element_type == "TRANSFORMER"
    assert branch.loading_percent is not None
    assert 0 < branch.loading_percent < 100
    assert branch.active_loss_mw is not None
    assert branch.active_loss_mw > 0
    assert abs(result.active_power_balance_residual_mw) < 1e-9


def test_dc_runtime_is_supported_without_inventing_reactive_outputs():
    result = run_pandapower_power_flow(line_network(method="DC"))

    assert result.converged is True
    assert result.status == "CONVERGED"
    assert abs(result.active_power_balance_residual_mw) < 1e-9
    assert result.branches[0].element_type == "LINE"


def test_line_cannot_cross_nominal_voltage_levels_without_transformer():
    network = GridNetwork(
        network_id="grid.invalid.voltage",
        buses=[
            GridBus(bus_id="hv", nominal_voltage_kv=20),
            GridBus(bus_id="lv", nominal_voltage_kv=0.4),
        ],
        lines=[
            GridLine(
                line_id="bad",
                from_bus="hv",
                to_bus="lv",
                length_km=1,
                r_ohm_per_km=0.1,
                x_ohm_per_km=0.1,
                max_current_ka=0.4,
            )
        ],
        external_grids=[
            GridExternalGrid(external_grid_id="slack", bus_id="hv")
        ],
        source="INVALID TEST FIXTURE",
    )

    with pytest.raises(
        GridSolverError,
        match="INVALID_LINE_VOLTAGE_LEVEL",
    ):
        run_pandapower_power_flow(
            PowerFlowRequest(study_id="pf.invalid", network=network)
        )


def test_unsupplied_island_is_not_reported_as_converged():
    network = GridNetwork(
        network_id="grid.island",
        buses=[
            GridBus(bus_id="supplied", nominal_voltage_kv=20),
            GridBus(bus_id="island", nominal_voltage_kv=20),
        ],
        loads=[
            GridLoad(
                load_id="island_load",
                bus_id="island",
                p_mw=0.1,
            )
        ],
        external_grids=[
            GridExternalGrid(
                external_grid_id="slack",
                bus_id="supplied",
            )
        ],
        source="ISLAND TEST FIXTURE",
    )
    result = run_pandapower_power_flow(
        PowerFlowRequest(study_id="pf.island", network=network)
    )

    assert result.converged is False
    assert result.status == "INVALID_TOPOLOGY"
    assert result.buses == []
    assert result.branches == []
    assert any(w.startswith("UNSUPPLIED_BUSES:") for w in result.warnings)


def test_pv_bus_generator_requires_explicit_voltage_setpoint():
    request = line_network()
    network = request.network.model_copy(
        update={
            "generators": [
                GridGenerator(
                    generator_id="g1",
                    bus_id="b1",
                    kind="GENERATOR",
                    p_mw=0.03,
                    voltage_setpoint_pu=None,
                )
            ],
            "storage": [],
        }
    )

    with pytest.raises(
        GridSolverError,
        match="GENERATOR_VOLTAGE_SETPOINT_REQUIRED",
    ):
        run_pandapower_power_flow(
            PowerFlowRequest(study_id="pf.gen", network=network)
        )
