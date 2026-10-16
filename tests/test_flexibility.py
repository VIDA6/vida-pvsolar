from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.platform.flexibility import (
    FlexibleResourceSeries,
    FlexibilityRequest,
)
from app.services.flexibility import evaluate_flexibility


def times(n=3, minutes=60):
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    return [start + timedelta(minutes=minutes * i) for i in range(n)]


def resource(**updates):
    values = dict(
        resource_id='g1',
        dispatch_mw=[50, 60, 70],
        maximum_mw=[100, 100, 100],
        minimum_mw=[20, 20, 20],
        ramp_up_mw_per_min=1.0,
        ramp_down_mw_per_min=0.5,
        source='TEST FIXTURE',
    )
    values.update(updates)
    return FlexibleResourceSeries(**values)


def request(resources=None, net_load=None, up=None, down=None):
    return FlexibilityRequest(
        study_id='flex.test',
        timestamps=times(),
        net_load_mw=net_load or [80, 110, 50],
        resources=resources or [resource()],
        upward_reserve_requirement_mw=up or [30, 50, 20],
        downward_reserve_requirement_mw=down or [20, 20, 60],
        interval_minutes=60,
        input_source='TEST FIXTURE',
    )


def test_reserve_headroom_is_mw_not_ramp_rate():
    result = evaluate_flexibility(request())
    p0, p1, p2 = result.points

    assert p0.upward_reserve_capability_mw == pytest.approx(50)
    assert p0.downward_reserve_capability_mw == pytest.approx(30)
    assert p1.upward_reserve_capability_mw == pytest.approx(40)
    assert p1.upward_reserve_shortfall_mw == pytest.approx(10)
    assert p2.downward_reserve_capability_mw == pytest.approx(50)
    assert p2.downward_reserve_shortfall_mw == pytest.approx(10)
    assert result.reserve_shortfall_periods == 2


def test_net_load_ramp_is_mw_per_min_and_checked_separately():
    result = evaluate_flexibility(request())
    p1, p2 = result.points[1], result.points[2]

    # +30 MW over 60 min = +0.5 MW/min, below 1.0 MW/min capability.
    assert p1.net_load_ramp_mw_per_min == pytest.approx(0.5)
    assert p1.upward_ramp_shortfall_mw_per_min == 0

    # -60 MW over 60 min = -1 MW/min against 0.5 MW/min downward ramp.
    assert p2.net_load_ramp_mw_per_min == pytest.approx(-1.0)
    assert p2.downward_ramp_shortfall_mw_per_min == pytest.approx(0.5)
    assert result.ramp_shortfall_periods == 1
    assert result.maximum_downward_ramp_shortfall_mw_per_min == pytest.approx(0.5)


def test_missing_ramp_rate_remains_unknown_not_zero():
    result = evaluate_flexibility(
        request(
            resources=[
                resource(ramp_up_mw_per_min=None, ramp_down_mw_per_min=None)
            ]
        )
    )

    assert result.ramp_capability_complete is False
    assert result.ramp_shortfall_periods is None
    assert result.maximum_upward_ramp_shortfall_mw_per_min is None
    assert result.points[1].upward_ramp_capability_mw_per_min is None
    assert result.points[1].upward_ramp_shortfall_mw_per_min is None
    assert 'RAMP_CAPABILITY_INCOMPLETE' in result.warnings


def test_multiple_resource_ramp_capability_sums_rates_not_headroom():
    result = evaluate_flexibility(
        request(
            resources=[
                resource(resource_id='g1'),
                resource(
                    resource_id='g2',
                    dispatch_mw=[10, 10, 10],
                    maximum_mw=[20, 20, 20],
                    minimum_mw=[0, 0, 0],
                    ramp_up_mw_per_min=0.25,
                    ramp_down_mw_per_min=0.25,
                ),
            ],
            net_load=[80, 155, 50],
        )
    )

    assert result.points[1].upward_ramp_capability_mw_per_min == pytest.approx(1.25)
    # +75 MW / 60 min = 1.25 MW/min, exactly covered.
    assert result.points[1].upward_ramp_shortfall_mw_per_min == pytest.approx(0)


def test_resource_dispatch_must_remain_within_operating_bounds():
    with pytest.raises(ValidationError, match='dispatch must lie within'):
        resource(dispatch_mw=[110, 60, 70])


def test_flexibility_chronology_requires_exact_interval():
    bad_times = [
        datetime(2026, 1, 1, tzinfo=timezone.utc),
        datetime(2026, 1, 1, 2, tzinfo=timezone.utc),
    ]
    with pytest.raises(ValidationError, match='exact regular spacing'):
        FlexibilityRequest(
            study_id='bad',
            timestamps=bad_times,
            net_load_mw=[1, 2],
            resources=[
                FlexibleResourceSeries(
                    resource_id='g',
                    dispatch_mw=[1, 1],
                    maximum_mw=[2, 2],
                    minimum_mw=[0, 0],
                    ramp_up_mw_per_min=1,
                    ramp_down_mw_per_min=1,
                    source='fixture',
                )
            ],
            upward_reserve_requirement_mw=[0, 0],
            downward_reserve_requirement_mw=[0, 0],
            interval_minutes=60,
            input_source='fixture',
        )

def test_reserve_response_window_limits_deliverable_mw_per_resource():
    base = request()
    limited = base.model_copy(update={'reserve_response_minutes': 10})
    result = evaluate_flexibility(limited)
    p0 = result.points[0]

    # Raw upward headroom = 100 - 50 = 50 MW, but 1 MW/min for 10 min
    # makes only 10 MW deliverable within the reserve response window.
    assert p0.upward_reserve_headroom_mw == pytest.approx(50)
    assert p0.upward_reserve_capability_mw == pytest.approx(10)

    # Raw downward footroom = 50 - 20 = 30 MW, but 0.5 MW/min for 10 min
    # makes only 5 MW deliverable.
    assert p0.downward_reserve_footroom_mw == pytest.approx(30)
    assert p0.downward_reserve_capability_mw == pytest.approx(5)

    assert p0.upward_reserve_shortfall_mw == pytest.approx(20)
    assert p0.downward_reserve_shortfall_mw == pytest.approx(15)
    assert result.reserve_response_limited is True
    assert result.reserve_response_minutes == pytest.approx(10)
    assert 'RESERVE_CAPABILITY_RESPONSE_WINDOW_LIMITED' in result.warnings


def test_response_limited_reserve_requires_complete_ramp_data():
    base = request(
        resources=[
            resource(
                ramp_up_mw_per_min=None,
                ramp_down_mw_per_min=None,
            )
        ]
    )
    limited = base.model_copy(update={'reserve_response_minutes': 10})
    with pytest.raises(
        ValueError,
        match='RESERVE_RESPONSE_RAMP_DATA_INCOMPLETE',
    ):
        evaluate_flexibility(limited)


def test_response_limited_reserve_is_summed_after_each_resource_is_limited():
    result = evaluate_flexibility(
        request(
            resources=[
                resource(
                    resource_id='g1',
                    dispatch_mw=[99, 99, 99],
                    maximum_mw=[100, 100, 100],
                    minimum_mw=[0, 0, 0],
                    ramp_up_mw_per_min=10,
                    ramp_down_mw_per_min=10,
                ),
                resource(
                    resource_id='g2',
                    dispatch_mw=[0, 0, 0],
                    maximum_mw=[100, 100, 100],
                    minimum_mw=[0, 0, 0],
                    ramp_up_mw_per_min=0.1,
                    ramp_down_mw_per_min=0.1,
                ),
            ],
            up=[20, 20, 20],
            down=[0, 0, 0],
        ).model_copy(update={'reserve_response_minutes': 10})
    )

    # g1: min(1 MW headroom, 100 MW ramp-deliverable) = 1 MW
    # g2: min(100 MW headroom, 1 MW ramp-deliverable) = 1 MW
    # Aggregate deliverable reserve must therefore be 2 MW, not
    # min(total headroom=101, total ramp capability=101)=101 MW.
    assert result.points[0].upward_reserve_headroom_mw == pytest.approx(101)
    assert result.points[0].upward_reserve_capability_mw == pytest.approx(2)
    assert result.points[0].upward_reserve_shortfall_mw == pytest.approx(18)

