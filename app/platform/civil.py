"""Vida-native bounded civil and foundation screening contracts."""
from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from .energy_intelligence import NonNegative, Positive
from .models import Identifier, Model


class FootingBearingRequest(Model):
    calculation_id: Identifier
    vertical_load_n: NonNegative
    footing_width_m: Positive
    footing_length_m: Positive
    allowable_bearing_pressure_pa: Positive | None = None
    design_basis: str = Field(min_length=1, max_length=512)
    source_reference_ids: list[Identifier] = Field(default_factory=list, max_length=1000)


class FootingBearingResult(Model):
    calculation_id: Identifier
    footing_area_m2: Positive
    applied_bearing_pressure_pa: NonNegative
    required_area_m2: float | None = Field(default=None, gt=0)
    utilization_fraction: float | None = Field(default=None, ge=0)
    status: Literal["PASS", "FAIL", "NOT_CHECKED"]
    design_basis: str
    limitations: list[str] = Field(default_factory=list)
    source_reference_ids: list[Identifier] = Field(default_factory=list)


class BallastSlidingRequest(Model):
    calculation_id: Identifier
    horizontal_force_n: NonNegative
    ballast_weight_n: Positive
    friction_coefficient: NonNegative
    minimum_factor: Positive | None = None
    design_basis: str = Field(min_length=1, max_length=512)
    source_reference_ids: list[Identifier] = Field(default_factory=list, max_length=1000)


class BallastSlidingResult(Model):
    calculation_id: Identifier
    friction_resistance_n: NonNegative
    factor_of_safety: float | None = Field(default=None, ge=0)
    status: Literal["PASS", "FAIL", "NOT_CHECKED"]
    limitations: list[str] = Field(default_factory=list)
    source_reference_ids: list[Identifier] = Field(default_factory=list)


class BallastOverturningRequest(Model):
    calculation_id: Identifier
    horizontal_force_n: NonNegative
    force_height_m: NonNegative
    ballast_weight_n: Positive
    resisting_arm_m: NonNegative
    minimum_factor: Positive | None = None
    design_basis: str = Field(min_length=1, max_length=512)
    source_reference_ids: list[Identifier] = Field(default_factory=list, max_length=1000)


class BallastOverturningResult(Model):
    calculation_id: Identifier
    overturning_moment_nm: NonNegative
    resisting_moment_nm: NonNegative
    factor_of_safety: float | None = Field(default=None, ge=0)
    status: Literal["PASS", "FAIL", "NOT_CHECKED"]
    limitations: list[str] = Field(default_factory=list)
    source_reference_ids: list[Identifier] = Field(default_factory=list)


class TerrainGridRequest(Model):
    terrain_id: Identifier
    elevations_m: list[list[float]] = Field(min_length=2, max_length=2000)
    cell_size_m: Positive
    source_reference_ids: list[Identifier] = Field(default_factory=list, max_length=1000)

    @model_validator(mode="after")
    def rectangular_finite_grid(self):
        import math

        width = len(self.elevations_m[0])
        if width < 2:
            raise ValueError("TERRAIN_GRID_REQUIRES_AT_LEAST_2_COLUMNS")
        if any(len(row) != width for row in self.elevations_m):
            raise ValueError("TERRAIN_GRID_MUST_BE_RECTANGULAR")
        if any(
            not math.isfinite(float(value))
            for row in self.elevations_m
            for value in row
        ):
            raise ValueError("TERRAIN_GRID_ELEVATIONS_MUST_BE_FINITE")
        return self


class TerrainCellResult(Model):
    row: int = Field(ge=0, strict=True)
    col: int = Field(ge=0, strict=True)
    elevation_m: float
    slope_fraction: NonNegative
    flow_to_row: int | None = Field(default=None, ge=0, strict=True)
    flow_to_col: int | None = Field(default=None, ge=0, strict=True)
    status: Literal["DRAINS", "SINK_OR_FLAT"]


class TerrainAnalysisResult(Model):
    terrain_id: Identifier
    rows: int = Field(ge=2, strict=True)
    cols: int = Field(ge=2, strict=True)
    cell_size_m: Positive
    cells: list[TerrainCellResult]
    method: Literal["VIDA_D8_STEEPEST_DESCENT_V1"] = "VIDA_D8_STEEPEST_DESCENT_V1"
    limitations: list[str] = Field(default_factory=list)
    source_reference_ids: list[Identifier] = Field(default_factory=list)


class RationalDrainageRequest(Model):
    calculation_id: Identifier
    runoff_coefficient: float = Field(ge=0.0, le=1.0)
    rainfall_intensity_mm_per_h: NonNegative
    catchment_area_m2: NonNegative
    source_reference_ids: list[Identifier] = Field(default_factory=list, max_length=1000)


class RationalDrainageResult(Model):
    calculation_id: Identifier
    peak_flow_m3_s: NonNegative
    method: Literal["RATIONAL_METHOD_Q_CIA_V1"] = "RATIONAL_METHOD_Q_CIA_V1"
    formula: str = "Q = C * i * A"
    assumptions: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    source_reference_ids: list[Identifier] = Field(default_factory=list)
