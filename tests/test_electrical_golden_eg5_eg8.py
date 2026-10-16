from __future__ import annotations

import pandapower as pp
import pytest

from app.adapters.pandapower import (
    build_pandapower_payload,
    run_pandapower_power_flow,
)
from app.platform.electrical_analysis import ProtectionBoundaryRequest
from app.platform.grid import (
    GridBus,
    GridExternalGrid,
    GridGenerator,
    GridLine,
    GridLoad,
    GridNetwork,
    GridStorage,
    PowerFlowRequest,
)
from app.services.electrical_analysis import assess_protection_boundary


def _vida_request() -> PowerFlowRequest:
    network = GridNetwork(
        network_id="grid.eg5",
        frequency_hz=50.0,
        buses=[
            GridBus(bus_id="b0", nominal_voltage_kv=20.0),
            GridBus(bus_id="b1", nominal_voltage_kv=20.0),
        ],
        lines=[
            GridLine(
                line_id="l1",
                from_bus="b0",
                to_bus="b1",
                length_km=1.0,
                r_ohm_per_km=0.4,
                x_ohm_per_km=0.08,
                c_nf_per_km=210.0,
                max_current_ka=0.4,
            )
        ],
        loads=[
            GridLoad(
                load_id="load.1",
                bus_id="b1",
                p_mw=0.10,
                q_mvar=0.02,
            )
        ],
        generators=[
            GridGenerator(
                generator_id="pv.1",
                bus_id="b1",
                kind="STATIC_GENERATOR",
                p_mw=0.03,
                q_mvar=0.0,
            )
        ],
        storage=[
            GridStorage(
                storage_id="bess.1",
                bus_id="b1",
                p_mw=0.01,
                q_mvar=0.0,
                energy_capacity_mwh=0.1,
                soc_fraction=0.5,
            )
        ],
        external_grids=[
            GridExternalGrid(
                external_grid_id="grid.slack",
                bus_id="b0",
                voltage_pu=1.0,
                angle_deg=0.0,
            )
        ],
        source="E-G5 GOLDEN FIXTURE",
    )
    return PowerFlowRequest(
        study_id="study.eg5",
        network=network,
        method="AC_NR",
        calculate_voltage_angles=True,
        check_connectivity=True,
    )


def _direct_pandapower():
    net = pp.create_empty_network(
        name="grid.eg5.direct",
        f_hz=50.0,
        sn_mva=1.0,
    )
    b0 = pp.create_bus(
        net,
        vn_kv=20.0,
        name="b0",
        min_vm_pu=0.9,
        max_vm_pu=1.1,
    )
    b1 = pp.create_bus(
        net,
        vn_kv=20.0,
        name="b1",
        min_vm_pu=0.9,
        max_vm_pu=1.1,
    )
    line = pp.create_line_from_parameters(
        net,
        b0,
        b1,
        length_km=1.0,
        r_ohm_per_km=0.4,
        x_ohm_per_km=0.08,
        c_nf_per_km=210.0,
        max_i_ka=0.4,
        name="l1",
        in_service=True,
        max_loading_percent=100.0,
    )
    pp.create_load(
        net,
        b1,
        p_mw=0.10,
        q_mvar=0.02,
        name="load.1",
        controllable=False,
    )
    pp.create_sgen(
        net,
        b1,
        p_mw=0.03,
        q_mvar=0.0,
        name="pv.1",
        controllable=False,
    )
    pp.create_storage(
        net,
        b1,
        p_mw=0.01,
        q_mvar=0.0,
        max_e_mwh=0.1,
        soc_percent=50.0,
        name="bess.1",
        controllable=False,
    )
    pp.create_ext_grid(
        net,
        b0,
        vm_pu=1.0,
        va_degree=0.0,
        name="grid.slack",
    )

    pp.runpp(
        net,
        algorithm="nr",
        calculate_voltage_angles=True,
        check_connectivity=True,
        numba=False,
    )
    assert net.converged
    return net, {"b0": b0, "b1": b1}, line


def test_e_g5_vida_normalization_matches_direct_pandapower():
    vida = run_pandapower_power_flow(_vida_request())
    direct, buses, line = _direct_pandapower()

    assert vida.converged is True
    assert vida.status == "CONVERGED"
    assert vida.solver == "pandapower"

    vida_buses = {item.bus_id: item for item in vida.buses}
    assert vida_buses["b0"].voltage_pu == pytest.approx(
        float(direct.res_bus.loc[buses["b0"], "vm_pu"]),
        abs=1e-12,
    )
    assert vida_buses["b1"].voltage_pu == pytest.approx(
        float(direct.res_bus.loc[buses["b1"], "vm_pu"]),
        abs=1e-12,
    )
    assert vida_buses["b1"].angle_deg == pytest.approx(
        float(direct.res_bus.loc[buses["b1"], "va_degree"]),
        abs=1e-12,
    )

    branch = vida.branches[0]
    assert branch.element_id == "l1"
    assert branch.loading_percent == pytest.approx(
        float(direct.res_line.loc[line, "loading_percent"]),
        abs=1e-12,
    )
    assert branch.active_loss_mw == pytest.approx(
        float(direct.res_line.loc[line, "pl_mw"]),
        abs=1e-12,
    )
    assert vida.total_active_loss_mw == pytest.approx(
        float(direct.res_line.pl_mw.sum()),
        abs=1e-12,
    )
    assert abs(vida.active_power_balance_residual_mw) < 1e-10


def test_e_g5_explicit_inputs_survive_payload_without_hidden_standard_type():
    payload = build_pandapower_payload(_vida_request()).model_dump(mode="json")

    line = payload["line_records"][0]
    assert line["r_ohm_per_km"] == pytest.approx(0.4)
    assert line["x_ohm_per_km"] == pytest.approx(0.08)
    assert line["c_nf_per_km"] == pytest.approx(210.0)
    assert "std_type" not in line
    assert "cable_type" not in line


def test_e_g8_missing_protection_is_explicitly_not_checked():
    result = assess_protection_boundary(
        ProtectionBoundaryRequest(
            assessment_id="protection.eg8",
            protected_element_ids=["feeder.1"],
            protection_device_ids=[],
            fault_duty_ka=None,
            source_reference_ids=["evidence.feeder.1"],
        )
    )

    assert result.status == "NOT_CHECKED"
    assert result.protection_device_ids == []
    assert "PROTECTION_DEVICE_NOT_SUPPLIED" in result.warnings
    assert "PROTECTION_STATUS_NOT_CHECKED" in result.warnings
    assert all(
        token not in result.model_dump_json().lower()
        for token in ["breaker.automatic", "fuse.automatic", '"status":"pass"']
    )


def test_e_g8_supplied_protection_is_not_silently_validated():
    result = assess_protection_boundary(
        ProtectionBoundaryRequest(
            assessment_id="protection.eg8.input",
            protected_element_ids=["feeder.1"],
            protection_device_ids=["breaker.qf1"],
            fault_duty_ka=12.5,
        )
    )

    assert result.status == "INPUT_PRESENT_NOT_VALIDATED"
    assert result.protection_device_ids == ["breaker.qf1"]
    assert "PROTECTION_INPUT_PRESENT_VALIDATION_NOT_IMPLEMENTED" in result.warnings


def test_e_g8_grid_and_pandapower_payload_do_not_invent_protection_objects():
    request = _vida_request()
    network_payload = request.network.model_dump(mode="json")
    adapter_payload = build_pandapower_payload(request).model_dump(mode="json")

    for key in ("breaker", "breakers", "fuse", "fuses", "relay", "protection"):
        assert key not in network_payload
        assert key not in adapter_payload
