"""Small SimBench golden validation.

Dataset provenance:
- package: simbench 1.6.3
- network: 1-LV-rural1--0-sw
- solver: pandapower 3.5.5 AC Newton-Raphson
- no SimBench dataset is copied into Vida source; it remains package data.
"""

import pandapower as pp
import pytest
import simbench as sb


SIMBENCH_CODE = "1-LV-rural1--0-sw"


def solved_net():
    net = sb.get_simbench_net(SIMBENCH_CODE)
    pp.runpp(net, algorithm="nr", numba=False)
    assert net.converged
    return net


def test_simbench_small_case_structure_and_convergence():
    net = solved_net()

    assert len(net.bus) == 15
    assert len(net.line) == 13
    assert len(net.trafo) == 1
    assert len(net.load) == 13


def test_simbench_small_case_voltage_and_loss_golden_values():
    net = solved_net()

    active_loss = float(
        net.res_line.pl_mw.sum() + net.res_trafo.pl_mw.sum()
    )
    assert float(net.res_bus.vm_pu.min()) == pytest.approx(
        1.0192699687492779,
        rel=2e-7,
    )
    assert float(net.res_bus.vm_pu.max()) == pytest.approx(
        1.0265320175699084,
        rel=2e-7,
    )
    assert active_loss == pytest.approx(
        0.0014410449180363503,
        rel=2e-6,
    )


def test_simbench_selected_line_loading_golden_values():
    net = solved_net()

    assert float(net.res_line.loc[0, "loading_percent"]) == pytest.approx(
        4.48518849735197,
        rel=2e-6,
    )
    assert float(net.res_line.loc[1, "loading_percent"]) == pytest.approx(
        12.396182065011189,
        rel=2e-6,
    )


def test_simbench_active_power_balance_closes():
    net = solved_net()

    supply = (
        float(net.res_ext_grid.p_mw.sum())
        + float(net.res_gen.p_mw.sum())
        + float(net.res_sgen.p_mw.sum())
    )
    demand = (
        float(net.res_load.p_mw.sum())
        + float(net.res_storage.p_mw.sum())
    )
    loss = float(net.res_line.pl_mw.sum() + net.res_trafo.pl_mw.sum())

    assert supply - demand - loss == pytest.approx(0.0, abs=1e-8)
