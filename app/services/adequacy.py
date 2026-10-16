"""Deterministic chronological resource-adequacy core.

This implementation is Vida-owned. PRAS is used only as a validation/reference
boundary; no PRAS code is executed or copied here.
"""
from __future__ import annotations

import math
from functools import lru_cache
from zoneinfo import ZoneInfo

from ..platform.adequacy import (
    AdequacyPoint,
    AdequacySupplySeries,
    DeterministicAdequacyRequest,
    DeterministicAdequacyResult,
    StorageAdequacyPoint,
    StorageAdequacyRequest,
    StorageAdequacyResult,
    ProbabilisticAdequacyPoint,
    ProbabilisticAdequacyRequest,
    ProbabilisticAdequacyResult,
)
from ..platform.energy_intelligence import summarize_capacity


def _event_count(shortfalls: list[float]) -> int:
    count = 0
    active = False
    for value in shortfalls:
        if value > 0:
            if not active:
                count += 1
                active = True
        else:
            active = False
    return count


def evaluate_deterministic_adequacy(
    request: DeterministicAdequacyRequest,
) -> DeterministicAdequacyResult:
    """Evaluate one explicit chronological supply/load trace.

    LOLE is the count of shortfall event-periods for this deterministic trace.
    EUE equals the trace's unserved energy. These are not probabilistic
    expectations and no forced-outage sampling or capacity credit is inferred.
    """

    n = len(request.timestamps)
    supply_total = [
        math.fsum(series.available_mw[i] for series in request.supply)
        for i in range(n)
    ]

    deficits: list[float] = []
    points: list[AdequacyPoint] = []
    for timestamp, load, supply in zip(request.timestamps, request.load_mw, supply_total):
        raw_deficit = max(float(load) - float(supply), 0.0)
        deficit = 0.0 if raw_deficit <= request.shortfall_tolerance_mw else raw_deficit
        deficits.append(deficit)
        points.append(
            AdequacyPoint(
                timestamp=timestamp,
                load_mw=load,
                supply_mw=supply,
                deficit_mw=deficit,
            )
        )

    shortfall_periods = sum(value > 0 for value in deficits)
    energy_deficit_mwh = math.fsum(deficits) * request.timestep_hours
    peak_deficit_mw = max(deficits, default=0.0)
    peak_load_mw = max(request.load_mw)
    peak_index = request.load_mw.index(peak_load_mw)
    coincident_supply = supply_total[peak_index]
    peak_margin = coincident_supply - peak_load_mw

    local_zone = ZoneInfo(request.timezone)
    shortfall_days = {
        timestamp.astimezone(local_zone).date()
        for timestamp, deficit in zip(request.timestamps, deficits)
        if deficit > 0
    }

    warnings: list[str] = []
    firm_capacity_gap_mw: float | None = None
    if request.portfolio is not None:
        summary = summarize_capacity(request.portfolio)
        if summary.firm_capacity_complete:
            firm_capacity_gap_mw = max(
                peak_load_mw - summary.known_firm_capacity_mw,
                0.0,
            )
        else:
            warnings.append('FIRM_CAPACITY_INCOMPLETE')
        if any(
            asset.forced_outage_rate is not None
            for asset in request.portfolio.assets
        ):
            warnings.append('FORCED_OUTAGE_RATE_NOT_SAMPLED_IN_DETERMINISTIC_MODE')
        explicit_supply_ids = {series.asset_id for series in request.supply}
        if any(
            asset.asset_kind == 'STORAGE' and asset.asset_id not in explicit_supply_ids
            for asset in request.portfolio.assets
        ):
            warnings.append('STORAGE_CHRONOLOGY_REQUIRES_EXPLICIT_SUPPLY_SERIES')

    limitations = [
        'Single deterministic chronology; not a Monte Carlo expectation.',
        'LOLE is reported in event-periods at the supplied timestep resolution.',
        'EUE equals deterministic unserved energy for this trace.',
        'No ELCC/capacity-credit inference is performed.',
        'No transmission deliverability constraint is modeled in this core.',
    ]

    return DeterministicAdequacyResult(
        study_id=request.study_id,
        scenario_id=request.scenario_id,
        timestep_hours=request.timestep_hours,
        periods=n,
        peak_load_mw=peak_load_mw,
        coincident_supply_at_peak_mw=coincident_supply,
        peak_capacity_margin_mw=peak_margin,
        peak_deficit_mw=peak_deficit_mw,
        energy_deficit_mwh=energy_deficit_mwh,
        eue_mwh=energy_deficit_mwh,
        lole_event_periods=float(shortfall_periods),
        lolp_fraction=shortfall_periods / n,
        lold_days=len(shortfall_days),
        adequacy_event_count=_event_count(deficits),
        deficit_duration_hours=shortfall_periods * request.timestep_hours,
        firm_capacity_gap_mw=firm_capacity_gap_mw,
        points=points,
        warnings=warnings,
        limitations=limitations,
    )


def evaluate_storage_adequacy(request: StorageAdequacyRequest) -> StorageAdequacyResult:
    """Dispatch one explicit storage asset against deterministic residual load.

    Storage charges only from otherwise-unused system surplus and discharges only
    into system shortfall. The algorithm is intentionally deterministic and
    greedy; it does not optimize prices, reserves, transmission, or future value.
    """

    base = request.base
    storage = request.storage
    before = evaluate_deterministic_adequacy(base)
    dt = float(base.timestep_hours)
    effective_capacity = float(storage.effective_energy_capacity_mwh)
    energy = float(storage.initial_soc) * effective_capacity
    initial_energy = energy
    minimum_energy = float(storage.soc_min) * effective_capacity
    maximum_energy = float(storage.soc_max) * effective_capacity

    base_supply = [
        math.fsum(series.available_mw[i] for series in base.supply)
        for i in range(len(base.timestamps))
    ]

    points: list[StorageAdequacyPoint] = []
    discharge_mw: list[float] = []
    total_charge_input = 0.0
    total_discharge_output = 0.0
    total_conversion_loss = 0.0

    for timestamp, load_mw, supply_mw, available in zip(
        base.timestamps,
        base.load_mw,
        base_supply,
        storage.availability,
    ):
        surplus_mw = max(float(supply_mw) - float(load_mw), 0.0)
        deficit_mw = max(float(load_mw) - float(supply_mw), 0.0)
        charge_input_mwh = 0.0
        discharge_output_mwh = 0.0

        if available:
            max_charge_input_mwh = float(storage.charge_capacity_mw) * dt
            charge_input_mwh = min(
                surplus_mw * dt,
                max_charge_input_mwh,
                max(0.0, maximum_energy - energy) / float(storage.charge_efficiency),
            )
            energy += charge_input_mwh * float(storage.charge_efficiency)

            max_discharge_output_mwh = float(storage.discharge_capacity_mw) * dt
            discharge_output_mwh = min(
                deficit_mw * dt,
                max_discharge_output_mwh,
                max(0.0, energy - minimum_energy) * float(storage.discharge_efficiency),
            )
            energy -= discharge_output_mwh / float(storage.discharge_efficiency)
            # Bound tiny IEEE-754 drift at the physical storage limits.
            energy = min(max(energy, minimum_energy), maximum_energy)

        total_charge_input += charge_input_mwh
        total_discharge_output += discharge_output_mwh
        total_conversion_loss += (
            charge_input_mwh * (1.0 - float(storage.charge_efficiency))
            + discharge_output_mwh
            * (1.0 / float(storage.discharge_efficiency) - 1.0)
        )
        discharge_mw.append(discharge_output_mwh / dt)
        points.append(
            StorageAdequacyPoint(
                timestamp=timestamp,
                available=available,
                base_surplus_mw=surplus_mw,
                base_deficit_mw=deficit_mw,
                charge_input_mwh=charge_input_mwh,
                discharge_output_mwh=discharge_output_mwh,
                stored_energy_mwh=energy,
                soc=(energy / effective_capacity),
            )
        )

    post_supply = [
        AdequacySupplySeries(
            asset_id=series.asset_id,
            available_mw=series.available_mw,
            source=series.source,
        )
        for series in base.supply
    ]
    post_supply.append(
        AdequacySupplySeries(
            asset_id=storage.asset_id,
            available_mw=discharge_mw,
            source=f'storage dispatch: {storage.source}',
        )
    )
    after_request = DeterministicAdequacyRequest(
        study_id=base.study_id,
        scenario_id=base.scenario_id,
        timestamps=base.timestamps,
        load_mw=base.load_mw,
        supply=post_supply,
        timestep_hours=base.timestep_hours,
        timezone=base.timezone,
        time_basis=base.time_basis,
        shortfall_tolerance_mw=base.shortfall_tolerance_mw,
        portfolio=base.portfolio,
        input_source=base.input_source,
    )
    after = evaluate_deterministic_adequacy(after_request)

    warnings: list[str] = []
    if storage.capacity_retention_fraction < 1.0:
        warnings.append('STORAGE_CAPACITY_RETENTION_DERATE_APPLIED')
    if not all(storage.availability):
        warnings.append('STORAGE_UNAVAILABLE_DURING_ONE_OR_MORE_INTERVALS')

    avoided = max(before.energy_deficit_mwh - after.energy_deficit_mwh, 0.0)
    return StorageAdequacyResult(
        study_id=base.study_id,
        scenario_id=base.scenario_id,
        storage_asset_id=storage.asset_id,
        before_storage=before,
        after_storage=after,
        storage_points=points,
        initial_stored_energy_mwh=initial_energy,
        final_stored_energy_mwh=energy,
        charged_energy_input_mwh=total_charge_input,
        discharged_energy_output_mwh=total_discharge_output,
        conversion_loss_mwh=total_conversion_loss,
        avoided_unserved_energy_mwh=avoided,
        warnings=warnings,
        limitations=[
            'Single storage asset per run; no hidden multi-storage dispatch ordering.',
            'Greedy surplus-charge/shortfall-discharge logic; no look-ahead optimization.',
            'No grid charging, reserve market, transmission constraint or price dispatch.',
            'Availability is explicit Boolean chronology; forced-outage probabilities are not sampled.',
            'Capacity retention is caller-supplied; no electrochemical degradation model is inferred.',
        ],
    )


@lru_cache(maxsize=4096)
def _stochastic_capacity_state_distribution(
    stochastic_assets: tuple[tuple[float, float], ...],
    max_capacity_states: int,
) -> tuple[tuple[float, float], ...]:
    """Exact independent two-state stochastic supply distribution.

    Identical capacity states collapse naturally in the dictionary convolution.
    The cache avoids rebuilding an unchanged stochastic fleet distribution for
    every chronological period. A hard state-count guard fails closed for very
    heterogeneous fleets instead of allowing uncontrolled memory growth.
    """

    states: dict[float, float] = {0.0: 1.0}
    for capacity_mw, forced_outage_rate in stochastic_assets:
        q = float(forced_outage_rate)
        p_up = 1.0 - q
        next_states: dict[float, float] = {}
        for supply_mw, probability in states.items():
            down_key = round(supply_mw, 9)
            up_key = round(supply_mw + float(capacity_mw), 9)
            next_states[down_key] = next_states.get(down_key, 0.0) + probability * q
            next_states[up_key] = next_states.get(up_key, 0.0) + probability * p_up
        if len(next_states) > max_capacity_states:
            raise ValueError(
                'Exact capacity-state adequacy exceeds max_capacity_states; '
                'use a validated sampling/external-solver path for this heterogeneous fleet'
            )
        states = next_states
    total = math.fsum(states.values())
    if not math.isfinite(total) or total <= 0:
        raise ValueError('Invalid capacity-state probability distribution')
    return tuple(
        (supply, probability / total)
        for supply, probability in sorted(states.items())
    )


def evaluate_probabilistic_adequacy(
    request: ProbabilisticAdequacyRequest,
) -> ProbabilisticAdequacyResult:
    """Exact independent capacity-state adequacy with bounded state growth.

    Each asset's forced_outage_rate is interpreted as its probability of being
    unavailable in each event-period. This is a non-sequential model: it does
    not infer failure/repair transition rates or outage persistence. Repeated
    stochastic fleet states are cached across chronology periods.
    """

    base = request.base
    assert base.portfolio is not None
    by_id = {asset.asset_id: asset for asset in base.portfolio.assets}

    stochastic_ids = {
        series.asset_id
        for series in base.supply
        if (
            by_id[series.asset_id].forced_outage_rate is not None
            and by_id[series.asset_id].forced_outage_rate > 0
        )
    }

    points: list[ProbabilisticAdequacyPoint] = []
    expected_lole = 0.0
    expected_eue = 0.0
    max_expected_unserved = 0.0
    max_lolp = 0.0

    for i, (timestamp, load_mw) in enumerate(zip(base.timestamps, base.load_mw)):
        deterministic_supply = 0.0
        stochastic_assets: list[tuple[float, float]] = []
        expected_supply = 0.0

        for series in base.supply:
            capacity = float(series.available_mw[i])
            asset = by_id[series.asset_id]
            q = float(asset.forced_outage_rate or 0.0)
            if series.asset_id in stochastic_ids:
                stochastic_assets.append((capacity, q))
                expected_supply += capacity * (1.0 - q)
            else:
                deterministic_supply += capacity
                expected_supply += capacity

        stochastic_key = tuple(sorted(stochastic_assets))
        states = _stochastic_capacity_state_distribution(
            stochastic_key,
            request.max_capacity_states,
        )

        lolp = 0.0
        expected_unserved = 0.0
        threshold = float(base.shortfall_tolerance_mw)
        for stochastic_supply_mw, probability in states:
            supply_mw = deterministic_supply + stochastic_supply_mw
            deficit = max(float(load_mw) - supply_mw, 0.0)
            if deficit > threshold:
                lolp += probability
                expected_unserved += deficit * probability

        lolp = min(max(lolp, 0.0), 1.0)
        expected_lole += lolp
        expected_eue += expected_unserved * float(base.timestep_hours)
        max_expected_unserved = max(max_expected_unserved, expected_unserved)
        max_lolp = max(max_lolp, lolp)
        points.append(
            ProbabilisticAdequacyPoint(
                timestamp=timestamp,
                load_mw=load_mw,
                expected_available_supply_mw=expected_supply,
                expected_unserved_mw=expected_unserved,
                lolp_fraction=min(max(lolp, 0.0), 1.0),
                capacity_state_count=len(states),
            )
        )

    periods = len(base.timestamps)
    warnings: list[str] = []
    if not stochastic_ids:
        warnings.append('NO_POSITIVE_FOR_ASSETS; result collapses to deterministic capacity')

    return ProbabilisticAdequacyResult(
        study_id=base.study_id,
        scenario_id=base.scenario_id,
        periods=periods,
        timestep_hours=base.timestep_hours,
        stochastic_asset_count=len(stochastic_ids),
        expected_lole_event_periods=expected_lole,
        expected_unserved_energy_mwh=expected_eue,
        expected_eue_mwh=expected_eue,
        mean_lolp_fraction=expected_lole / periods,
        maximum_period_lolp_fraction=max_lolp,
        maximum_expected_unserved_mw=max_expected_unserved,
        points=points,
        warnings=warnings,
        limitations=[
            'Independent two-state capacity-state model; not sequential Monte Carlo.',
            'forced_outage_rate is interpreted as per-period unavailability probability.',
            'Failure and repair transition rates, outage persistence and common-mode failures are not inferred.',
            'Renewable chronology is deterministic unless explicitly represented by another validated uncertainty model.',
            'Storage adequacy is evaluated separately through explicit SOC chronology.',
            'Exact convolution collapses identical capacity states and caches repeated stochastic fleet states across periods.',
            'Highly heterogeneous fleets fail closed when max_capacity_states is exceeded; no Monte Carlo approximation is silently substituted.',
        ],
    )
