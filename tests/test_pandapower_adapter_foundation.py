import pytest
from pydantic import ValidationError

from app.adapters.pandapower import (
    build_pandapower_payload,
    pandapower_dependency_available,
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


def network():
    return GridNetwork(
        network_id='grid.test',
        frequency_hz=50,
        buses=[
            GridBus(bus_id='hv', nominal_voltage_kv=20),
            GridBus(bus_id='lv', nominal_voltage_kv=0.4, min_vm_pu=0.95, max_vm_pu=1.05),
        ],
        lines=[
            GridLine(
                line_id='l1',
                from_bus='lv',
                to_bus='hv',
                length_km=1,
                r_ohm_per_km=0.1,
                x_ohm_per_km=0.08,
                c_nf_per_km=200,
                max_current_ka=0.4,
            )
        ],
        transformers=[
            GridTransformer2W(
                transformer_id='t1',
                hv_bus='hv',
                lv_bus='lv',
                rated_power_mva=1,
                hv_voltage_kv=20,
                lv_voltage_kv=0.4,
                short_circuit_voltage_percent=6,
                copper_loss_voltage_percent=1,
                iron_loss_kw=2,
                no_load_current_percent=0.2,
            )
        ],
        loads=[
            GridLoad(load_id='load1', bus_id='lv', p_mw=0.25, q_mvar=0.05)
        ],
        generators=[
            GridGenerator(
                generator_id='pv1',
                bus_id='lv',
                kind='STATIC_GENERATOR',
                p_mw=0.1,
                q_mvar=0,
                controllable=False,
            )
        ],
        storage=[
            GridStorage(
                storage_id='b1',
                bus_id='lv',
                p_mw=0,
                energy_capacity_mwh=0.2,
                soc_fraction=0.5,
            )
        ],
        external_grids=[
            GridExternalGrid(external_grid_id='slack', bus_id='hv', voltage_pu=1.0)
        ],
        source='TEST FIXTURE',
    )


def test_grid_network_enforces_referential_integrity():
    with pytest.raises(ValidationError, match='unknown bus'):
        GridNetwork(
            network_id='bad',
            buses=[GridBus(bus_id='b1', nominal_voltage_kv=20)],
            loads=[GridLoad(load_id='l', bus_id='missing', p_mw=1)],
            external_grids=[GridExternalGrid(external_grid_id='e', bus_id='b1')],
            source='fixture',
        )


def test_grid_network_requires_slack_reference():
    with pytest.raises(ValidationError, match='external/slack'):
        GridNetwork(
            network_id='bad',
            buses=[GridBus(bus_id='b1', nominal_voltage_kv=20)],
            source='fixture',
        )


def test_grid_network_rejects_duplicate_element_ids_across_types():
    with pytest.raises(ValidationError, match='Duplicate grid element'):
        GridNetwork(
            network_id='bad',
            buses=[
                GridBus(bus_id='b1', nominal_voltage_kv=20),
                GridBus(bus_id='b2', nominal_voltage_kv=20),
            ],
            loads=[GridLoad(load_id='same', bus_id='b1', p_mw=1)],
            generators=[
                GridGenerator(generator_id='same', bus_id='b2', p_mw=1)
            ],
            external_grids=[GridExternalGrid(external_grid_id='e', bus_id='b1')],
            source='fixture',
        )


def test_pandapower_payload_preserves_explicit_electrical_parameters():
    request = PowerFlowRequest(study_id='pf', network=network(), method='AC_NR')
    bundle = build_pandapower_payload(request)

    assert bundle.executable is True
    assert bundle.source_license == 'BSD-3-Clause'
    assert bundle.run_options['pandapower_algorithm'] == 'nr'
    assert bundle.bus_records[1]['vn_kv'] == pytest.approx(0.4)
    assert bundle.line_records[0]['r_ohm_per_km'] == pytest.approx(0.1)
    assert bundle.line_records[0]['x_ohm_per_km'] == pytest.approx(0.08)
    assert bundle.transformer_records[0]['vk_percent'] == pytest.approx(6)
    assert bundle.load_records[0]['p_mw'] == pytest.approx(0.25)
    assert bundle.storage_records[0]['max_e_mwh'] == pytest.approx(0.2)
    assert bundle.storage_records[0]['soc_percent'] == pytest.approx(50)


def test_pandapower_payload_distinguishes_dc_and_ac_methods():
    ac = build_pandapower_payload(
        PowerFlowRequest(study_id='pf1', network=network(), method='AC_BFSW')
    )
    dc = build_pandapower_payload(
        PowerFlowRequest(study_id='pf2', network=network(), method='DC')
    )

    assert ac.run_options['pandapower_algorithm'] == 'bfsw'
    assert dc.run_options['pandapower_algorithm'] == 'dc'


def test_pandapower_runtime_dependency_boundary_is_explicit():
    if not pandapower_dependency_available():
        request = PowerFlowRequest(study_id='pf', network=network(), method='AC_NR')
        with pytest.raises(RuntimeError, match='DEPENDENCY_UNAVAILABLE'):
            run_pandapower_power_flow(request)
    else:
        assert pandapower_dependency_available() is True
