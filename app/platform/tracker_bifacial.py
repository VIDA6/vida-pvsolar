"""Typed tracker and bifacial irradiance contracts."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field, model_validator

from .models import Fraction, Model, Positive


class SingleAxisTrackerInput(Model):
    apparent_zenith_deg: float = Field(ge=0, le=180)
    solar_azimuth_deg: float = Field(ge=0, lt=360)
    axis_tilt_deg: float = Field(default=0, ge=-90, le=90)
    axis_azimuth_deg: float = Field(default=0, ge=0, lt=360)
    max_angle_deg: float = Field(default=90, gt=0, le=180)
    backtrack: bool = True
    gcr: float = Field(default=2 / 7, gt=0, le=1)
    cross_axis_tilt_deg: float = Field(default=0, ge=-90, le=90)


class BifacialIrradianceInput(Model):
    surface_tilt_deg: float = Field(ge=0, le=180)
    surface_azimuth_deg: float = Field(ge=0, lt=360)
    solar_zenith_deg: float = Field(ge=0, le=180)
    solar_azimuth_deg: float = Field(ge=0, lt=360)
    gcr: float = Field(gt=0, le=1)
    row_center_height_m: Positive
    pitch_m: Positive
    ghi_w_m2: float = Field(ge=0)
    dhi_w_m2: float = Field(ge=0)
    dni_w_m2: float = Field(ge=0)
    albedo: Fraction
    albedo_source: str = Field(min_length=1, max_length=1024)
    model: Literal["isotropic", "haydavies"] = "isotropic"
    dni_extra_w_m2: float | None = Field(default=None, gt=0)
    timestamp: datetime | None = None
    iam_front: Fraction = 1.0
    iam_back: Fraction = 1.0
    bifaciality: Fraction = 0.8
    rear_structure_shade_factor: float = Field(default=-0.02, ge=-1, le=0)
    rear_transmission_factor: float = Field(default=0.0, ge=-1, le=0)

    @model_validator(mode="after")
    def haydavies_basis(self):
        if self.timestamp is not None and (
            self.timestamp.tzinfo is None or self.timestamp.utcoffset() is None
        ):
            raise ValueError("timestamp must be timezone-aware")
        if (
            self.model == "haydavies"
            and self.dni_extra_w_m2 is None
            and self.timestamp is None
        ):
            raise ValueError(
                "haydavies requires dni_extra_w_m2 or timezone-aware timestamp"
            )
        if self.row_center_height_m >= 10 * self.pitch_m:
            raise ValueError("row_center_height_m/pitch_m is implausibly large")
        if self.solar_zenith_deg >= 90 and any(
            value > 0
            for value in (self.ghi_w_m2, self.dhi_w_m2, self.dni_w_m2)
        ):
            raise ValueError(
                "Positive irradiance with solar_zenith_deg >= 90 is outside "
                "the bounded bifacial model"
            )
        return self


class TrackerBifacialInput(Model):
    tracker: SingleAxisTrackerInput
    irradiance: BifacialIrradianceInput

    @model_validator(mode="after")
    def solar_angles_align(self):
        if abs(
            self.tracker.apparent_zenith_deg
            - self.irradiance.solar_zenith_deg
        ) > 1e-6:
            raise ValueError(
                "tracker apparent zenith and bifacial solar zenith must align"
            )
        if abs(
            self.tracker.solar_azimuth_deg
            - self.irradiance.solar_azimuth_deg
        ) > 1e-6:
            raise ValueError(
                "tracker and bifacial solar azimuth must align"
            )
        return self


class NearShadingAdjustmentInput(Model):
    bifacial: BifacialIrradianceInput
    front_direct_near_shade_fraction: Fraction
    occluder_categories: list[
        Literal["ROOF", "TERRAIN", "OBSTACLE", "ARRAY_ROW"]
    ] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def no_row_double_count(self):
        if "ARRAY_ROW" in self.occluder_categories:
            raise ValueError(
                "SHADING_DOUBLE_COUNT_ARRAY_ROW: infinite-sheds already models "
                "adjacent-row direct shading"
            )
        return self
