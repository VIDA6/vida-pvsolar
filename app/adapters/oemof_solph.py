"""oemof-solph single-year capacity-expansion runtime adapter.

Vida's planning schema remains canonical. The validated runtime subset is
intentionally narrower than the full planning contract:
- one full UTC calendar year of hourly chronology,
- power-only existing/candidate assets plus candidate storage,
- directional inter-regional transfer capacity and expansion,
- no policy constraints,
- no multi-year construction/retirement optimization,
- HiGHS continuous LP execution.

The narrow boundary is deliberate: current Vida planning inputs do not yet
carry year-indexed demand/candidate data or complete storage operating data.
"""
from __future__ import annotations

import calendar
from datetime import datetime, timedelta, timezone
import importlib
import importlib.metadata
import importlib.util
import math
from typing import Any, Literal
import warnings

from pydantic import Field

from ..platform.models import Model
from ..platform.planning import (
    CapacityBuildDecision,
    CapacityExpansionRequest,
    CapacityExpansionResult,
    RetirementDecision,
)


class OemofSolphPlanningPayload(Model):
    adapter: Literal["oemof-solph"] = "oemof-solph"
    adapter_version: Literal["single_year_runtime_v2"] = "single_year_runtime_v2"
    source_license: Literal["MIT"] = "MIT"
    executable: bool
    buses: list[dict[str, Any]]
    existing_assets: list[dict[str, Any]]
    investments: list[dict[str, Any]]
    demands: list[dict[str, Any]]
    transfers: list[dict[str, Any]]
    policy_constraints: list[dict[str, Any]]
    economics: dict[str, Any]
    run_options: dict[str, Any]
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


def oemof_solph_dependency_available() -> bool:
    if importlib.util.find_spec("oemof") is None:
        return False
    return importlib.util.find_spec("oemof.solph") is not None


def oemof_solph_runtime_available() -> bool:
    if not oemof_solph_dependency_available():
        return False
    if importlib.util.find_spec("highspy") is None:
        return False
    try:
        # Importing pyomo.environ registers solver plugins before SolverFactory
        # is queried. Importing pyomo.opt alone is insufficient on a fresh
        # interpreter and can falsely report HiGHS as unavailable.
        importlib.import_module("pyomo.environ")
        solver_factory = importlib.import_module("pyomo.opt").SolverFactory
        return bool(solver_factory("highs").available(False))
    except Exception:
        return False


def _carrier_name(value: Any) -> str:
    return str(getattr(value, "value", value))


def build_oemof_solph_planning_payload(
    request: CapacityExpansionRequest,
) -> OemofSolphPlanningPayload:
    buses = sorted(
        {
            (d.region, _carrier_name(d.carrier))
            for d in request.demand
        }
        | {
            (a.region, _carrier_name(a.carrier))
            for a in request.existing_assets
        }
        | {
            (a.region, _carrier_name(a.carrier))
            for a in request.candidate_assets
        }
        | {
            (transfer.from_region, _carrier_name(transfer.carrier))
            for transfer in request.transfers
        }
        | {
            (transfer.to_region, _carrier_name(transfer.carrier))
            for transfer in request.transfers
        }
    )
    runtime_available = oemof_solph_runtime_available()
    payload_warnings: list[str] = []
    if not runtime_available:
        payload_warnings.append("OEMOF_SOLPH_HIGHS_RUNTIME_UNAVAILABLE")

    return OemofSolphPlanningPayload(
        executable=runtime_available,
        buses=[
            {"region": region, "carrier": carrier, "balanced": True}
            for region, carrier in buses
        ],
        existing_assets=[
            {
                "asset_id": asset.asset_id,
                "technology": asset.technology,
                "region": asset.region,
                "carrier": _carrier_name(asset.carrier),
                "nominal_capacity_mw": float(asset.capacity_mw),
                "energy_capacity_mwh": asset.energy_capacity_mwh,
                "efficiency": asset.efficiency,
                "availability_fraction": asset.availability_fraction,
                "availability_profile": asset.availability_profile,
                "variable_cost_per_mwh": float(asset.variable_opex_per_mwh),
                "fixed_cost_per_mw_year": float(
                    asset.fixed_opex_per_mw_year
                ),
                "retirement_year": asset.retirement_year,
            }
            for asset in request.existing_assets
        ],
        investments=[
            {
                "candidate_id": asset.candidate_id,
                "technology": asset.technology,
                "region": asset.region,
                "carrier": _carrier_name(asset.carrier),
                "maximum_new_capacity_mw": float(
                    asset.maximum_new_capacity_mw
                ),
                "maximum_new_energy_capacity_mwh": (
                    asset.maximum_new_energy_capacity_mwh
                ),
                "capex_per_mw": float(asset.capex_per_mw),
                "capex_per_mwh": asset.capex_per_mwh,
                "variable_cost_per_mwh": float(
                    asset.variable_opex_per_mwh
                ),
                "fixed_cost_per_mw_year": float(
                    asset.fixed_opex_per_mw_year
                ),
                "fuel_cost_per_mwh_fuel": asset.fuel_cost_per_mwh_fuel,
                "efficiency": asset.efficiency,
                "storage_charge_efficiency": asset.storage_charge_efficiency,
                "storage_discharge_efficiency": asset.storage_discharge_efficiency,
                "storage_soc_min": asset.storage_soc_min,
                "storage_soc_max": asset.storage_soc_max,
                "storage_initial_soc": asset.storage_initial_soc,
                "storage_loss_rate_per_hour": asset.storage_loss_rate_per_hour,
                "storage_terminal_policy": asset.storage_terminal_policy,
                "availability_fraction": asset.availability_fraction,
                "availability_profile": asset.availability_profile,
                "lifetime_years": float(asset.lifetime_years),
                "construction_time_years": float(
                    asset.construction_time_years
                ),
            }
            for asset in request.candidate_assets
        ],
        demands=[
            {
                "demand_id": demand.demand_id,
                "region": demand.region,
                "carrier": _carrier_name(demand.carrier),
                "timestamps": [ts.isoformat() for ts in demand.timestamps],
                "demand_mw": [float(v) for v in demand.demand_mw],
            }
            for demand in request.demand
        ],
        transfers=[transfer.model_dump(mode="json") for transfer in request.transfers],
        policy_constraints=[
            constraint.model_dump(mode="json")
            for constraint in request.policy_constraints
        ],
        economics={
            "currency": request.currency,
            "discount_rate": float(request.discount_rate),
            "planning_start_year": request.planning_start_year,
            "planning_end_year": request.planning_end_year,
        },
        run_options={
            "runtime_scope": "SINGLE_YEAR_FULL_HOURLY_UTC_POWER_ONLY",
            "solver": "highs",
        },
        warnings=payload_warnings,
        limitations=[
            "Validated runtime is single-year, full-hourly UTC, power-only capacity expansion.",
            "Candidate CAPEX is converted to an equivalent annual cost using asset "
            "lifetime and the explicit Vida discount rate; fixed OPEX is added on "
            "an annual per-MW basis.",
            "Existing fixed OPEX is added to the reported annual system objective "
            "outside the solver because it is a constant and does not change the optimum.",
            "Fuel cost is converted to output-MWh variable cost only when explicit "
            "efficiency is supplied.",
            "Candidate storage investment is validated only for symmetric charge/discharge MW, independent MWh investment, explicit charge/discharge efficiencies, SOC bounds, hourly loss rate and EQUAL_INITIAL terminal policy.",
            "Directional transfer capacity/expansion is supported with explicit efficiency, variable OPEX and annualized expansion CAPEX. Existing storage, storage availability derates, policy constraints, construction lead times and multi-year optimization remain fail-closed.",
            "No unserved-energy slack is inserted. An undersized portfolio returns "
            "INFEASIBLE rather than silently assigning a VOLL.",
            "Availability profiles are explicit per-unit upper bounds aligned to "
            "the demand chronology. No renewable profile is invented.",
            "This annual deterministic planning solve is not a resource-adequacy, "
            "ELCC or probabilistic reliability calculation.",
        ],
    )


def _scope_rejection(request: CapacityExpansionRequest) -> str | None:
    if request.planning_start_year != request.planning_end_year:
        return "MULTI_YEAR_RUNTIME_NOT_VALIDATED"
    if request.policy_constraints:
        return "POLICY_CONSTRAINT_RUNTIME_NOT_VALIDATED"
    if any(
        asset.energy_capacity_mwh is not None
        for asset in request.existing_assets
    ):
        return "EXISTING_STORAGE_RUNTIME_NOT_VALIDATED"
    for asset in request.candidate_assets:
        if asset.maximum_new_energy_capacity_mwh is None:
            continue
        required_storage = (
            asset.storage_charge_efficiency,
            asset.storage_discharge_efficiency,
            asset.storage_soc_min,
            asset.storage_soc_max,
            asset.storage_initial_soc,
            asset.storage_loss_rate_per_hour,
            asset.storage_terminal_policy,
        )
        if any(value is None for value in required_storage):
            return (
                "STORAGE_OPERATING_PARAMETERS_REQUIRED:"
                f"{asset.candidate_id}"
            )
        if (
            asset.availability_fraction is not None
            or asset.availability_profile is not None
        ):
            return (
                "STORAGE_AVAILABILITY_RUNTIME_NOT_VALIDATED:"
                f"{asset.candidate_id}"
            )
    if any(
        float(asset.construction_time_years) > 0
        for asset in request.candidate_assets
    ):
        return "CONSTRUCTION_LEAD_TIME_RUNTIME_NOT_VALIDATED"

    year = request.planning_start_year
    timestamps = request.demand[0].timestamps
    expected_hours = 8784 if calendar.isleap(year) else 8760
    if len(timestamps) != expected_hours:
        return "FULL_CALENDAR_YEAR_HOURLY_CHRONOLOGY_REQUIRED"
    if any(ts.utcoffset() != timedelta(0) for ts in timestamps):
        return "UTC_CHRONOLOGY_REQUIRED"
    start = datetime(year, 1, 1, tzinfo=timezone.utc)
    end = datetime(year + 1, 1, 1, tzinfo=timezone.utc) - timedelta(hours=1)
    if timestamps[0] != start or timestamps[-1] != end:
        return "FULL_CALENDAR_YEAR_BOUNDARIES_REQUIRED"
    if any(
        b - a != timedelta(hours=1)
        for a, b in zip(timestamps, timestamps[1:])
    ):
        return "REGULAR_HOURLY_CHRONOLOGY_REQUIRED"

    for candidate in request.candidate_assets:
        if (
            candidate.fuel_cost_per_mwh_fuel is not None
            and (
                candidate.efficiency is None
                or float(candidate.efficiency) <= 0
            )
        ):
            return f"EFFICIENCY_REQUIRED_FOR_FUEL_COST:{candidate.candidate_id}"
    return None


def _version_string() -> str | None:
    try:
        return (
            f"oemof.solph={importlib.metadata.version('oemof.solph')};"
            f"highspy={importlib.metadata.version('highspy')}"
        )
    except Exception:
        return None


def _out_of_scope(
    request: CapacityExpansionRequest,
    code: str,
) -> CapacityExpansionResult:
    payload = build_oemof_solph_planning_payload(request)
    return CapacityExpansionResult(
        study_id=request.study_id,
        solver="oemof.solph/HiGHS",
        solver_version=_version_string(),
        status="OUT_OF_SCOPE",
        planning_year=(
            request.planning_start_year
            if request.planning_start_year == request.planning_end_year
            else None
        ),
        objective_system_cost=None,
        objective_cost_basis=None,
        source=request.input_source,
        warnings=[code],
        limitations=payload.limitations,
    )


def _availability(asset: Any) -> float | list[float]:
    if asset.availability_profile is not None:
        return [float(value) for value in asset.availability_profile]
    if asset.availability_fraction is not None:
        return float(asset.availability_fraction)
    return 1.0


def _candidate_variable_cost(candidate: Any) -> float:
    cost = float(candidate.variable_opex_per_mwh)
    if candidate.fuel_cost_per_mwh_fuel is not None:
        cost += (
            float(candidate.fuel_cost_per_mwh_fuel)
            / float(candidate.efficiency)
        )
    return cost


def _annualized_candidate_cost(
    candidate: Any,
    discount_rate: float,
) -> float:
    capex = float(candidate.capex_per_mw)
    lifetime = float(candidate.lifetime_years)
    if discount_rate == 0:
        annualized_capex = capex / lifetime
    else:
        economics = importlib.import_module("oemof.tools.economics")
        annualized_capex = float(
            economics.annuity(
                capex=capex,
                n=lifetime,
                wacc=discount_rate,
            )
        )
    return annualized_capex + float(candidate.fixed_opex_per_mw_year)


def _annualized_candidate_energy_cost(
    candidate: Any,
    discount_rate: float,
) -> float:
    if candidate.capex_per_mwh is None:
        raise ValueError("Storage candidate capex_per_mwh is required")
    capex = float(candidate.capex_per_mwh)
    lifetime = float(candidate.lifetime_years)
    if discount_rate == 0:
        return capex / lifetime
    economics = importlib.import_module("oemof.tools.economics")
    return float(
        economics.annuity(
            capex=capex,
            n=lifetime,
            wacc=discount_rate,
        )
    )


def _annualized_transfer_cost(transfer: Any, discount_rate: float) -> float:
    if float(transfer.maximum_new_capacity_mw) <= 0:
        return 0.0
    if transfer.capex_per_mw is None or transfer.lifetime_years is None:
        raise ValueError('Transfer expansion requires capex_per_mw and lifetime_years')
    capex = float(transfer.capex_per_mw)
    lifetime = float(transfer.lifetime_years)
    if discount_rate == 0:
        annualized_capex = capex / lifetime
    else:
        economics = importlib.import_module('oemof.tools.economics')
        annualized_capex = float(
            economics.annuity(capex=capex, n=lifetime, wacc=discount_rate)
        )
    return annualized_capex + float(transfer.fixed_opex_per_mw_year)


def _sum_dispatch_mwh(model: Any, source: Any, bus: Any) -> float:
    return math.fsum(
        float(model.flow[source, bus, t].value or 0.0)
        * float(model.timeincrement[t])
        for t in model.TIMESTEPS
    )


def run_oemof_solph_planning(
    request: CapacityExpansionRequest,
) -> CapacityExpansionResult:
    if not oemof_solph_dependency_available():
        raise RuntimeError("OEMOF_SOLPH_DEPENDENCY_UNAVAILABLE")
    if not oemof_solph_runtime_available():
        raise RuntimeError("OEMOF_SOLPH_HIGHS_RUNTIME_UNAVAILABLE")

    rejected = _scope_rejection(request)
    if rejected is not None:
        return _out_of_scope(request, rejected)

    solph = importlib.import_module("oemof.solph")
    pandas = importlib.import_module("pandas")
    payload = build_oemof_solph_planning_payload(request)
    year = request.planning_start_year

    timeindex = pandas.DatetimeIndex(request.demand[0].timestamps)
    energy_system = solph.EnergySystem(
        timeindex=timeindex,
        infer_last_interval=True,
    )

    bus_keys = {
        (d.region, _carrier_name(d.carrier))
        for d in request.demand
    }
    bus_keys |= {
        (a.region, _carrier_name(a.carrier))
        for a in request.existing_assets
    }
    bus_keys |= {
        (a.region, _carrier_name(a.carrier))
        for a in request.candidate_assets
    }
    bus_keys |= {
        (transfer.from_region, _carrier_name(transfer.carrier))
        for transfer in request.transfers
    }
    bus_keys |= {
        (transfer.to_region, _carrier_name(transfer.carrier))
        for transfer in request.transfers
    }
    buses = {
        key: solph.Bus(label=f"{key[0]}:{key[1]}")
        for key in sorted(bus_keys)
    }
    energy_system.add(*buses.values())

    retirements: list[RetirementDecision] = []
    active_existing: list[Any] = []
    existing_objects: dict[str, tuple[Any, Any]] = {}
    existing_fixed_opex = 0.0

    for asset in request.existing_assets:
        if asset.retirement_year is not None and asset.retirement_year <= year:
            retirements.append(
                RetirementDecision(
                    asset_id=asset.asset_id,
                    retirement_year=asset.retirement_year,
                )
            )
            continue
        bus = buses[(asset.region, _carrier_name(asset.carrier))]
        source = solph.components.Source(
            label=asset.asset_id,
            outputs={
                bus: solph.Flow(
                    nominal_capacity=float(asset.capacity_mw),
                    max=_availability(asset),
                    variable_costs=float(asset.variable_opex_per_mwh),
                )
            },
        )
        energy_system.add(source)
        active_existing.append(asset)
        existing_objects[asset.asset_id] = (source, bus)
        existing_fixed_opex += (
            float(asset.fixed_opex_per_mw_year)
            * float(asset.capacity_mw)
        )

    existing_transfer_objects: dict[str, tuple[Any, Any, Any]] = {}
    transfer_investment_objects: dict[str, tuple[Any, Any, Any]] = {}
    annualized_transfer_costs: dict[str, float] = {}
    existing_transfer_fixed_opex = 0.0
    for transfer in request.transfers:
        carrier = _carrier_name(transfer.carrier)
        from_bus = buses[(transfer.from_region, carrier)]
        to_bus = buses[(transfer.to_region, carrier)]
        conversion = {to_bus: float(transfer.efficiency)}
        if float(transfer.existing_capacity_mw) > 0:
            existing_link = solph.components.Converter(
                label=f'{transfer.transfer_id}:existing',
                inputs={from_bus: solph.Flow()},
                outputs={
                    to_bus: solph.Flow(
                        nominal_capacity=float(transfer.existing_capacity_mw),
                        variable_costs=float(transfer.variable_opex_per_mwh),
                    )
                },
                conversion_factors=conversion,
            )
            energy_system.add(existing_link)
            existing_transfer_objects[transfer.transfer_id] = (
                existing_link,
                from_bus,
                to_bus,
            )
            existing_transfer_fixed_opex += (
                float(transfer.fixed_opex_per_mw_year)
                * float(transfer.existing_capacity_mw)
            )
        if float(transfer.maximum_new_capacity_mw) > 0:
            annualized_transfer_cost = _annualized_transfer_cost(
                transfer,
                float(request.discount_rate),
            )
            annualized_transfer_costs[transfer.transfer_id] = annualized_transfer_cost
            investment_link = solph.components.Converter(
                label=f'{transfer.transfer_id}:expansion',
                inputs={from_bus: solph.Flow()},
                outputs={
                    to_bus: solph.Flow(
                        nominal_capacity=solph.Investment(
                            ep_costs=annualized_transfer_cost,
                            maximum=float(transfer.maximum_new_capacity_mw),
                        ),
                        variable_costs=float(transfer.variable_opex_per_mwh),
                    )
                },
                conversion_factors=conversion,
            )
            energy_system.add(investment_link)
            transfer_investment_objects[transfer.transfer_id] = (
                investment_link,
                from_bus,
                to_bus,
            )

    candidate_objects: dict[str, tuple[Any, Any]] = {}
    storage_objects: dict[str, tuple[Any, Any]] = {}
    annualized_costs: dict[str, float] = {}
    annualized_energy_costs: dict[str, float] = {}
    for candidate in request.candidate_assets:
        bus = buses[(candidate.region, _carrier_name(candidate.carrier))]
        annualized_cost = _annualized_candidate_cost(
            candidate,
            float(request.discount_rate),
        )
        annualized_costs[candidate.candidate_id] = annualized_cost

        if candidate.maximum_new_energy_capacity_mwh is None:
            source = solph.components.Source(
                label=candidate.candidate_id,
                outputs={
                    bus: solph.Flow(
                        nominal_capacity=solph.Investment(
                            ep_costs=annualized_cost,
                            maximum=float(candidate.maximum_new_capacity_mw),
                        ),
                        max=_availability(candidate),
                        variable_costs=_candidate_variable_cost(candidate),
                    )
                },
            )
            energy_system.add(source)
            candidate_objects[candidate.candidate_id] = (source, bus)
            continue

        annualized_energy_cost = _annualized_candidate_energy_cost(
            candidate,
            float(request.discount_rate),
        )
        annualized_energy_costs[candidate.candidate_id] = annualized_energy_cost
        storage = solph.components.GenericStorage(
            label=candidate.candidate_id,
            nominal_capacity=solph.Investment(
                ep_costs=annualized_energy_cost,
                maximum=float(candidate.maximum_new_energy_capacity_mwh),
            ),
            inputs={
                bus: solph.Flow(
                    nominal_capacity=solph.Investment(
                        ep_costs=0.0,
                        maximum=float(candidate.maximum_new_capacity_mw),
                    )
                )
            },
            outputs={
                bus: solph.Flow(
                    nominal_capacity=solph.Investment(
                        ep_costs=annualized_cost,
                        maximum=float(candidate.maximum_new_capacity_mw),
                    ),
                    variable_costs=float(candidate.variable_opex_per_mwh),
                )
            },
            invest_relation_input_output=1.0,
            initial_storage_level=float(candidate.storage_initial_soc),
            min_storage_level=float(candidate.storage_soc_min),
            max_storage_level=float(candidate.storage_soc_max),
            balanced=True,
            loss_rate=float(candidate.storage_loss_rate_per_hour),
            inflow_conversion_factor=float(candidate.storage_charge_efficiency),
            outflow_conversion_factor=float(candidate.storage_discharge_efficiency),
        )
        energy_system.add(storage)
        storage_objects[candidate.candidate_id] = (storage, bus)

    for demand in request.demand:
        bus = buses[(demand.region, _carrier_name(demand.carrier))]
        sink = solph.components.Sink(
            label=demand.demand_id,
            inputs={
                bus: solph.Flow(
                    fix=[float(value) for value in demand.demand_mw],
                    nominal_capacity=1.0,
                )
            },
        )
        energy_system.add(sink)

    try:
        model = solph.Model(energy_system)
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            model.solve(
                solver="highs",
                allow_nonoptimal=True,
                solve_kwargs={"tee": False},
            )
        solver_warning_text = [str(item.message) for item in caught]
    except Exception as exc:
        return CapacityExpansionResult(
            study_id=request.study_id,
            solver="oemof.solph/HiGHS",
            solver_version=_version_string(),
            status="SOLVER_FAILED",
            planning_year=year,
            modeled_hours=float(len(timeindex)),
            objective_system_cost=None,
            objective_cost_basis=None,
            source=request.input_source,
            warnings=[
                f"OEMOF_SOLPH_SOLVER_FAILED:{exc.__class__.__name__}:{exc}"
            ],
            limitations=payload.limitations,
        )

    termination = str(
        model.solver_results.get("termination_condition", "unknown")
    )
    if termination != "optimal":
        status = "INFEASIBLE" if "infeasible" in termination.lower() else "SOLVER_FAILED"
        return CapacityExpansionResult(
            study_id=request.study_id,
            solver="oemof.solph/HiGHS",
            solver_version=_version_string(),
            status=status,
            planning_year=year,
            modeled_hours=float(
                math.fsum(float(model.timeincrement[t]) for t in model.TIMESTEPS)
            ),
            objective_system_cost=None,
            objective_cost_basis=None,
            retirements=retirements,
            annualized_transfer_cost_per_mw=annualized_transfer_costs,
            annualized_candidate_cost_per_mw=annualized_costs,
            annualized_candidate_energy_cost_per_mwh=annualized_energy_costs,
            solver_metadata={
                "termination_condition": termination,
                "wallclock_time_s": model.solver_results.get("wallclock_time"),
                "single_year_runtime": True,
            },
            source=request.input_source,
            warnings=[
                f"OEMOF_SOLPH_TERMINATION:{termination}",
                *solver_warning_text,
            ],
            limitations=payload.limitations,
        )

    builds: list[CapacityBuildDecision] = []
    for candidate_id, (source, bus) in candidate_objects.items():
        value = float(
            model.InvestmentFlowBlock.invest[source, bus, 0].value or 0.0
        )
        if value > 1e-9:
            builds.append(
                CapacityBuildDecision(
                    candidate_id=candidate_id,
                    build_year=year,
                    new_capacity_mw=value,
                )
            )

    for candidate_id, (storage, bus) in storage_objects.items():
        power_out = float(
            model.InvestmentFlowBlock.invest[storage, bus, 0].value or 0.0
        )
        power_in = float(
            model.InvestmentFlowBlock.invest[bus, storage, 0].value or 0.0
        )
        energy_value = float(
            model.GenericInvestmentStorageBlock.invest[storage, 0].value
            or 0.0
        )
        if abs(power_in - power_out) > 1e-7:
            raise RuntimeError(
                f"STORAGE_POWER_INVESTMENT_RELATION_FAILED:{candidate_id}"
            )
        if power_out > 1e-9 or energy_value > 1e-9:
            builds.append(
                CapacityBuildDecision(
                    candidate_id=candidate_id,
                    build_year=year,
                    new_capacity_mw=power_out,
                    new_energy_capacity_mwh=energy_value,
                )
            )

    transfer_builds: dict[str, float] = {}
    transfer_energy: dict[str, float] = {}
    for transfer_id, (link, _from_bus, to_bus) in transfer_investment_objects.items():
        value = float(
            model.InvestmentFlowBlock.invest[link, to_bus, 0].value or 0.0
        )
        if value > 1e-9:
            transfer_builds[transfer_id] = value
        transfer_energy[transfer_id] = _sum_dispatch_mwh(model, link, to_bus)
    for transfer_id, (link, _from_bus, to_bus) in existing_transfer_objects.items():
        transfer_energy[transfer_id] = transfer_energy.get(transfer_id, 0.0) + _sum_dispatch_mwh(
            model, link, to_bus
        )

    dispatch_energy: dict[str, float] = {}
    for asset_id, (source, bus) in existing_objects.items():
        dispatch_energy[asset_id] = _sum_dispatch_mwh(
            model, source, bus
        )
    for candidate_id, (source, bus) in candidate_objects.items():
        dispatch_energy[candidate_id] = _sum_dispatch_mwh(
            model, source, bus
        )

    storage_charge_energy: dict[str, float] = {}
    storage_discharge_energy: dict[str, float] = {}
    storage_final_soc: dict[str, float] = {}
    final_timepoint = list(model.TIMEPOINTS)[-1]
    for candidate_id, (storage, bus) in storage_objects.items():
        charge = math.fsum(
            float(model.flow[bus, storage, t].value or 0.0)
            * float(model.timeincrement[t])
            for t in model.TIMESTEPS
        )
        discharge = math.fsum(
            float(model.flow[storage, bus, t].value or 0.0)
            * float(model.timeincrement[t])
            for t in model.TIMESTEPS
        )
        final_soc = float(
            model.GenericInvestmentStorageBlock.storage_content[
                storage, final_timepoint
            ].value
            or 0.0
        )
        storage_charge_energy[candidate_id] = charge
        storage_discharge_energy[candidate_id] = discharge
        storage_final_soc[candidate_id] = final_soc
        dispatch_energy[candidate_id] = discharge

    modeled_hours = float(
        math.fsum(float(model.timeincrement[t]) for t in model.TIMESTEPS)
    )
    modeled_demand = math.fsum(
        math.fsum(float(value) for value in series.demand_mw)
        for series in request.demand
    )
    solver_objective = float(model.objective())
    total_objective = (
        solver_objective
        + existing_fixed_opex
        + existing_transfer_fixed_opex
    )

    return CapacityExpansionResult(
        study_id=request.study_id,
        solver="oemof.solph/HiGHS",
        solver_version=_version_string(),
        status="OPTIMAL",
        planning_year=year,
        modeled_hours=modeled_hours,
        objective_system_cost=total_objective,
        objective_cost_basis=(
            (
                "ANNUALIZED_SINGLE_YEAR_WITH_STORAGE_AND_TRANSFERS: candidate power CAPEX annuity "
                "+ storage energy CAPEX annuity + transfer expansion CAPEX annuity + fixed/variable "
                "OPEX + chronological variable/fuel costs"
                if storage_objects
                else
                "ANNUALIZED_SINGLE_YEAR_WITH_TRANSFERS: candidate CAPEX annuity + transfer expansion "
                "CAPEX annuity + fixed/variable OPEX + chronological variable/fuel costs"
            )
            if request.transfers
            else (
                "ANNUALIZED_SINGLE_YEAR: candidate CAPEX annuity + candidate fixed "
                "OPEX + chronological variable/fuel costs + existing fixed OPEX"
                if not storage_objects
                else
                "ANNUALIZED_SINGLE_YEAR_WITH_STORAGE: candidate power CAPEX annuity "
                "+ storage energy CAPEX annuity + candidate fixed OPEX + chronological "
                "variable costs + existing fixed OPEX"
            )
        ),
        builds=sorted(builds, key=lambda item: item.candidate_id),
        retirements=sorted(
            retirements,
            key=lambda item: (item.retirement_year, item.asset_id),
        ),
        transfer_builds_mw=transfer_builds,
        transfer_energy_mwh=transfer_energy,
        annualized_transfer_cost_per_mw=annualized_transfer_costs,
        dispatch_energy_mwh=dispatch_energy,
        annualized_candidate_cost_per_mw=annualized_costs,
        annualized_candidate_energy_cost_per_mwh=annualized_energy_costs,
        storage_charge_energy_mwh=storage_charge_energy,
        storage_discharge_energy_mwh=storage_discharge_energy,
        storage_final_soc_mwh=storage_final_soc,
        reliability_metrics={},
        solver_metadata={
            "termination_condition": termination,
            "wallclock_time_s": model.solver_results.get("wallclock_time"),
            "modeled_hours": modeled_hours,
            "modeled_demand_mwh": modeled_demand,
            "existing_fixed_opex_added_outside_solver": existing_fixed_opex,
            "existing_transfer_fixed_opex_added_outside_solver": existing_transfer_fixed_opex,
            "transfer_count": len(request.transfers),
            "transfer_expansion_count": len(transfer_investment_objects),
            "storage_candidate_count": len(storage_objects),
            "single_year_runtime": True,
        },
        source=request.input_source,
        warnings=solver_warning_text,
        limitations=payload.limitations,
    )
