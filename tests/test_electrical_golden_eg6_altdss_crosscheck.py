from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.adapters.pandapower import run_pandapower_power_flow
from app.platform.grid import (
    GridBus,
    GridExternalGrid,
    GridLine,
    GridLoad,
    GridNetwork,
    PowerFlowRequest,
)


ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "artifacts" / "validation" / "EG6_ALTDSS_RESULT.json"


def _vida_case() -> PowerFlowRequest:
    return PowerFlowRequest(
        study_id="study.eg6.pandapower",
        method="AC_NR",
        network=GridNetwork(
            network_id="grid.eg6",
            frequency_hz=50.0,
            buses=[
                GridBus(
                    bus_id="sourcebus",
                    nominal_voltage_kv=20.0,
                    min_vm_pu=0.95,
                    max_vm_pu=1.05,
                ),
                GridBus(
                    bus_id="loadbus",
                    nominal_voltage_kv=20.0,
                    min_vm_pu=0.95,
                    max_vm_pu=1.05,
                ),
            ],
            lines=[
                GridLine(
                    line_id="eg6_line",
                    from_bus="sourcebus",
                    to_bus="loadbus",
                    length_km=1.0,
                    r_ohm_per_km=0.4,
                    x_ohm_per_km=0.08,
                    c_nf_per_km=0.0,
                    max_current_ka=1.0,
                )
            ],
            loads=[
                GridLoad(
                    load_id="eg6_load",
                    bus_id="loadbus",
                    p_mw=0.100,
                    q_mvar=0.020,
                )
            ],
            external_grids=[
                GridExternalGrid(
                    external_grid_id="slack",
                    bus_id="sourcebus",
                    voltage_pu=1.0,
                    angle_deg=0.0,
                )
            ],
            source="E-G6 ALTDSS CROSSCHECK FIXTURE",
        ),
    )


def _load_altdss_evidence() -> dict:
    assert EVIDENCE.exists(), (
        "E-G6 AltDSS evidence missing. Run "
        "scripts/validation/validate_altdss_distribution_eg6.py "
        "inside the isolated AltDSS validation environment first."
    )
    return json.loads(EVIDENCE.read_text(encoding="utf-8"))


def test_e_g6_evidence_is_pinned_and_independent():
    payload = _load_altdss_evidence()

    assert payload["case_id"] == "E-G6"
    assert payload["engine"] == "AltDSS"
    assert payload["runtime"] == {
        "python_package_altdss": "0.2.4",
        "python_package_dss_python": "0.15.7",
        "python_package_dss_python_backend": "0.14.5",
    }
    assert payload["provenance"]["vida_runtime_imported"] is False
    assert payload["result"]["converged"] is True


def test_e_g6_vida_pandapower_matches_altdss_voltage_and_loss():
    evidence = _load_altdss_evidence()
    vida = run_pandapower_power_flow(_vida_case())

    assert vida.converged is True
    loadbus = next(bus for bus in vida.buses if bus.bus_id == "loadbus")
    line = next(branch for branch in vida.branches if branch.element_id == "eg6_line")

    altdss_voltage = float(evidence["result"]["loadbus_mean_pu"])
    altdss_loss_mw = float(evidence["result"]["line_active_loss_kw"]) / 1000.0

    # Independent engines use slightly different source/network formulations.
    # For this stiff-source, balanced, short feeder case the expected agreement
    # is deliberately tight but not bitwise.
    assert loadbus.voltage_pu == pytest.approx(
        altdss_voltage,
        abs=2e-5,
    )
    assert line.active_loss_mw == pytest.approx(
        altdss_loss_mw,
        rel=0.01,
        abs=1e-7,
    )


def test_e_g6_power_balance_and_scope_remain_bounded():
    evidence = _load_altdss_evidence()
    vida = run_pandapower_power_flow(_vida_case())

    assert abs(vida.active_power_balance_residual_mw) < 1e-9
    assert abs(vida.reactive_power_balance_residual_mvar) < 1e-9
    assert len(evidence["result"]["loadbus_phase_pu"]) == 3
    assert max(evidence["result"]["loadbus_phase_pu"]) - min(
        evidence["result"]["loadbus_phase_pu"]
    ) < 1e-9

    combined = json.dumps(evidence, sort_keys=True).lower()
    assert "short-circuit" in combined
    assert "protection" in combined
    assert "code-compliance" in combined
