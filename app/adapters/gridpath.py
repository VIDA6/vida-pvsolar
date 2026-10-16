"""GridPath adapter foundation.

The adapter converts Vida-native dispatch/UC contracts into normalized records
that can later be written to GridPath scenario inputs by a dedicated runner.
It deliberately does not import, install, execute, or expose GridPath's internal
database schema as a Vida domain model.
"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import Field

from ..platform.dispatch import ScreeningDispatchRequest, UnitCommitmentRequest
from ..platform.models import Model


class GridPathAdapterBundle(Model):
    adapter: Literal['gridpath'] = 'gridpath'
    adapter_version: Literal['foundation_v1'] = 'foundation_v1'
    source_commit: str = 'ee1d064f31fd898a18aedd7fc8b870deb6025d88'
    source_license: Literal['Apache-2.0'] = 'Apache-2.0'
    executable: bool = False
    model_kind: Literal['PRODUCTION_COST_SCREENING', 'UNIT_COMMITMENT']
    project_records: list[dict[str, Any]]
    operational_records: list[dict[str, Any]]
    availability_records: list[dict[str, Any]]
    load_records: list[dict[str, Any]]
    reserve_records: list[dict[str, Any]] = Field(default_factory=list)
    fuel_records: list[dict[str, Any]] = Field(default_factory=list)
    external_requirements: list[str] = Field(
        default_factory=lambda: ['GridPath', 'Pyomo', 'compatible optimization solver']
    )
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


def _portfolio_map(request: ScreeningDispatchRequest | UnitCommitmentRequest):
    portfolio = request.portfolio
    if portfolio is None:
        raise ValueError('GridPath adapter foundation requires an EnergyAssetPortfolio')
    return {asset.asset_id: asset for asset in portfolio.assets}


def _base_project_records(
    request: ScreeningDispatchRequest | UnitCommitmentRequest,
    *,
    operational_type: str,
) -> list[dict[str, Any]]:
    by_id = _portfolio_map(request)
    generators = request.generators
    records: list[dict[str, Any]] = []
    for generator in generators:
        asset = by_id[generator.asset_id]
        records.append(
            {
                'asset_id': asset.asset_id,
                'plant_id': asset.plant_id,
                'unit_id': asset.unit_id,
                'technology': asset.technology,
                'fuel': asset.fuel,
                'installed_capacity_mw': float(asset.installed_capacity_mw),
                'operational_type': operational_type,
                'region': asset.region,
            }
        )
    return records


def _availability_records(
    request: ScreeningDispatchRequest | UnitCommitmentRequest,
) -> list[dict[str, Any]]:
    by_id = _portfolio_map(request)
    records: list[dict[str, Any]] = []
    for generator in request.generators:
        installed = float(by_id[generator.asset_id].installed_capacity_mw)
        for index, (timestamp, available_mw) in enumerate(
            zip(request.timestamps, generator.available_mw)
        ):
            value = float(available_mw)
            fraction = 0.0 if installed == 0 else value / installed
            if fraction > 1.0 + 1e-9:
                raise ValueError(
                    f'GridPath availability exceeds installed capacity for {generator.asset_id}'
                )
            records.append(
                {
                    'asset_id': generator.asset_id,
                    'timepoint_index': index,
                    'timestamp': timestamp.isoformat(),
                    'available_mw': value,
                    'availability_fraction': min(max(fraction, 0.0), 1.0),
                }
            )
    return records


def _load_records(
    request: ScreeningDispatchRequest | UnitCommitmentRequest,
) -> list[dict[str, Any]]:
    return [
        {
            'timepoint_index': index,
            'timestamp': timestamp.isoformat(),
            'load_mw': float(load_mw),
            'timestep_hours': float(request.timestep_hours),
        }
        for index, (timestamp, load_mw) in enumerate(
            zip(request.timestamps, request.load_mw)
        )
    ]


def _fuel_records(
    request: ScreeningDispatchRequest | UnitCommitmentRequest,
) -> list[dict[str, Any]]:
    by_id = _portfolio_map(request)
    records: list[dict[str, Any]] = []
    for generator in request.generators:
        asset = by_id[generator.asset_id]
        if asset.fuel is None:
            continue
        records.append(
            {
                'asset_id': asset.asset_id,
                'fuel': asset.fuel,
                'heat_rate_mmbtu_per_mwh': (
                    None
                    if asset.heat_rate_mmbtu_per_mwh is None
                    else float(asset.heat_rate_mmbtu_per_mwh)
                ),
            }
        )
    return records


def build_gridpath_screening_bundle(
    request: ScreeningDispatchRequest,
) -> GridPathAdapterBundle:
    by_id = _portfolio_map(request)
    operational_records: list[dict[str, Any]] = []
    warnings: list[str] = []
    for generator in request.generators:
        asset = by_id[generator.asset_id]
        operational_records.append(
            {
                'asset_id': generator.asset_id,
                'dispatch_mode': generator.dispatch_mode,
                'marginal_cost_per_mwh': float(generator.marginal_cost_per_mwh),
                'minimum_stable_mw': (
                    None if asset.minimum_load_mw is None else float(asset.minimum_load_mw)
                ),
                'ramp_up_mw_per_min': (
                    None if asset.ramp_up_mw_per_min is None else float(asset.ramp_up_mw_per_min)
                ),
                'ramp_down_mw_per_min': (
                    None if asset.ramp_down_mw_per_min is None else float(asset.ramp_down_mw_per_min)
                ),
            }
        )
        if any(
            value is not None
            for value in (
                asset.minimum_up_time_hours,
                asset.minimum_down_time_hours,
                asset.startup_time_minutes,
            )
        ):
            warnings.append('SCREENING_REQUEST_CONTAINS_UC_METADATA_NOT_ENFORCED')

    return GridPathAdapterBundle(
        model_kind='PRODUCTION_COST_SCREENING',
        project_records=_base_project_records(request, operational_type='gen_simple'),
        operational_records=operational_records,
        availability_records=_availability_records(request),
        load_records=_load_records(request),
        fuel_records=_fuel_records(request),
        warnings=sorted(set(warnings)),
        limitations=[
            'Foundation export only; no GridPath files, database, Pyomo model, or solver are executed.',
            'GridPath-specific scenario IDs and database keys are intentionally not Vida domain fields.',
            'Screening mode does not create binary commitment decisions.',
        ],
    )


def build_gridpath_unit_commitment_bundle(
    request: UnitCommitmentRequest,
) -> GridPathAdapterBundle:
    by_id = _portfolio_map(request)
    operational_records: list[dict[str, Any]] = []
    for generator in request.generators:
        asset = by_id[generator.asset_id]
        installed = float(asset.installed_capacity_mw)
        minimum_fraction = (
            0.0
            if installed == 0
            else float(generator.minimum_stable_mw) / installed
        )
        operational_records.append(
            {
                'asset_id': generator.asset_id,
                'operational_type': 'gen_commit_bin',
                'marginal_cost_per_mwh': float(generator.marginal_cost_per_mwh),
                'variable_om_per_mwh': float(generator.variable_om_per_mwh),
                'no_load_cost_per_hour': float(generator.no_load_cost_per_hour),
                'startup_cost': float(generator.startup_cost),
                'shutdown_cost': float(generator.shutdown_cost),
                'minimum_stable_mw': float(generator.minimum_stable_mw),
                'minimum_stable_fraction': minimum_fraction,
                'ramp_up_mw_per_min': (
                    None
                    if generator.ramp_up_mw_per_min is None
                    else float(generator.ramp_up_mw_per_min)
                ),
                'ramp_down_mw_per_min': (
                    None
                    if generator.ramp_down_mw_per_min is None
                    else float(generator.ramp_down_mw_per_min)
                ),
                'minimum_up_time_hours': float(generator.minimum_up_time_hours),
                'minimum_down_time_hours': float(generator.minimum_down_time_hours),
                'startup_time_minutes': float(generator.startup_time_minutes),
                'initial_committed': generator.initial_committed,
                'initial_dispatch_mw': float(generator.initial_dispatch_mw),
                'initial_state_duration_hours': float(generator.initial_state_duration_hours),
                'can_provide_spinning_reserve': generator.can_provide_spinning_reserve,
                'can_provide_load_following_up': generator.can_provide_load_following_up,
                'can_provide_load_following_down': generator.can_provide_load_following_down,
            }
        )

    reserve_records = [
        {
            'reserve_type': reserve.reserve_type,
            'required_mw': [float(v) for v in reserve.required_mw],
        }
        for reserve in request.reserves
    ]

    return GridPathAdapterBundle(
        model_kind='UNIT_COMMITMENT',
        project_records=_base_project_records(request, operational_type='gen_commit_bin'),
        operational_records=operational_records,
        availability_records=_availability_records(request),
        load_records=_load_records(request),
        reserve_records=reserve_records,
        fuel_records=_fuel_records(request),
        limitations=[
            'Foundation export only; no GridPath files, database, Pyomo model, or solver are executed.',
            'The bundle preserves Vida units and IDs; a later writer must perform explicit GridPath table conversion.',
            'Heat-rate curves, startup types/trajectories, transmission and storage UC mappings are not yet exported.',
            'Reserve requirements are preserved by type but are not optimized by this foundation.',
        ],
    )
