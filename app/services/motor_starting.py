"""Motor starting calculations separated from inverter/BESS compatibility."""
from __future__ import annotations

import math
from collections import defaultdict

from ..platform.compatibility import CompatibilityEvidence, MotorSurgeRequirement
from ..platform.loads import (
    MotorAggregateResult, MotorModel, MotorStartEvent, MotorStartResult,
)


def _rated_current(motor: MotorModel, assumptions: list[str]) -> float:
    if motor.rated_current_a is not None:
        return motor.rated_current_a
    if motor.power_factor is None or motor.efficiency is None:
        raise ValueError(
            'rated_current_a is required unless rated power, voltage, PF and efficiency are all available'
        )
    input_kw = motor.rated_power_kw / motor.efficiency
    if motor.phase == 'SINGLE_PHASE':
        current = input_kw * 1000.0 / (motor.voltage_v * motor.power_factor)
    else:
        current = input_kw * 1000.0 / (
            math.sqrt(3.0) * motor.voltage_v * motor.power_factor
        )
    assumptions.append(
        'Rated current derived from rated shaft power / efficiency and supplied power factor.'
    )
    return current


def _starting_current(
    motor: MotorModel, rated_current: float, assumptions: list[str], warnings: list[str]
) -> float:
    if motor.starting_current_a is not None:
        return motor.starting_current_a
    if motor.starting_current_multiplier is not None:
        assumptions.append('Starting current derived from rated current × supplied starting multiplier.')
        return rated_current * motor.starting_current_multiplier
    if motor.engineering_default_multiplier is not None:
        assumptions.append(
            'Starting current derived from an explicitly sourced ENGINEERING_DEFAULT multiplier.'
        )
        warnings.append('ENGINEERING_DEFAULT_STARTING_MULTIPLIER')
        return rated_current * motor.engineering_default_multiplier
    if motor.starting_kva is not None:
        if motor.phase == 'SINGLE_PHASE':
            current = motor.starting_kva * 1000.0 / motor.voltage_v
        else:
            current = motor.starting_kva * 1000.0 / (
                math.sqrt(3.0) * motor.voltage_v
            )
        assumptions.append('Starting current derived from supplied starting kVA.')
        return current
    raise ValueError('Missing critical motor starting specification')


def _starting_kva(motor: MotorModel, current_a: float, assumptions: list[str]) -> float:
    calculated = (
        motor.voltage_v * current_a / 1000.0
        if motor.phase == 'SINGLE_PHASE'
        else math.sqrt(3.0) * motor.voltage_v * current_a / 1000.0
    )
    if motor.starting_kva is not None:
        tolerance = max(0.05, 0.02 * motor.starting_kva)
        if abs(calculated - motor.starting_kva) > tolerance:
            raise ValueError(
                'Supplied starting_kva conflicts with voltage/phase/starting current'
            )
        return motor.starting_kva
    assumptions.append('Starting kVA calculated from voltage, phase and starting current.')
    return calculated


def calculate_start(motor: MotorModel) -> MotorStartResult:
    assumptions: list[str] = []
    warnings: list[str] = []
    rated_current = _rated_current(motor, assumptions)
    starting_current = _starting_current(motor, rated_current, assumptions, warnings)
    starting_kva = _starting_kva(motor, starting_current, assumptions)
    multiplier = starting_current / rated_current
    starting_kw = motor.starting_power_kw
    if starting_kw is None and motor.starting_pf is not None:
        starting_kw = starting_kva * motor.starting_pf
        assumptions.append('Starting kW = starting kVA × supplied starting PF.')
    if starting_kw is None:
        warnings.append('STARTING_KW_UNVERIFIED_WITHOUT_STARTING_PF')
    if motor.start_duration_sec is None:
        warnings.append('START_DURATION_UNVERIFIED')
    if motor.starting_method != 'DOL' and (
        motor.starting_current_multiplier is None
        and motor.starting_current_a is None
        and motor.starting_kva is None
        and motor.engineering_default_multiplier is None
    ):
        warnings.append('STARTING_METHOD_REDUCTION_REQUIRES_EXPLICIT_DATA')
    source = motor.starting_parameter_source or motor.source
    return MotorStartResult(
        motor_id=motor.motor_id, rated_kw=motor.rated_power_kw,
        rated_current_a=rated_current, starting_current_a=starting_current,
        starting_multiplier=multiplier, starting_kva=starting_kva,
        starting_kw=starting_kw, start_duration_sec=motor.start_duration_sec,
        starting_method=motor.starting_method, phase=motor.phase,
        voltage_v=motor.voltage_v, source_type=source.source_type,
        source_reference=source.source_reference,
        verification_status=source.verification_status, confidence=source.confidence,
        assumptions=assumptions, warnings=warnings,
        simultaneous_start_group=motor.simultaneous_start_group,
        start_delay_sec=motor.start_delay_sec, sequence=motor.sequence,
        priority=motor.priority,
    )


def to_surge_requirement(result: MotorStartResult) -> MotorSurgeRequirement:
    if result.start_duration_sec is None:
        raise ValueError('Motor start duration is required for compatibility evaluation')
    starting_pf = None
    if result.starting_kw is not None and result.starting_kva > 0:
        starting_pf = result.starting_kw / result.starting_kva
    return MotorSurgeRequirement(
        motor_id=result.motor_id,
        starting_kva=result.starting_kva,
        starting_kw=result.starting_kw,
        starting_current_a=result.starting_current_a,
        voltage_v=result.voltage_v,
        duration_s=result.start_duration_sec,
        phase=result.phase,
        starting_power_factor=starting_pf,
        evidence=[CompatibilityEvidence(
            parameter_name='motor_starting_parameters',
            source_type=result.source_type,
            source_reference=result.source_reference,
            verification_status=result.verification_status,
            confidence=result.confidence,
        )],
    )


def _event(result: MotorStartResult) -> MotorStartEvent:
    if result.start_duration_sec is None:
        raise ValueError(
            f'Motor {result.motor_id} requires start_duration_sec for aggregation'
        )
    return MotorStartEvent(
        motor_id=result.motor_id, start_offset_sec=result.start_delay_sec,
        starting_kva=result.starting_kva, starting_kw=result.starting_kw,
        starting_current_a=result.starting_current_a,
        duration_sec=result.start_duration_sec, voltage_v=result.voltage_v,
        phase=result.phase, starting_method=result.starting_method,
        simultaneous_start_group=result.simultaneous_start_group,
    )


def aggregate_starts(motors: list[MotorModel]) -> MotorAggregateResult:
    if not motors:
        raise ValueError('At least one motor is required')
    results = [calculate_start(m) for m in motors]
    events = [_event(r) for r in results]
    boundaries = sorted({
        boundary
        for e in events
        for boundary in (e.start_offset_sec, e.start_offset_sec + e.duration_sec)
    })
    worst_kva = 0.0
    worst_kw: float | None = 0.0
    worst_current: float | None = 0.0
    worst_start = 0.0
    worst_group = None
    for t in boundaries[:-1] if len(boundaries) > 1 else boundaries:
        active = [
            e for e in events
            if e.start_offset_sec <= t < e.start_offset_sec + e.duration_sec
        ]
        if not active:
            continue
        kva = math.fsum(e.starting_kva for e in active)
        kw = (
            math.fsum(e.starting_kw for e in active)
            if all(e.starting_kw is not None for e in active) else None
        )
        same_electrical = len({(e.phase, e.voltage_v) for e in active}) == 1
        current = (
            math.fsum(e.starting_current_a for e in active)
            if same_electrical else None
        )
        if kva > worst_kva:
            worst_kva, worst_kw, worst_current, worst_start = kva, kw, current, t
            groups = {e.simultaneous_start_group for e in active}
            worst_group = groups.pop() if len(groups) == 1 else None
    group_peak = defaultdict(float)
    for group_name in {
        e.simultaneous_start_group for e in events if e.simultaneous_start_group
    }:
        group_events = [
            e for e in events if e.simultaneous_start_group == group_name
        ]
        group_boundaries = sorted({
            boundary
            for e in group_events
            for boundary in (e.start_offset_sec, e.start_offset_sec + e.duration_sec)
        })
        for t in group_boundaries[:-1] if len(group_boundaries) > 1 else group_boundaries:
            kva = math.fsum(
                e.starting_kva for e in group_events
                if e.start_offset_sec <= t < e.start_offset_sec + e.duration_sec
            )
            group_peak[group_name] = max(group_peak[group_name], kva)
    largest_group = max(
        group_peak.values(), default=max(e.starting_kva for e in events)
    )
    return MotorAggregateResult(
        events=events,
        largest_motor_start_kva=max(e.starting_kva for e in events),
        largest_simultaneous_group_kva=largest_group,
        worst_case_starting_kva=worst_kva,
        worst_case_starting_kw=worst_kw,
        worst_case_starting_current_a=worst_current,
        worst_case_window_start_sec=worst_start,
        simultaneous_group=worst_group,
        assumptions=[
            'Starting events are short-duration surge events and are not merged into hourly energy profiles.',
            'Apparent powers of overlapping motor starts are conservatively summed arithmetically.',
        ],
        warnings=list(dict.fromkeys(w for r in results for w in r.warnings)),
    )
