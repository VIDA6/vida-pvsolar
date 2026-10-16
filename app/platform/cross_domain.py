"""Cross-domain golden contracts over existing Vida engineering engines."""
from __future__ import annotations

from typing import Literal

from pydantic import Field

from .civil import FootingBearingResult
from .diagram import Diagram
from .foundations import Topology
from .meteorology import AirDensityRequest, AirDensityResult, WeatherDatasetProvenance
from .models import Identifier, Model
from .structural import PVTableUpliftResult


class GroundMountCrossDomainRequest(Model):
    project_id: Identifier
    revision: int = Field(ge=1, strict=True)

    weather_provenance: WeatherDatasetProvenance
    air_density_input: AirDensityRequest
    design_wind_speed_m_s: float = Field(gt=0.0)
    design_wind_speed_reference: Identifier
    uplift_pressure_coefficient: float = Field(gt=0.0)
    uplift_pressure_coefficient_reference: Identifier

    table_width_m: float = Field(gt=0.0)
    table_length_m: float = Field(gt=0.0)
    table_count: int = Field(ge=1, le=100000, strict=True)
    left_support_x_m: float = Field(ge=0.0)
    right_support_x_m: float = Field(gt=0.0)
    dead_weight_per_support_n: float = Field(gt=0.0)
    dead_weight_reference: Identifier

    footing_width_m: float = Field(gt=0.0)
    footing_length_m: float = Field(gt=0.0)
    allowable_bearing_pressure_pa: float | None = Field(default=None, gt=0.0)
    foundation_design_basis: str = Field(min_length=1, max_length=512)
    foundation_reference: Identifier

    topology: Topology
    topology_reference: Identifier


class CrossDomainBOQRow(Model):
    instance_id: Identifier
    category: Literal["ELECTRICAL", "FOUNDATION", "STRUCTURE"]
    quantity: float = Field(ge=0.0)
    unit: Literal["m", "each"]
    source_reference: str


class GroundMountCrossDomainResult(Model):
    project_id: Identifier
    revision: int = Field(ge=1, strict=True)
    input_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    state: Literal["GOLDEN_COMPLETE", "PARTIAL", "BLOCKED"]
    blockers: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    air_density: AirDensityResult
    velocity_pressure_pa: float = Field(ge=0.0)
    uplift_pressure_pa: float = Field(ge=0.0)
    table_uplift: PVTableUpliftResult

    net_left_support_compression_n: float
    net_right_support_compression_n: float
    left_foundation: FootingBearingResult | None = None
    right_foundation: FootingBearingResult | None = None

    boq: list[CrossDomainBOQRow]
    engineering_flow_diagram: Diagram
    report_markdown: str

    source_references: list[str] = Field(default_factory=list)
    construction_ready: Literal[False] = False
