"""Vida-native deterministic electrical analytical contracts."""
from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from .energy_intelligence import NonNegative, Positive
from .models import Identifier, Model


class VoltageDropRequest(Model):
    calculation_id: Identifier
    phase_system: Literal["SINGLE_PHASE", "THREE_PHASE"]
    nominal_voltage_v: Positive
    current_a: NonNegative
    length_m: NonNegative
    resistance_ohm_per_km: NonNegative
    reactance_ohm_per_km: float
    power_factor: float = Field(gt=0.0, le=1.0)
    reactive_mode: Literal["LAGGING", "LEADING"] = "LAGGING"
    source_reference_ids: list[Identifier] = Field(default_factory=list, max_length=1000)

    @model_validator(mode="after")
    def finite_reactance(self):
        import math
        if not math.isfinite(self.reactance_ohm_per_km):
            raise ValueError("REACTANCE_MUST_BE_FINITE")
        return self


class VoltageDropResult(Model):
    calculation_id: Identifier
    phase_system: Literal["SINGLE_PHASE", "THREE_PHASE"]
    voltage_change_v: float
    voltage_change_percent: float
    receiving_voltage_v: float
    resistance_component_v: float
    reactance_component_v: float
    formula: str
    units: dict[str, str]
    assumptions: list[str]
    warnings: list[str] = Field(default_factory=list)
    source_reference_ids: list[Identifier] = Field(default_factory=list)


class ProtectionBoundaryRequest(Model):
    assessment_id: Identifier
    protected_element_ids: list[Identifier] = Field(min_length=1, max_length=10000)
    protection_device_ids: list[Identifier] = Field(default_factory=list, max_length=10000)
    fault_duty_ka: NonNegative | None = None
    source_reference_ids: list[Identifier] = Field(default_factory=list, max_length=1000)

    @model_validator(mode="after")
    def unique_ids(self):
        if len(self.protected_element_ids) != len(set(self.protected_element_ids)):
            raise ValueError("DUPLICATE_PROTECTED_ELEMENT_ID")
        if len(self.protection_device_ids) != len(set(self.protection_device_ids)):
            raise ValueError("DUPLICATE_PROTECTION_DEVICE_ID")
        return self


class ProtectionBoundaryResult(Model):
    assessment_id: Identifier
    status: Literal["NOT_CHECKED", "INPUT_PRESENT_NOT_VALIDATED"]
    protected_element_ids: list[Identifier]
    protection_device_ids: list[Identifier]
    fault_duty_ka: float | None = None
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    source_reference_ids: list[Identifier] = Field(default_factory=list)


class ElectricalScheduleRow(Model):
    instance_id: Identifier
    kind: str
    quantity: int = Field(ge=1, le=100000, strict=True)
    catalog_id: Identifier | None = None
    catalog_revision: int | None = Field(default=None, ge=1, strict=True)
    voltage_v: float | None = None
    power_kw: float | None = None
    length_m: float | None = None
    status: Literal["EXPLICIT_INPUT", "NOT_CHECKED"] = "EXPLICIT_INPUT"
    limitations: list[str] = Field(default_factory=list)


class ElectricalSchedule(Model):
    rows: list[ElectricalScheduleRow] = Field(default_factory=list, max_length=10000)
    source: Literal["CANONICAL_TOPOLOGY"] = "CANONICAL_TOPOLOGY"
    limitations: list[str] = Field(default_factory=list)
