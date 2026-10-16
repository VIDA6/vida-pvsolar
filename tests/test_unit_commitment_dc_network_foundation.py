from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.platform.dispatch import (
    UnitCommitmentDCNetwork,
    UnitCommitmentGeneratorSeries,
    UnitCommitmentNodalLoadSeries,
    UnitCommitmentRequest,
)
from app.platform.energy_intelligence import (
    EnergyAsset,
    EnergyAssetPortfolio,
    EnergyProvenance,
)
from app.platform.grid import (
    GridBus,
    GridExternalGrid,
    GridLine,
    GridNetwork,
)
from app.services.unit_commitment import (
    UnitCommitmentRuntimeError,
    run_unit_commitment,
)


def provenance():
    return EnergyProvenance(
        source="DC UC FIXTURE",
        source_quality="USER_PROVIDED",
        confidence="MEDIUM",
    )


def times(n=2):
    start = datetime(2030, 1, 1, tzinfo=timezone.utc)
    return [start + timedelta(hours=i) for i in range(n)]


def grid():
    return GridNetwork(
        network_id="dc.uc.grid",
        buses=[
            GridBus(bus_id="b1", nominal_voltage_kv=20),
            GridBus(bus_id="b2", nominal_voltage_kv=20),
        ],
        lines=[
            GridLine(
                line_id="l1",
                from_bus="b1",
                to_bus="b2",
                length_km=10,
                r_ohm_per_km=0.05,
                x_ohm_per_km=0.1,
                max_current_ka=1,
            )
        ],
        external_grids=[
            GridExternalGrid(
                external_grid_id="slack",
                bus_id="b1",
            )
        ],
        source="TEST",
    )


def dc_network(load_b2=(40.0, 60.0)):
    return UnitCommitmentDCNetwork(
        network=grid(),
        nodal_loads=[
            UnitCommitmentNodalLoadSeries(
                load_id="load.b2",
                bus_id="b2",
                load_mw=list(load_b2),
                source="TEST",
            )
        ],
        generator_bus_by_asset={"g1": "b1"},
        branch_limit_mw_by_line={"l1": 50.0},
        base_mva=100,
        source="TEST",
    )


def request(dc=None, load=(40.0, 60.0)):
    generator = UnitCommitmentGeneratorSeries(
        asset_id="g1",
        available_mw=[100, 100],
        marginal_cost_per_mwh=1,
        minimum_stable_mw=0,
        startup_time_minutes=0,
        initial_committed=True,
        initial_dispatch_mw=40,
        initial_state_duration_hours=10,
        source="TEST",
    )
    return UnitCommitmentRequest(
        study_id="uc.dc",
        scenario_id="base",
        timestamps=times(),
        load_mw=list(load),
        generators=[generator],
        dc_network=dc,
        timestep_hours=1,
        timezone="UTC",
        currency="USD",
        unserved_energy_penalty_per_mwh=10000,
        portfolio=EnergyAssetPortfolio(
            portfolio_id="p",
            scenario_id="base",
            assets=[
                EnergyAsset(
                    asset_id="g1",
                    asset_kind="GENERATION",
                    technology="FIRM",
                    carrier="ELECTRICITY",
                    installed_capacity_mw=100,
                    minimum_load_mw=0,
                    provenance=provenance(),
                )
            ],
        ),
        input_source="TEST",
    )


def test_dc_uc_foundation_reuses_grid_network_and_preserves_mw_limits():
    network = dc_network()

    assert network.network.network_id == "dc.uc.grid"
    assert network.generator_bus_by_asset == {"g1": "b1"}
    assert network.branch_limit_mw_by_line == {"l1": 50.0}
    assert network.base_mva == pytest.approx(100)


def test_dc_uc_nodal_load_must_reconcile_to_aggregate_load():
    with pytest.raises(
        ValidationError,
        match="nodal load total does not match aggregate load",
    ):
        request(
            dc=dc_network(load_b2=(40, 50)),
            load=(40, 60),
        )


def test_dc_uc_generator_mapping_must_cover_exact_generator_set():
    bad = dc_network().model_copy(
        update={"generator_bus_by_asset": {}}
    )
    with pytest.raises(
        ValidationError,
        match="generator_bus_by_asset must cover exactly",
    ):
        request(dc=bad)


def test_dc_uc_branch_limits_must_cover_all_in_service_lines():
    with pytest.raises(
        ValidationError,
        match="branch_limit_mw_by_line must cover exactly",
    ):
        UnitCommitmentDCNetwork(
            network=grid(),
            nodal_loads=[
                UnitCommitmentNodalLoadSeries(
                    load_id="load",
                    bus_id="b2",
                    load_mw=[40, 60],
                    source="TEST",
                )
            ],
            generator_bus_by_asset={"g1": "b1"},
            branch_limit_mw_by_line={},
            source="TEST",
        )


def test_dc_uc_runtime_respects_branch_limit_and_reports_nodal_unserved():
    result = run_unit_commitment(request(dc=dc_network()))

    assert result.method == "vida_pyomo_highs_unit_commitment_v4_dc_network"
    assert result.transmission_constrained is True
    assert result.points[0].branch_flow_mw_by_line["l1"] == pytest.approx(40)
    assert result.points[1].branch_flow_mw_by_line["l1"] == pytest.approx(50)
    assert result.points[0].unserved_mw_by_bus["b2"] == pytest.approx(0)
    assert result.points[1].unserved_mw_by_bus["b2"] == pytest.approx(10)
    assert result.points[1].unserved_mw == pytest.approx(10)
    assert result.unserved_energy_mwh == pytest.approx(10)
    assert result.maximum_absolute_branch_flow_mw_by_line["l1"] == pytest.approx(50)

    # 20 kV line, X = 0.1 ohm/km * 10 km = 1 ohm.
    # DC coefficient V^2/X = 400 MW/rad, so 50 MW requires 0.125 rad.
    assert (
        result.points[1].bus_angle_rad_by_bus["b1"]
        - result.points[1].bus_angle_rad_by_bus["b2"]
    ) == pytest.approx(0.125, abs=1e-8)


def test_dc_uc_does_not_claim_ac_security_analysis():
    result = run_unit_commitment(request(dc=dc_network()))
    joined = " ".join(result.limitations).lower()
    assert "reactive power" in joined
    assert "voltage magnitudes" in joined
    assert "pandapower" in joined
    assert "contingency/n-1" in joined

def test_dc_uc_requires_at_least_one_grid_reference_at_grid_schema_boundary():
    base = grid()
    no_slack = base.model_copy(update={"external_grids": []})
    with pytest.raises(
        ValidationError,
        match="at least one external/slack grid reference",
    ):
        UnitCommitmentDCNetwork(
            network=no_slack,
            nodal_loads=[
                UnitCommitmentNodalLoadSeries(
                    load_id="load",
                    bus_id="b2",
                    load_mw=[40, 60],
                    source="TEST",
                )
            ],
            generator_bus_by_asset={"g1": "b1"},
            branch_limit_mw_by_line={"l1": 50},
            source="TEST",
        )


def test_dc_uc_requires_exactly_one_angle_reference_external_grid():
    base = grid()
    two_slacks = base.model_copy(
        update={
            "external_grids": [
                GridExternalGrid(
                    external_grid_id="slack1",
                    bus_id="b1",
                ),
                GridExternalGrid(
                    external_grid_id="slack2",
                    bus_id="b2",
                ),
            ]
        }
    )
    with pytest.raises(
        ValidationError,
        match="exactly one GridExternalGrid",
    ):
        UnitCommitmentDCNetwork(
            network=two_slacks,
            nodal_loads=[
                UnitCommitmentNodalLoadSeries(
                    load_id="load",
                    bus_id="b2",
                    load_mw=[40, 60],
                    source="TEST",
                )
            ],
            generator_bus_by_asset={"g1": "b1"},
            branch_limit_mw_by_line={"l1": 50},
            source="TEST",
        )


def test_dc_uc_rejects_disconnected_network():
    network = GridNetwork(
        network_id="disconnected",
        buses=[
            GridBus(bus_id="b1", nominal_voltage_kv=20),
            GridBus(bus_id="b2", nominal_voltage_kv=20),
            GridBus(bus_id="b3", nominal_voltage_kv=20),
        ],
        lines=[
            GridLine(
                line_id="l1",
                from_bus="b1",
                to_bus="b2",
                length_km=1,
                r_ohm_per_km=0.01,
                x_ohm_per_km=0.1,
                max_current_ka=1,
            )
        ],
        external_grids=[
            GridExternalGrid(external_grid_id="slack", bus_id="b1")
        ],
        source="TEST",
    )
    with pytest.raises(
        ValidationError,
        match="all buses to be connected",
    ):
        UnitCommitmentDCNetwork(
            network=network,
            nodal_loads=[
                UnitCommitmentNodalLoadSeries(
                    load_id="load",
                    bus_id="b2",
                    load_mw=[40, 60],
                    source="TEST",
                )
            ],
            generator_bus_by_asset={"g1": "b1"},
            branch_limit_mw_by_line={"l1": 50},
            source="TEST",
        )



