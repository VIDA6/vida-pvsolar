"""Vida-owned reserve and ramp flexibility screening."""
from __future__ import annotations

import math

from ..platform.flexibility import (
    FlexibilityPoint,
    FlexibilityRequest,
    FlexibilityResult,
)


def evaluate_flexibility(request: FlexibilityRequest) -> FlexibilityResult:
    ramp_complete = all(
        resource.ramp_up_mw_per_min is not None
        and resource.ramp_down_mw_per_min is not None
        for resource in request.resources
    )
    up_ramp_cap = (
        math.fsum(float(r.ramp_up_mw_per_min) for r in request.resources)
        if ramp_complete
        else None
    )
    down_ramp_cap = (
        math.fsum(float(r.ramp_down_mw_per_min) for r in request.resources)
        if ramp_complete
        else None
    )

    response_window = (
        None
        if request.reserve_response_minutes is None
        else float(request.reserve_response_minutes)
    )
    if response_window is not None and not ramp_complete:
        raise ValueError(
            "RESERVE_RESPONSE_RAMP_DATA_INCOMPLETE: response-limited reserve "
            "requires ramp_up_mw_per_min and ramp_down_mw_per_min for every resource"
        )

    points: list[FlexibilityPoint] = []
    reserve_shortfall_periods = 0
    ramp_shortfall_periods = 0 if ramp_complete else None
    max_up_reserve = 0.0
    max_down_reserve = 0.0
    max_up_ramp = 0.0 if ramp_complete else None
    max_down_ramp = 0.0 if ramp_complete else None

    for i, timestamp in enumerate(request.timestamps):
        raw_up_headroom_by_resource = [
            float(resource.maximum_mw[i]) - float(resource.dispatch_mw[i])
            for resource in request.resources
        ]
        raw_down_footroom_by_resource = [
            float(resource.dispatch_mw[i]) - float(resource.minimum_mw[i])
            for resource in request.resources
        ]
        raw_up_headroom = math.fsum(raw_up_headroom_by_resource)
        raw_down_footroom = math.fsum(raw_down_footroom_by_resource)

        if response_window is None:
            up_reserve = raw_up_headroom
            down_reserve = raw_down_footroom
        else:
            up_reserve = math.fsum(
                min(
                    headroom,
                    float(resource.ramp_up_mw_per_min) * response_window,
                )
                for resource, headroom in zip(
                    request.resources,
                    raw_up_headroom_by_resource,
                )
            )
            down_reserve = math.fsum(
                min(
                    footroom,
                    float(resource.ramp_down_mw_per_min) * response_window,
                )
                for resource, footroom in zip(
                    request.resources,
                    raw_down_footroom_by_resource,
                )
            )

        up_req = float(request.upward_reserve_requirement_mw[i])
        down_req = float(request.downward_reserve_requirement_mw[i])
        up_short = max(up_req - up_reserve, 0.0)
        down_short = max(down_req - down_reserve, 0.0)

        if up_short > 0 or down_short > 0:
            reserve_shortfall_periods += 1
        max_up_reserve = max(max_up_reserve, up_short)
        max_down_reserve = max(max_down_reserve, down_short)

        net_ramp = None
        up_ramp_short = None
        down_ramp_short = None
        if i > 0:
            net_ramp = (
                float(request.net_load_mw[i])
                - float(request.net_load_mw[i - 1])
            ) / float(request.interval_minutes)
            if ramp_complete:
                if net_ramp >= 0:
                    up_ramp_short = max(net_ramp - float(up_ramp_cap), 0.0)
                    down_ramp_short = 0.0
                else:
                    up_ramp_short = 0.0
                    down_ramp_short = max(
                        -net_ramp - float(down_ramp_cap),
                        0.0,
                    )
                if up_ramp_short > 0 or down_ramp_short > 0:
                    ramp_shortfall_periods += 1
                max_up_ramp = max(float(max_up_ramp), up_ramp_short)
                max_down_ramp = max(float(max_down_ramp), down_ramp_short)

        points.append(
            FlexibilityPoint(
                timestamp=timestamp,
                net_load_mw=request.net_load_mw[i],
                net_load_ramp_mw_per_min=net_ramp,
                upward_reserve_capability_mw=up_reserve,
                downward_reserve_capability_mw=down_reserve,
                upward_reserve_headroom_mw=raw_up_headroom,
                downward_reserve_footroom_mw=raw_down_footroom,
                upward_reserve_requirement_mw=up_req,
                downward_reserve_requirement_mw=down_req,
                upward_reserve_shortfall_mw=up_short,
                downward_reserve_shortfall_mw=down_short,
                upward_ramp_capability_mw_per_min=up_ramp_cap,
                downward_ramp_capability_mw_per_min=down_ramp_cap,
                upward_ramp_shortfall_mw_per_min=up_ramp_short,
                downward_ramp_shortfall_mw_per_min=down_ramp_short,
            )
        )

    warnings: list[str] = []
    if not ramp_complete:
        warnings.append("RAMP_CAPABILITY_INCOMPLETE")
    if response_window is not None:
        warnings.append("RESERVE_CAPABILITY_RESPONSE_WINDOW_LIMITED")

    return FlexibilityResult(
        study_id=request.study_id,
        periods=len(request.timestamps),
        interval_minutes=request.interval_minutes,
        points=points,
        reserve_shortfall_periods=reserve_shortfall_periods,
        ramp_shortfall_periods=ramp_shortfall_periods,
        maximum_upward_reserve_shortfall_mw=max_up_reserve,
        maximum_downward_reserve_shortfall_mw=max_down_reserve,
        maximum_upward_ramp_shortfall_mw_per_min=max_up_ramp,
        maximum_downward_ramp_shortfall_mw_per_min=max_down_ramp,
        ramp_capability_complete=ramp_complete,
        reserve_response_limited=response_window is not None,
        reserve_response_minutes=request.reserve_response_minutes,
        warnings=warnings,
        limitations=[
            "Reserve capability is MW and raw headroom/footroom is retained separately from ramp-rate capability.",
            "When reserve_response_minutes is provided, deliverable reserve is limited per resource by min(headroom, ramp_rate * response_window).",
            "Ramp capability is MW/min and is evaluated separately from reserve MW.",
            "No startup trajectory, minimum up/down state, transmission deliverability or reserve product duration beyond the optional response window is inferred.",
            "Storage energy/SOC feasibility must be supplied by a chronological storage/dispatch model before storage reserve is claimed.",
        ],
    )
