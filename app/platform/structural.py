"""Vida-native bounded structural analytical contracts.

These contracts support screening/golden validation only. They do not imply
code compliance, construction approval, or fitness of an existing structure.
"""
from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from .energy_intelligence import NonNegative, Positive
from .models import Identifier, Model


class SimplySupportedBeamUDLRequest(Model):
    calculation_id: Identifier
    span_m: Positive
    uniform_load_n_per_m: NonNegative
    elastic_modulus_pa: Positive
    second_moment_m4: Positive
    source_reference_ids: list[Identifier] = Field(default_factory=list, max_length=1000)


class SimplySupportedBeamUDLResult(Model):
    calculation_id: Identifier
    reaction_left_n: NonNegative
    reaction_right_n: NonNegative
    max_moment_nm: NonNegative
    max_deflection_m: NonNegative
    method: Literal["EULER_BERNOULLI_SIMPLY_SUPPORTED_UDL_V1"] = (
        "EULER_BERNOULLI_SIMPLY_SUPPORTED_UDL_V1"
    )
    assumptions: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    source_reference_ids: list[Identifier] = Field(default_factory=list)


SectionKind = Literal["RECTANGLE", "RHS", "CHS", "I_SECTION"]


class SectionPropertyRequest(Model):
    section_id: Identifier
    kind: SectionKind
    width_m: Positive | None = None
    height_m: Positive | None = None
    thickness_m: Positive | None = None
    diameter_m: Positive | None = None
    flange_width_m: Positive | None = None
    overall_height_m: Positive | None = None
    flange_thickness_m: Positive | None = None
    web_thickness_m: Positive | None = None
    source_reference_ids: list[Identifier] = Field(default_factory=list, max_length=1000)

    @model_validator(mode="after")
    def geometry(self):
        if self.kind == "RECTANGLE":
            if self.width_m is None or self.height_m is None:
                raise ValueError("RECTANGLE_REQUIRES_WIDTH_HEIGHT")
        elif self.kind == "RHS":
            if self.width_m is None or self.height_m is None or self.thickness_m is None:
                raise ValueError("RHS_REQUIRES_WIDTH_HEIGHT_THICKNESS")
            if 2 * self.thickness_m >= min(self.width_m, self.height_m):
                raise ValueError("RHS_THICKNESS_INVALID")
        elif self.kind == "CHS":
            if self.diameter_m is None or self.thickness_m is None:
                raise ValueError("CHS_REQUIRES_DIAMETER_THICKNESS")
            if 2 * self.thickness_m >= self.diameter_m:
                raise ValueError("CHS_THICKNESS_INVALID")
        elif self.kind == "I_SECTION":
            required = (
                self.flange_width_m,
                self.overall_height_m,
                self.flange_thickness_m,
                self.web_thickness_m,
            )
            if any(value is None for value in required):
                raise ValueError("I_SECTION_REQUIRES_B_H_TF_TW")
            if 2 * self.flange_thickness_m >= self.overall_height_m:
                raise ValueError("I_SECTION_FLANGE_THICKNESS_INVALID")
            if self.web_thickness_m >= self.flange_width_m:
                raise ValueError("I_SECTION_WEB_THICKNESS_INVALID")
        return self


class SectionPropertyResult(Model):
    section_id: Identifier
    kind: SectionKind
    area_m2: Positive
    centroid_x_m: NonNegative
    centroid_y_m: NonNegative
    ix_m4: Positive
    iy_m4: Positive
    section_modulus_x_m3: Positive
    section_modulus_y_m3: Positive
    radius_gyration_x_m: Positive
    radius_gyration_y_m: Positive
    method: Literal["CLOSED_FORM_PRISMATIC_SECTION_V1"] = (
        "CLOSED_FORM_PRISMATIC_SECTION_V1"
    )
    limitations: list[str] = Field(default_factory=list)
    source_reference_ids: list[Identifier] = Field(default_factory=list)


class PVTableUpliftRequest(Model):
    calculation_id: Identifier
    table_width_m: Positive
    table_length_m: Positive
    uplift_pressure_pa: NonNegative
    left_support_x_m: NonNegative
    right_support_x_m: Positive
    source_reference_ids: list[Identifier] = Field(default_factory=list, max_length=1000)

    @model_validator(mode="after")
    def supports(self):
        if self.right_support_x_m <= self.left_support_x_m:
            raise ValueError("RIGHT_SUPPORT_MUST_EXCEED_LEFT_SUPPORT")
        if self.right_support_x_m > self.table_width_m:
            raise ValueError("SUPPORT_OUTSIDE_TABLE_WIDTH")
        centroid_x = self.table_width_m / 2.0
        if not self.left_support_x_m <= centroid_x <= self.right_support_x_m:
            raise ValueError("RESULTANT_OUTSIDE_SUPPORT_SPAN")
        return self


class PVTableUpliftResult(Model):
    calculation_id: Identifier
    area_m2: Positive
    total_uplift_n: NonNegative
    resultant_x_m: NonNegative
    resultant_y_m: NonNegative
    left_support_uplift_demand_n: NonNegative
    right_support_uplift_demand_n: NonNegative
    method: Literal["UNIFORM_PRESSURE_TWO_SUPPORT_STATICS_V1"] = (
        "UNIFORM_PRESSURE_TWO_SUPPORT_STATICS_V1"
    )
    limitations: list[str] = Field(default_factory=list)
    source_reference_ids: list[Identifier] = Field(default_factory=list)


class StabilityCheckRequest(Model):
    calculation_id: Identifier
    horizontal_force_n: NonNegative
    vertical_weight_n: Positive
    friction_coefficient: NonNegative
    force_height_m: NonNegative
    resisting_arm_m: NonNegative
    minimum_sliding_factor: Positive | None = None
    minimum_overturning_factor: Positive | None = None
    design_basis: str = Field(min_length=1, max_length=512)
    source_reference_ids: list[Identifier] = Field(default_factory=list, max_length=1000)


class StabilityCheckResult(Model):
    calculation_id: Identifier
    friction_resistance_n: NonNegative
    sliding_factor: float | None = Field(default=None, ge=0)
    resisting_moment_nm: NonNegative
    overturning_moment_nm: NonNegative
    overturning_factor: float | None = Field(default=None, ge=0)
    sliding_status: Literal["PASS", "FAIL", "NOT_CHECKED"]
    overturning_status: Literal["PASS", "FAIL", "NOT_CHECKED"]
    design_basis: str
    limitations: list[str] = Field(default_factory=list)
    source_reference_ids: list[Identifier] = Field(default_factory=list)


class ThermalExpansionRequest(Model):
    calculation_id: Identifier
    thermal_expansion_per_k: float = Field(gt=0.0)
    length_m: Positive
    delta_temperature_k: float
    restraint_model: Literal["FREE", "UNDEFINED"] = "FREE"
    source_reference_ids: list[Identifier] = Field(default_factory=list, max_length=1000)


class ThermalExpansionResult(Model):
    calculation_id: Identifier
    free_expansion_m: float
    thermal_force_n: None = None
    status: Literal["FREE_EXPANSION_ONLY", "RESTRAINT_REQUIRED_FOR_FORCE"]
    method: Literal["DELTA_L_ALPHA_L_DELTA_T_V1"] = "DELTA_L_ALPHA_L_DELTA_T_V1"
    limitations: list[str] = Field(default_factory=list)
    source_reference_ids: list[Identifier] = Field(default_factory=list)
