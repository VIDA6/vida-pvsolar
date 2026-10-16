from datetime import datetime, timezone

import pytest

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
from app.platform.grid import GridBus, GridExternalGrid, GridLine, GridNetwork
from app.services.unit_commitment import run_unit_commitment


def provenance():
    return EnergyProvenance(
        source="DC UC ANALYTICAL",
        source_quality="VERIFIED",
        confidence="HIGH",
    )


def network(line_limit):
    grid = GridNetwork(
        network_id="two.bus",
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
                external_grid_id="angle.reference",
                bus_id="b1",
                angle_deg=0,
            )
        ],
        source="ANALYTICAL GRID",
    )
    return UnitCommitmentDCNetwork(
        network=grid,
        nodal_loads=[
            UnitCommitmentNodalLoadSeries(
                load_id="load.b2",
                bus_id="b2",
                load_mw=[60],
                source="TEST LOAD",
            )
        ],
        generator_bus_by_asset={"cheap": "b1", "local": "b2"},
        branch_limit_mw_by_line={"l1": line_limit},
        base_mva=100,
        source="ANALYTICAL DC NETWORK",
    )


def request(line_limit):
    generators = [
        UnitCommitmentGeneratorSeries(
            asset_id="cheap",
            available_mw=[100],
            marginal_cost_per_mwh=1,
            minimum_stable_mw=0,
            startup_time_minutes=0,
            initial_committed=True,
            initial_dispatch_mw=0,
            initial_state_duration_hours=10,
            source="TEST",
        ),
        UnitCommitmentGeneratorSeries(
            asset_id="local",
            available_mw=[100],
            marginal_cost_per_mwh=100,
            minimum_stable_mw=0,
            startup_time_minutes=0,
            initial_committed=True,
            initial_dispatch_mw=0,
            initial_state_duration_hours=10,
            source="TEST",
        ),
    ]
    return UnitCommitmentRequest(
        study_id="uc.dc.dispatch",
        scenario_id="base",
        timestamps=[datetime(2030, 1, 1, tzinfo=timezone.utc)],
        load_mw=[60],
        generators=generators,
        dc_network=network(line_limit),
        timestep_hours=1,
        timezone="UTC",
        currency="USD",
        unserved_energy_penalty_per_mwh=10000,
        portfolio=EnergyAssetPortfolio(
            portfolio_id="dc.portfolio",
            scenario_id="base",
            assets=[
                EnergyAsset(
                    asset_id="cheap",
                    asset_kind="GENERATION",
                    technology="CHEAP",
                    carrier="ELECTRICITY",
                    installed_capacity_mw=100,
                    minimum_load_mw=0,
                    provenance=provenance(),
                ),
                EnergyAsset(
                    asset_id="local",
                    asset_kind="GENERATION",
                    technology="LOCAL",
                    carrier="ELECTRICITY",
                    installed_capacity_mw=100,
                    minimum_load_mw=0,
                    provenance=provenance(),
                ),
            ],
        ),
        input_source="ANALYTICAL FIXTURE",
    )


def test_congested_line_changes_economic_dispatch_without_unserved_energy():
    result = run_unit_commitment(request(line_limit=50))
    point = result.points[0]

    assert result.transmission_constrained is True
    assert point.dispatch_mw_by_asset["cheap"] == pytest.approx(50)
    assert point.dispatch_mw_by_asset["local"] == pytest.approx(10)
    assert point.branch_flow_mw_by_line["l1"] == pytest.approx(50)
    assert point.unserved_mw == pytest.approx(0)
    assert point.unserved_mw_by_bus["b2"] == pytest.approx(0)
    assert result.total_cost == pytest.approx(50 * 1 + 10 * 100)


def test_relaxed_line_limit_restores_cheapest_system_dispatch():
    result = run_unit_commitment(request(line_limit=100))
    point = result.points[0]

    assert point.dispatch_mw_by_asset["cheap"] == pytest.approx(60)
    assert point.dispatch_mw_by_asset["local"] == pytest.approx(0)
    assert point.branch_flow_mw_by_line["l1"] == pytest.approx(60)
    assert point.unserved_mw == pytest.approx(0)
    assert result.total_cost == pytest.approx(60)


def test_dc_flow_angle_identity_uses_physical_line_reactance():
    result = run_unit_commitment(request(line_limit=50))
    point = result.points[0]

    # X = 1 ohm and V = 20 kV -> V^2/X = 400 MW/rad.
    expected_delta = 50 / 400
    actual_delta = (
        point.bus_angle_rad_by_bus["b1"]
        - point.bus_angle_rad_by_bus["b2"]
    )
    assert actual_delta == pytest.approx(expected_delta, abs=1e-9)


def test_external_grid_is_angle_reference_not_unlimited_supply():
    # With no local generator the 50 MW line cannot serve all 60 MW load.
    base = request(line_limit=50)
    generators = [base.generators[0]]
    dc = base.dc_network.model_copy(
        update={"generator_bus_by_asset": {"cheap": "b1"}}
    )
    portfolio = base.portfolio.model_copy(
        update={"assets": [base.portfolio.assets[0]]}
    )
    reduced = base.model_copy(
        update={
            "generators": generators,
            "dc_network": dc,
            "portfolio": portfolio,
        }
    )

    result = run_unit_commitment(reduced)
    point = result.points[0]
    assert point.dispatch_mw_by_asset["cheap"] == pytest.approx(50)
    assert point.unserved_mw_by_bus["b2"] == pytest.approx(10)
    assert point.unserved_mw == pytest.approx(10)
