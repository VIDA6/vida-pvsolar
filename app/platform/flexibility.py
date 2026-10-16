"""Flexibility and reserve contracts.

Capacity adequacy (MW/MWh sufficiency) is intentionally separate from
flexibility adequacy (reserve headroom and ramp-rate capability).
"""
from __future__ import annotations

from datetime import datetime

from pydantic import Field, model_validator

from .energy_intelligence import NonNegative, Positive
from .models import Identifier, Model


class FlexibleResourceSeries(Model):
    resource_id: Identifier
    dispatch_mw: list[NonNegative] = Field(min_length=1, max_length=100000)
    maximum_mw: list[NonNegative] = Field(min_length=1, max_length=100000)
    minimum_mw: list[NonNegative] = Field(min_length=1, max_length=100000)
    ramp_up_mw_per_min: NonNegative | None = None
    ramp_down_mw_per_min: NonNegative | None = None
    source: str

    @model_validator(mode='after')
    def operating_bounds(self):
        if not (
            len(self.dispatch_mw)
            == len(self.maximum_mw)
            == len(self.minimum_mw)
        ):
            raise ValueError('Flexible resource chronology arrays must align')
        for dispatch, minimum, maximum in zip(
            self.dispatch_mw, self.minimum_mw, self.maximum_mw
        ):
            if minimum > maximum:
                raise ValueError('Flexible resource minimum_mw cannot exceed maximum_mw')
            if dispatch < minimum - 1e-9 or dispatch > maximum + 1e-9:
                raise ValueError('Flexible resource dispatch must lie within min/max bounds')
        return self


class FlexibilityRequest(Model):
    study_id: Identifier
    timestamps: list[datetime] = Field(min_length=2, max_length=100000)
    net_load_mw: list[NonNegative] = Field(min_length=2, max_length=100000)
    resources: list[FlexibleResourceSeries] = Field(min_length=1, max_length=10000)
    upward_reserve_requirement_mw: list[NonNegative] = Field(min_length=2, max_length=100000)
    downward_reserve_requirement_mw: list[NonNegative] = Field(min_length=2, max_length=100000)
    interval_minutes: Positive
    reserve_response_minutes: Positive | None = None
    input_source: str

    @model_validator(mode='after')
    def chronology(self):
        n = len(self.timestamps)
        if len(self.net_load_mw) != n:
            raise ValueError('net_load_mw length must match timestamps')
        if len(self.upward_reserve_requirement_mw) != n:
            raise ValueError('upward reserve requirement length must match timestamps')
        if len(self.downward_reserve_requirement_mw) != n:
            raise ValueError('downward reserve requirement length must match timestamps')
        if any(len(resource.dispatch_mw) != n for resource in self.resources):
            raise ValueError('Every flexibility resource must match timestamps')
        if any(ts.tzinfo is None or ts.utcoffset() is None for ts in self.timestamps):
            raise ValueError('Flexibility timestamps must be timezone-aware')
        if len(set(self.timestamps)) != n:
            raise ValueError('Flexibility timestamps must be unique')
        expected_seconds = float(self.interval_minutes) * 60.0
        for before, after in zip(self.timestamps, self.timestamps[1:]):
            if abs((after - before).total_seconds() - expected_seconds) > 1e-6:
                raise ValueError('Flexibility timestamps must have exact regular spacing')
        ids = [resource.resource_id for resource in self.resources]
        if len(ids) != len(set(ids)):
            raise ValueError('Duplicate flexibility resource_id')
        return self


class FlexibilityPoint(Model):
    timestamp: datetime
    net_load_mw: NonNegative
    net_load_ramp_mw_per_min: float | None = None
    upward_reserve_capability_mw: NonNegative
    downward_reserve_capability_mw: NonNegative
    upward_reserve_headroom_mw: NonNegative | None = None
    downward_reserve_footroom_mw: NonNegative | None = None
    upward_reserve_requirement_mw: NonNegative
    downward_reserve_requirement_mw: NonNegative
    upward_reserve_shortfall_mw: NonNegative
    downward_reserve_shortfall_mw: NonNegative
    upward_ramp_capability_mw_per_min: NonNegative | None = None
    downward_ramp_capability_mw_per_min: NonNegative | None = None
    upward_ramp_shortfall_mw_per_min: NonNegative | None = None
    downward_ramp_shortfall_mw_per_min: NonNegative | None = None


class FlexibilityResult(Model):
    study_id: Identifier
    periods: int = Field(gt=1, strict=True)
    interval_minutes: Positive
    points: list[FlexibilityPoint]
    reserve_shortfall_periods: int = Field(ge=0, strict=True)
    ramp_shortfall_periods: int | None = Field(default=None, ge=0)
    maximum_upward_reserve_shortfall_mw: NonNegative
    maximum_downward_reserve_shortfall_mw: NonNegative
    maximum_upward_ramp_shortfall_mw_per_min: NonNegative | None = None
    maximum_downward_ramp_shortfall_mw_per_min: NonNegative | None = None
    ramp_capability_complete: bool
    reserve_response_limited: bool = False
    reserve_response_minutes: Positive | None = None
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
