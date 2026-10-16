"""Vida-native chronological screening dispatch.

This is not unit commitment. It provides a deterministic merit-order screening
baseline while a future GridPath adapter remains behind the ProductionCostSolver
boundary.
"""
from __future__ import annotations

import math

from ..platform.dispatch import (
    DispatchPoint,
    ScreeningDispatchRequest,
    ScreeningDispatchResult,
)


def run_screening_dispatch(
    request: ScreeningDispatchRequest,
) -> ScreeningDispatchResult:
    dt = float(request.timestep_hours)
    by_asset = {g.asset_id: g for g in request.generators}
    portfolio_assets = (
        {asset.asset_id: asset for asset in request.portfolio.assets}
        if request.portfolio is not None
        else {}
    )

    generation_mwh = {g.asset_id: 0.0 for g in request.generators}
    fuel_burn = {
        g.asset_id: 0.0
        for g in request.generators
        if (
            g.asset_id in portfolio_assets
            and portfolio_assets[g.asset_id].heat_rate_mmbtu_per_mwh is not None
        )
    }
    points: list[DispatchPoint] = []
    total_unserved_mwh = 0.0
    total_curtailment_mwh = 0.0
    variable_cost = 0.0
    unserved_cost = 0.0

    must_take = sorted(
        (g for g in request.generators if g.dispatch_mode == 'MUST_TAKE'),
        key=lambda g: g.asset_id,
    )
    dispatchable = sorted(
        (g for g in request.generators if g.dispatch_mode == 'DISPATCHABLE'),
        key=lambda g: (g.marginal_cost_per_mwh, g.asset_id),
    )

    fuel_assets = [
        asset
        for asset in portfolio_assets.values()
        if asset.asset_id in by_asset and asset.fuel is not None
    ]
    fuel_burn_complete = all(
        asset.heat_rate_mmbtu_per_mwh is not None
        for asset in fuel_assets
    )

    for i, (timestamp, load_mw) in enumerate(
        zip(request.timestamps, request.load_mw)
    ):
        load = float(load_mw)
        remaining = load
        period_dispatch = {g.asset_id: 0.0 for g in request.generators}
        period_curtailment = 0.0
        period_cost = 0.0
        period_fuel: dict[str, float] = {}

        must_take_available = math.fsum(
            float(g.available_mw[i]) for g in must_take
        )
        if must_take_available > 0:
            served_by_must_take = min(remaining, must_take_available)
            ratio = served_by_must_take / must_take_available
            for g in must_take:
                dispatched = float(g.available_mw[i]) * ratio
                period_dispatch[g.asset_id] = dispatched
                energy_mwh = dispatched * dt
                generation_mwh[g.asset_id] += energy_mwh
                period_cost += energy_mwh * float(g.marginal_cost_per_mwh)
                asset = portfolio_assets.get(g.asset_id)
                if asset is not None and asset.heat_rate_mmbtu_per_mwh is not None:
                    burn = energy_mwh * float(asset.heat_rate_mmbtu_per_mwh)
                    period_fuel[g.asset_id] = burn
                    fuel_burn[g.asset_id] = fuel_burn.get(g.asset_id, 0.0) + burn
            remaining -= served_by_must_take
            period_curtailment = must_take_available - served_by_must_take

        for g in dispatchable:
            if remaining <= 1e-12:
                break
            dispatched = min(float(g.available_mw[i]), remaining)
            if dispatched <= 0:
                continue
            period_dispatch[g.asset_id] = dispatched
            energy_mwh = dispatched * dt
            generation_mwh[g.asset_id] += energy_mwh
            period_cost += energy_mwh * float(g.marginal_cost_per_mwh)
            asset = portfolio_assets.get(g.asset_id)
            if asset is not None and asset.heat_rate_mmbtu_per_mwh is not None:
                burn = energy_mwh * float(asset.heat_rate_mmbtu_per_mwh)
                period_fuel[g.asset_id] = burn
                fuel_burn[g.asset_id] = fuel_burn.get(g.asset_id, 0.0) + burn
            remaining -= dispatched

        unserved_mw = max(remaining, 0.0)
        unserved_mwh = unserved_mw * dt
        period_unserved_cost = (
            unserved_mwh * float(request.unserved_energy_penalty_per_mwh)
        )
        total_unserved_mwh += unserved_mwh
        total_curtailment_mwh += period_curtailment * dt
        variable_cost += period_cost
        unserved_cost += period_unserved_cost

        points.append(
            DispatchPoint(
                timestamp=timestamp,
                load_mw=load,
                dispatch_mw_by_asset=period_dispatch,
                must_take_curtailment_mw=period_curtailment,
                unserved_mw=unserved_mw,
                production_cost=period_cost + period_unserved_cost,
                fuel_burn_mmbtu_by_asset=period_fuel,
                fuel_burn_complete=fuel_burn_complete,
            )
        )

    warnings: list[str] = []
    if request.portfolio is None:
        warnings.append('PORTFOLIO_NOT_SUPPLIED; fuel/constraint metadata not reconciled')
    else:
        if any(
            asset.minimum_load_mw is not None
            or asset.ramp_up_mw_per_min is not None
            or asset.ramp_down_mw_per_min is not None
            or asset.minimum_up_time_hours is not None
            or asset.minimum_down_time_hours is not None
            or asset.startup_time_minutes is not None
            for asset in portfolio_assets.values()
            if asset.asset_id in by_asset
        ):
            warnings.append('UNIT_COMMITMENT_OR_RAMP_CONSTRAINTS_NOT_ENFORCED')
        if not fuel_burn_complete:
            warnings.append('FUEL_BURN_INCOMPLETE')

    load_energy = math.fsum(float(v) for v in request.load_mw) * dt
    total_generation = math.fsum(generation_mwh.values())

    return ScreeningDispatchResult(
        study_id=request.study_id,
        scenario_id=request.scenario_id,
        currency=request.currency,
        timestep_hours=request.timestep_hours,
        periods=len(request.timestamps),
        generation_mwh_by_asset=generation_mwh,
        total_generation_mwh=total_generation,
        load_energy_mwh=load_energy,
        unserved_energy_mwh=total_unserved_mwh,
        must_take_curtailment_mwh=total_curtailment_mwh,
        variable_production_cost=variable_cost,
        unserved_energy_cost=unserved_cost,
        total_screening_cost=variable_cost + unserved_cost,
        fuel_burn_mmbtu_by_asset=fuel_burn,
        fuel_burn_complete=fuel_burn_complete,
        points=points,
        warnings=warnings,
        limitations=[
            'Screening economic dispatch only; no binary unit commitment.',
            'Minimum stable load, startup/shutdown, minimum up/down and ramp constraints are not enforced.',
            'No reserve, transmission, storage, hydro-energy-budget or emissions constraint is optimized.',
            'MUST_TAKE excess is curtailed proportionally across must-take assets.',
            'Marginal costs and unserved-energy penalty are caller-supplied; no tariff or fuel price is invented.',
            'GridPath remains an external future solver boundary and is not executed by this method.',
        ],
    )
