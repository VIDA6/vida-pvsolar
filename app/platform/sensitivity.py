"""Vida sensitivity-analysis contracts."""
from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from .models import Identifier, Model


class SensitivityParameter(Model):
    name: Identifier
    lower: float
    base: float
    upper: float
    unit: str | None = None

    @model_validator(mode='after')
    def ordered_bounds(self):
        if self.lower > self.base or self.base > self.upper:
            raise ValueError('Sensitivity parameter requires lower <= base <= upper')
        if self.lower == self.upper:
            raise ValueError('Sensitivity parameter lower and upper must differ')
        return self


class OneWaySensitivityRequest(Model):
    study_id: Identifier
    output_name: str = Field(min_length=1, max_length=128)
    parameters: list[SensitivityParameter] = Field(min_length=1, max_length=100)


class OneWaySensitivityPoint(Model):
    parameter: Identifier
    lower_input: float
    base_input: float
    upper_input: float
    lower_output: float
    base_output: float
    upper_output: float
    output_swing: float
    slope_low_to_high: float


class OneWaySensitivityResult(Model):
    study_id: Identifier
    output_name: str
    points: list[OneWaySensitivityPoint]
    ranking_by_absolute_swing: list[Identifier]
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class GlobalSensitivityProblem(Model):
    study_id: Identifier
    method: Literal['MORRIS', 'SOBOL']
    parameters: list[SensitivityParameter] = Field(min_length=2, max_length=100)
    sample_size: int = Field(ge=2, le=1000000, strict=True)
    seed: int | None = None
    calc_second_order: bool = False

class GlobalSensitivityIndex(Model):
    parameter: Identifier
    first_order: float | None = None
    first_order_conf: float | None = None
    total_order: float | None = None
    total_order_conf: float | None = None
    morris_mu: float | None = None
    morris_mu_star: float | None = None
    morris_mu_star_conf: float | None = None
    morris_sigma: float | None = None


class SobolSecondOrderIndex(Model):
    parameter_i: Identifier
    parameter_j: Identifier
    second_order: float
    second_order_conf: float | None = None


class GlobalSensitivityResult(Model):
    study_id: Identifier
    method: Literal['MORRIS', 'SOBOL']
    solver: Literal['SALib'] = 'SALib'
    solver_version: str
    sample_rows: int = Field(ge=1, strict=True)
    evaluated_rows: int = Field(ge=1, strict=True)
    indices: list[GlobalSensitivityIndex]
    second_order_indices: list[SobolSecondOrderIndex] = Field(default_factory=list)
    seed: int | None = None
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)

