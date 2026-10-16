from datetime import datetime, timedelta, timezone

import pytest

from app.adapters.oemof_solph import run_oemof_solph_planning
from app.adapters.tespy import run_tespy_network
from app.platform.adequacy import (
    AdequacySupplySeries,
    DeterministicAdequacyRequest,
)
from app.platform.dispatch import (
    UnitCommitmentGeneratorSeries,
    UnitCommitmentRequest,
)
from app.platform.energy_intelligence import (
    EnergyAsset,
    EnergyAssetPortfolio,
    EnergyProvenance,
)
from app.platform.exergy import (
    ExergyComponentBalanceRequest,
    ExergyReferenceEnvironment,
    PhysicalExergyPropertyRequest,
)
from app.platform.flexibility import FlexibleResourceSeries, FlexibilityRequest
from app.platform.planning import (
    CapacityExpansionRequest,
    PlanningCandidateAsset,
    PlanningDemandSeries,
    PlanningExistingAsset,
)
from app.platform.thermal import (
    ThermalComponent,
    ThermalConnection,
    ThermalNetwork,
    ThermalNetworkStudyRequest,
)
from app.services.adequacy import evaluate_deterministic_adequacy
from app.services.exergy import (
    calculate_physical_exergy_from_properties,
    evaluate_component_exergy_balance,
)
from app.services.flexibility import evaluate_flexibility
from app.services.unit_commitment import run_unit_commitment


def _provenance(source="CROSS ENGINE"):
    return EnergyProvenance(
        source=source,
        source_quality="VERIFIED",
        confidence="HIGH",
    )


def _hourly_year(year=2030):
    start = datetime(year, 1, 1, tzinfo=timezone.utc)
    return [start + timedelta(hours=i) for i in range(8760)]


def test_capacity_expansion_build_closes_deterministic_adequacy():
    timestamps = _hourly_year(2030)
    planning = CapacityExpansionRequest(
        study_id="cross.plan",
        scenario_id="base",
        currency="USD",
        discount_rate=0,
        planning_start_year=2030,
        planning_end_year=2030,
        existing_assets=[
            PlanningExistingAsset(
                asset_id="existing",
                technology="FIRM",
                carrier="ELECTRICITY",
                region="A",
                capacity_mw=40,
                source="CROSS ENGINE",
            )
        ],
        candidate_assets=[
            PlanningCandidateAsset(
                candidate_id="candidate",
                technology="FIRM_NEW",
                carrier="ELECTRICITY",
                region="A",
                maximum_new_capacity_mw=100,
                capex_per_mw=200,
                lifetime_years=20,
                construction_time_years=0,
                source="CROSS ENGINE",
            )
        ],
        demand=[
            PlanningDemandSeries(
                demand_id="load",
                region="A",
                carrier="ELECTRICITY",
                timestamps=timestamps,
                demand_mw=[80.0] * len(timestamps),
            )
        ],
        input_source="CROSS ENGINE",
    )
    expansion = run_oemof_solph_planning(planning)

    assert expansion.status == "OPTIMAL"
    assert len(expansion.builds) == 1
    new_mw = float(expansion.builds[0].new_capacity_mw)
    assert new_mw == pytest.approx(40.0, abs=1e-6)

    adequacy = evaluate_deterministic_adequacy(
        DeterministicAdequacyRequest(
            study_id="cross.adequacy",
            scenario_id="base",
            timestamps=timestamps,
            load_mw=[80.0] * len(timestamps),
            supply=[
                AdequacySupplySeries(
                    asset_id="existing",
                    available_mw=[40.0] * len(timestamps),
                    source="PLANNING EXISTING",
                ),
                AdequacySupplySeries(
                    asset_id="candidate",
                    available_mw=[new_mw] * len(timestamps),
                    source="PLANNING BUILD",
                ),
            ],
            timestep_hours=1,
            timezone="UTC",
            time_basis="CALENDAR_YEAR",
            input_source="CROSS ENGINE",
        )
    )

    assert adequacy.peak_deficit_mw == pytest.approx(0)
    assert adequacy.energy_deficit_mwh == pytest.approx(0)
    assert adequacy.lole_event_periods == pytest.approx(0)
    assert adequacy.lolp_fraction == pytest.approx(0)
    assert adequacy.peak_capacity_margin_mw == pytest.approx(0, abs=1e-6)


def test_uc_ramp_shortfall_matches_flexibility_rate_conversion():
    t0 = datetime(2030, 1, 1, tzinfo=timezone.utc)
    times = [t0, t0 + timedelta(hours=1)]
    asset = EnergyAsset(
        asset_id="g1",
        asset_kind="GENERATION",
        technology="FIRM",
        carrier="ELECTRICITY",
        installed_capacity_mw=100,
        minimum_load_mw=0,
        provenance=_provenance(),
    )
    portfolio = EnergyAssetPortfolio(
        portfolio_id="cross.uc",
        scenario_id="base",
        assets=[asset],
    )
    generator = UnitCommitmentGeneratorSeries(
        asset_id="g1",
        available_mw=[100, 100],
        marginal_cost_per_mwh=0,
        minimum_stable_mw=0,
        ramp_up_mw_per_min=0.5,
        ramp_down_mw_per_min=100,
        startup_time_minutes=0,
        initial_committed=True,
        initial_dispatch_mw=40,
        initial_state_duration_hours=10,
        source="CROSS ENGINE",
    )
    uc = run_unit_commitment(
        UnitCommitmentRequest(
            study_id="cross.uc",
            scenario_id="base",
            timestamps=times,
            load_mw=[40, 100],
            generators=[generator],
            timestep_hours=1,
            timezone="UTC",
            currency="USD",
            unserved_energy_penalty_per_mwh=1000,
            portfolio=portfolio,
            input_source="CROSS ENGINE",
        )
    )

    assert uc.points[1].dispatch_mw_by_asset["g1"] == pytest.approx(70)
    assert uc.points[1].unserved_mw == pytest.approx(30)

    flexibility = evaluate_flexibility(
        FlexibilityRequest(
            study_id="cross.flex",
            timestamps=times,
            net_load_mw=[40, 100],
            resources=[
                FlexibleResourceSeries(
                    resource_id="g1",
                    dispatch_mw=[40, 70],
                    maximum_mw=[100, 100],
                    minimum_mw=[0, 0],
                    ramp_up_mw_per_min=0.5,
                    ramp_down_mw_per_min=100,
                    source="UC RESULT",
                )
            ],
            upward_reserve_requirement_mw=[0, 0],
            downward_reserve_requirement_mw=[0, 0],
            interval_minutes=60,
            input_source="CROSS ENGINE",
        )
    )

    ramp_shortfall = flexibility.points[1].upward_ramp_shortfall_mw_per_min
    assert ramp_shortfall == pytest.approx(0.5)
    # 0.5 MW/min shortfall over a 60-minute interval corresponds to
    # a 30 MW end-of-step capability gap, matching the UC snapshot shortfall.
    assert ramp_shortfall * 60 == pytest.approx(uc.points[1].unserved_mw)


def test_tespy_compressor_coolprop_exergy_component_balance_closes():
    network = ThermalNetwork(
        network_id="cross.compressor",
        components=[
            ThermalComponent(component_id="source", kind="SOURCE"),
            ThermalComponent(
                component_id="compressor",
                kind="COMPRESSOR",
                parameters={"efficiency": 0.8},
            ),
            ThermalComponent(component_id="sink", kind="SINK"),
        ],
        connections=[
            ThermalConnection(
                connection_id="c1",
                from_component="source",
                from_port="out1",
                to_component="compressor",
                to_port="in1",
                fluid="air",
                mass_flow_kg_s=1,
                pressure_bar=1,
                temperature_k=300,
            ),
            ThermalConnection(
                connection_id="c2",
                from_component="compressor",
                from_port="out1",
                to_component="sink",
                to_port="in1",
                fluid="air",
                pressure_bar=5,
            ),
        ],
        source="CROSS ENGINE",
    )
    thermal = run_tespy_network(
        ThermalNetworkStudyRequest(
            study_id="cross.compressor",
            network=network,
        )
    )
    assert thermal.status == "CONVERGED"

    inlet = next(x for x in thermal.connections if x.connection_id == "c1")
    outlet = next(x for x in thermal.connections if x.connection_id == "c2")
    compressor = thermal.component_results["compressor"]
    shaft_power_kw = float(compressor["power_w"]) / 1000.0
    assert shaft_power_kw > 0

    environment = ExergyReferenceEnvironment(
        ambient_temperature_k=298.15,
        ambient_pressure_pa=101325,
        fluid="Air",
        property_backend="CoolProp 8.0.0",
        source="CROSS ENGINE DEAD STATE",
    )
    inlet_ex = calculate_physical_exergy_from_properties(
        PhysicalExergyPropertyRequest(
            state_id="compressor.in",
            state_temperature_k=float(inlet.temperature_k),
            state_pressure_pa=float(inlet.pressure_bar) * 100000.0,
            reference_environment=environment,
            mass_flow_kg_s=float(inlet.mass_flow_kg_s),
            source="TESPY STATE",
        )
    )
    outlet_ex = calculate_physical_exergy_from_properties(
        PhysicalExergyPropertyRequest(
            state_id="compressor.out",
            state_temperature_k=float(outlet.temperature_k),
            state_pressure_pa=float(outlet.pressure_bar) * 100000.0,
            reference_environment=environment,
            mass_flow_kg_s=float(outlet.mass_flow_kg_s),
            source="TESPY STATE",
        )
    )

    stream_exergy_gain_kw = (
        float(outlet_ex.exergy_rate_kw) - float(inlet_ex.exergy_rate_kw)
    )
    assert stream_exergy_gain_kw > 0
    assert stream_exergy_gain_kw < shaft_power_kw

    exergy = evaluate_component_exergy_balance(
        ExergyComponentBalanceRequest(
            component_id="compressor",
            fuel_exergy_kw=shaft_power_kw,
            product_exergy_kw=stream_exergy_gain_kw,
            loss_exergy_kw=0,
            reference_environment=environment,
            source="TESPY+COOLPROP CROSS CHECK",
        )
    )

    assert exergy.exergy_destruction_kw > 0
    assert exergy.exergy_efficiency > 0
    assert exergy.exergy_efficiency < 1
    assert (
        exergy.product_exergy_kw + exergy.exergy_destruction_kw
        == pytest.approx(exergy.fuel_exergy_kw, rel=1e-8, abs=1e-6)
    )
