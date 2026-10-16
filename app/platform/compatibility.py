"""Typed, evidence-bearing contracts for deterministic equipment compatibility."""
from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import Field, model_validator

from .models import Model, Identifier
from .equipment import Confidence, Verification

CompatibilityStatus = Literal['PASS', 'WARNING', 'BLOCKED', 'UNVERIFIED']
VerificationLevel = Literal['VERIFIED', 'PARTIAL', 'UNVERIFIED']
EvidenceSource = Literal[
    'USER_INPUT', 'MEASURED', 'ESTIMATED', 'DATABASE',
    'ENGINEERING_DEFAULT', 'DERIVED', 'CATALOG',
    'CEC', 'SAM', 'PVSYST_PAN', 'PVSYST_OND',
    'OFFICIAL_MANUFACTURER', 'MANUFACTURER_DATASHEET',
    'MANUFACTURER_MANUAL', 'CERTIFICATION',
    'OFFICIAL_DISTRIBUTOR', 'THIRD_PARTY',
]
CoefficientUnit = Literal['fraction_per_c', 'percent_per_c', 'volt_per_c']

PositiveFloat = Annotated[float, Field(gt=0)]
NonNegativeFloat = Annotated[float, Field(ge=0)]
PositiveInt = Annotated[int, Field(gt=0, strict=True)]


class CompatibilityEvidence(Model):
    parameter_name: Identifier | None = None
    source_type: EvidenceSource
    source_reference: Annotated[str, Field(min_length=1, max_length=1024)]
    revision: str | None = None
    page: int | None = Field(default=None, ge=1, strict=True)
    verification_status: Verification = 'UNVERIFIED'
    confidence: Confidence = 'UNKNOWN'
class TemperatureCoefficient(Model):
    value: float
    unit: CoefficientUnit
    reference_temperature_c: Annotated[float, Field(ge=-100, le=150)] = 25.0
    evidence: list[CompatibilityEvidence] = Field(min_length=1, max_length=20)


class CompatibilityAssumption(Model):
    code: Identifier
    description: Annotated[str, Field(min_length=1, max_length=1024)]
    source: Literal['USER_INPUT', 'ENGINEERING_DEFAULT', 'DERIVED']
    confidence: Confidence = 'UNKNOWN'


class EquipmentIdentity(Model):
    equipment_type: Literal['PV_MODULE', 'INVERTER', 'BATTERY']
    manufacturer: Annotated[str, Field(min_length=1, max_length=256)]
    model: Annotated[str, Field(min_length=1, max_length=256)]
    revision: Annotated[int, Field(ge=1, strict=True)]
    catalog_id: Identifier | None = None


class ModuleCompatibilitySpec(Model):
    identity: EquipmentIdentity
    pmax_w: PositiveFloat | None = None
    voc_v: PositiveFloat | None = None
    vmp_v: PositiveFloat | None = None
    isc_a: PositiveFloat | None = None
    imp_a: PositiveFloat | None = None
    technology: str | None = None
    voc_temperature_coefficient: TemperatureCoefficient | None = None
    vmp_temperature_coefficient: TemperatureCoefficient | None = None
    verification_status: Verification = 'UNVERIFIED'
    confidence: Confidence = 'UNKNOWN'
    evidence: list[CompatibilityEvidence] = Field(min_length=1, max_length=200)

    @model_validator(mode='after')
    def electrical_order(self):
        if self.voc_v is not None and self.vmp_v is not None and self.vmp_v >= self.voc_v:
            raise ValueError('Vmp must be below Voc')
        if self.isc_a is not None and self.imp_a is not None and self.imp_a > self.isc_a:
            raise ValueError('Imp must not exceed Isc')
        return self
class InverterCompatibilitySpec(Model):
    identity: EquipmentIdentity
    max_dc_voltage_v: PositiveFloat | None = None
    startup_voltage_v: PositiveFloat | None = None
    mppt_min_voltage_v: PositiveFloat | None = None
    mppt_max_voltage_v: PositiveFloat | None = None
    full_power_mppt_min_voltage_v: PositiveFloat | None = None
    full_power_mppt_max_voltage_v: PositiveFloat | None = None
    mppt_count: PositiveInt | None = None
    inputs_per_mppt: PositiveInt | None = None
    input_count: PositiveInt | None = None
    max_current_per_mppt_a: PositiveFloat | None = None
    max_isc_per_mppt_a: PositiveFloat | None = None
    rated_ac_power_kw: PositiveFloat | None = None
    max_dc_power_kw: PositiveFloat | None = None
    efficiency_fraction: Annotated[float, Field(gt=0, le=1)] | None = None
    ac_voltage_v: PositiveFloat | None = None
    ac_phase: Literal['SINGLE_PHASE', 'THREE_PHASE'] | None = None
    frequency_hz: PositiveFloat | None = None
    rated_ac_current_a: PositiveFloat | None = None
    grid_connection: str | None = None
    battery_voltage_min_v: PositiveFloat | None = None
    battery_voltage_max_v: PositiveFloat | None = None
    charge_current_max_a: PositiveFloat | None = None
    discharge_current_max_a: PositiveFloat | None = None
    battery_charge_power_max_kw: PositiveFloat | None = None
    battery_discharge_power_max_kw: PositiveFloat | None = None
    surge_power_kw: PositiveFloat | None = None
    surge_apparent_power_kva: PositiveFloat | None = None
    surge_duration_s: PositiveFloat | None = None
    can_supported: bool | None = None
    rs485_supported: bool | None = None
    modbus_supported: bool | None = None
    supported_battery_chemistries: list[str] = Field(default_factory=list, max_length=100)
    approved_batteries: list[str] = Field(default_factory=list, max_length=1000)
    incompatible_batteries: list[str] = Field(default_factory=list, max_length=1000)
    minimum_bms_firmware: str | None = None
    protocol_version: str | None = None
    verification_status: Verification = 'UNVERIFIED'
    confidence: Confidence = 'UNKNOWN'
    evidence: list[CompatibilityEvidence] = Field(min_length=1, max_length=300)
    @model_validator(mode='after')
    def windows(self):
        if self.mppt_min_voltage_v and self.mppt_max_voltage_v:
            if self.mppt_min_voltage_v > self.mppt_max_voltage_v:
                raise ValueError('MPPT minimum exceeds maximum')
        if self.full_power_mppt_min_voltage_v and self.full_power_mppt_max_voltage_v:
            if self.full_power_mppt_min_voltage_v > self.full_power_mppt_max_voltage_v:
                raise ValueError('Full-power MPPT minimum exceeds maximum')
        if self.battery_voltage_min_v and self.battery_voltage_max_v:
            if self.battery_voltage_min_v > self.battery_voltage_max_v:
                raise ValueError('Battery voltage minimum exceeds maximum')
        return self


class BatteryCompatibilitySpec(Model):
    identity: EquipmentIdentity
    chemistry: str | None = None
    vmin_v: PositiveFloat | None = None
    vnom_v: PositiveFloat | None = None
    vmax_v: PositiveFloat | None = None
    capacity_ah: PositiveFloat | None = None
    charge_current_max_a: PositiveFloat | None = None
    discharge_current_max_a: PositiveFloat | None = None
    continuous_current_a: PositiveFloat | None = None
    peak_current_a: PositiveFloat | None = None
    continuous_power_kw: PositiveFloat | None = None
    peak_power_kw: PositiveFloat | None = None
    charge_power_max_kw: PositiveFloat | None = None
    peak_duration_s: PositiveFloat | None = None
    charge_c_rate: PositiveFloat | None = None
    discharge_c_rate: PositiveFloat | None = None
    series_limit: PositiveInt | None = None
    parallel_limit: PositiveInt | None = None
    can_supported: bool | None = None
    rs485_supported: bool | None = None
    modbus_supported: bool | None = None
    compatible_inverters: list[str] = Field(default_factory=list, max_length=1000)
    incompatible_inverters: list[str] = Field(default_factory=list, max_length=1000)
    minimum_inverter_firmware: str | None = None
    protocol_version: str | None = None
    verification_status: Verification = 'UNVERIFIED'
    confidence: Confidence = 'UNKNOWN'
    evidence: list[CompatibilityEvidence] = Field(min_length=1, max_length=300)
    @model_validator(mode='after')
    def voltage_order(self):
        values = [self.vmin_v, self.vnom_v, self.vmax_v]
        if all(v is not None for v in values) and not self.vmin_v <= self.vnom_v <= self.vmax_v:
            raise ValueError('Battery voltage order must be Vmin <= Vnom <= Vmax')
        return self


class DesignConditions(Model):
    minimum_ambient_temperature_c: Annotated[float, Field(ge=-100, le=100)] | None = None
    maximum_ambient_temperature_c: Annotated[float, Field(ge=-100, le=100)] | None = None
    design_cell_temperature_min_c: Annotated[float, Field(ge=-100, le=150)] | None = None
    design_cell_temperature_max_c: Annotated[float, Field(ge=-100, le=150)] | None = None
    altitude_m: Annotated[float, Field(ge=-500, le=10000)] | None = None
    source_type: Literal['USER_INPUT', 'MEASURED', 'PROVIDER', 'ENGINEERING_DEFAULT'] = 'USER_INPUT'
    source_reference: str = 'user supplied design conditions'
    confidence: Confidence = 'UNKNOWN'

    @model_validator(mode='after')
    def ordered(self):
        if self.minimum_ambient_temperature_c is not None and self.maximum_ambient_temperature_c is not None:
            if self.minimum_ambient_temperature_c > self.maximum_ambient_temperature_c:
                raise ValueError('Minimum ambient temperature exceeds maximum')
        if self.design_cell_temperature_min_c is not None and self.design_cell_temperature_max_c is not None:
            if self.design_cell_temperature_min_c > self.design_cell_temperature_max_c:
                raise ValueError('Minimum cell temperature exceeds maximum')
        return self


class MPPTAssignment(Model):
    mppt_index: PositiveInt
    string_count: PositiveInt
    modules_per_string: PositiveInt
    surface_azimuth_deg: Annotated[float, Field(ge=0, lt=360)] | None = None
    surface_tilt_deg: Annotated[float, Field(ge=0, le=90)] | None = None
    module_model: str | None = None
    irradiance_class: str | None = None
class CompatibilityCheck(Model):
    check_id: Identifier
    check_name: str
    status: CompatibilityStatus
    actual_value: Any = None
    required_min: float | None = None
    required_max: float | None = None
    unit: str | None = None
    margin: float | None = None
    margin_percent: float | None = None
    formula_or_method: str
    input_sources: list[CompatibilityEvidence] = Field(default_factory=list, max_length=100)
    assumptions: list[CompatibilityAssumption] = Field(default_factory=list, max_length=50)
    confidence: Confidence = 'UNKNOWN'
    blocker: Identifier | None = None
    warning: Identifier | None = None
    evidence: list[CompatibilityEvidence] = Field(default_factory=list, max_length=100)
    required: bool = True

    @model_validator(mode='after')
    def code_matches_status(self):
        if self.status == 'BLOCKED' and self.blocker is None:
            raise ValueError('BLOCKED check requires blocker code')
        if self.status == 'WARNING' and self.warning is None:
            raise ValueError('WARNING check requires warning code')
        if self.blocker is not None and self.blocker not in BLOCKER_CODES:
            raise ValueError(f'Unknown compatibility blocker code: {self.blocker}')
        if self.warning is not None and self.warning not in WARNING_CODES:
            raise ValueError(f'Unknown compatibility warning code: {self.warning}')
        return self


class CompatibilityResult(Model):
    equipment_a: EquipmentIdentity
    equipment_b: EquipmentIdentity
    overall_status: CompatibilityStatus
    checks: list[CompatibilityCheck]
    blockers: list[Identifier]
    warnings: list[Identifier]
    assumptions: list[CompatibilityAssumption]
    verification_level: VerificationLevel
    confidence: Confidence
    calculated_at: datetime
    engine_version: str


class CatalogSelector(Model):
    catalog_id: Identifier
    revision: Annotated[int, Field(ge=1, strict=True)] | None = None
class ModuleSelector(Model):
    catalog: CatalogSelector | None = None
    explicit: ModuleCompatibilitySpec | None = None

    @model_validator(mode='after')
    def exactly_one(self):
        if (self.catalog is None) == (self.explicit is None):
            raise ValueError('Select exactly one module input mode: catalog or explicit')
        if self.explicit is not None and not any(e.source_type == 'USER_INPUT' for e in self.explicit.evidence):
            raise ValueError('Explicit module specification requires USER_INPUT provenance')
        return self


class InverterSelector(Model):
    catalog: CatalogSelector | None = None
    explicit: InverterCompatibilitySpec | None = None

    @model_validator(mode='after')
    def exactly_one(self):
        if (self.catalog is None) == (self.explicit is None):
            raise ValueError('Select exactly one inverter input mode: catalog or explicit')
        if self.explicit is not None and not any(e.source_type == 'USER_INPUT' for e in self.explicit.evidence):
            raise ValueError('Explicit inverter specification requires USER_INPUT provenance')
        return self


class BatterySelector(Model):
    catalog: CatalogSelector | None = None
    explicit: BatteryCompatibilitySpec | None = None

    @model_validator(mode='after')
    def exactly_one(self):
        if (self.catalog is None) == (self.explicit is None):
            raise ValueError('Select exactly one battery input mode: catalog or explicit')
        if self.explicit is not None and not any(e.source_type == 'USER_INPUT' for e in self.explicit.evidence):
            raise ValueError('Explicit battery specification requires USER_INPUT provenance')
        return self
class ModuleInverterCompatibilityRequest(Model):
    module: ModuleSelector
    inverter: InverterSelector
    design_conditions: DesignConditions
    modules_per_string: PositiveInt | None = None
    strings_per_mppt: list[Annotated[int, Field(ge=0, le=10000, strict=True)]] | None = Field(
        default=None, min_length=1, max_length=1000
    )
    mppt_assignments: list[MPPTAssignment] = Field(default_factory=list, max_length=10000)
    dc_ac_preferred_min: PositiveFloat | None = None
    dc_ac_preferred_max: PositiveFloat | None = None
    low_voltage_margin_fraction: Annotated[float, Field(gt=0, lt=1)] | None = None

    @model_validator(mode='after')
    def configuration(self):
        if self.strings_per_mppt is not None and self.mppt_assignments:
            raise ValueError('Use strings_per_mppt or mppt_assignments, not both')
        if self.strings_per_mppt is not None and self.modules_per_string is None:
            raise ValueError('modules_per_string is required with strings_per_mppt')
        if self.strings_per_mppt is not None and sum(self.strings_per_mppt) <= 0:
            raise ValueError('At least one connected string is required')
        if self.dc_ac_preferred_min and self.dc_ac_preferred_max:
            if self.dc_ac_preferred_min > self.dc_ac_preferred_max:
                raise ValueError('Preferred DC/AC minimum exceeds maximum')
        seen = set()
        for row in self.mppt_assignments:
            key = (
                row.mppt_index, row.string_count, row.modules_per_string,
                row.surface_azimuth_deg, row.surface_tilt_deg,
                row.module_model, row.irradiance_class,
            )
            if key in seen:
                raise ValueError('Duplicate MPPT assignment')
            seen.add(key)
        return self


class BatteryInverterCompatibilityRequest(Model):
    battery: BatterySelector
    inverter: InverterSelector
    battery_series: PositiveInt = 1
    battery_parallel: PositiveInt = 1
    inverter_firmware: str | None = None
    bms_firmware: str | None = None


class SystemCompatibilityRequest(Model):
    module_inverter: ModuleInverterCompatibilityRequest | None = None
    battery_inverter: BatteryInverterCompatibilityRequest | None = None

    @model_validator(mode='after')
    def at_least_one(self):
        if self.module_inverter is None and self.battery_inverter is None:
            raise ValueError('At least one compatibility request is required')
        return self

class GridConnectionSpec(Model):
    voltage_v: PositiveFloat | None = None
    phase: Literal['SINGLE_PHASE', 'THREE_PHASE'] | None = None
    frequency_hz: PositiveFloat | None = None
    rated_current_a: PositiveFloat | None = None
    connection_standard: str | None = None
    evidence: list[CompatibilityEvidence] = Field(default_factory=list, max_length=50)


class MotorSurgeRequirement(Model):
    motor_id: Identifier | None = None
    starting_kva: PositiveFloat
    starting_kw: PositiveFloat | None = None
    starting_current_a: PositiveFloat | None = None
    voltage_v: PositiveFloat | None = None
    duration_s: PositiveFloat
    phase: Literal['SINGLE_PHASE', 'THREE_PHASE'] | None = None
    starting_power_factor: Annotated[float, Field(gt=0, le=1)] | None = None
    evidence: list[CompatibilityEvidence] = Field(min_length=1, max_length=50)


class MotorStartCompatibilityRequest(Model):
    motor_surge: MotorSurgeRequirement
    inverter: InverterSelector
    battery: BatterySelector | None = None
    battery_series: PositiveInt = 1
    battery_parallel: PositiveInt = 1


class MotorStartCompatibilityResult(Model):
    motor_id: Identifier | None = None
    inverter: EquipmentIdentity
    battery: EquipmentIdentity | None = None
    overall_status: CompatibilityStatus
    checks: list[CompatibilityCheck]
    blockers: list[Identifier]
    warnings: list[Identifier]
    verification_level: VerificationLevel
    confidence: Confidence
    calculated_at: datetime
    engine_version: str

BLOCKER_CODES = frozenset({
    'NO_VALID_STRING_LENGTH',
    'MODULE_STRING_VOC_EXCEEDS_INVERTER_MAX_DC',
    'STRING_VMP_BELOW_MPPT_MIN',
    'STRING_VMP_ABOVE_MPPT_MAX',
    'STRING_VOLTAGE_BELOW_STARTUP',
    'INSUFFICIENT_MPPT_INPUTS',
    'MPPT_CURRENT_EXCEEDED',
    'MPPT_ISC_EXCEEDED',
    'PV_DC_POWER_EXCEEDS_INVERTER_MAX',
    'BATTERY_VOLTAGE_OUT_OF_RANGE',
    'BATTERY_SERIES_LIMIT_EXCEEDED',
    'BATTERY_PARALLEL_LIMIT_EXCEEDED',
    'BATTERY_CHARGE_CURRENT_INSUFFICIENT',
    'BATTERY_CONTINUOUS_CURRENT_INSUFFICIENT',
    'BATTERY_CONTINUOUS_POWER_INSUFFICIENT',
    'BATTERY_PEAK_POWER_INSUFFICIENT',
    'BATTERY_PEAK_DURATION_INSUFFICIENT',
    'BATTERY_CHARGE_POWER_INSUFFICIENT',
    'BATTERY_CHARGE_C_RATE_EXCEEDED',
    'BATTERY_DISCHARGE_C_RATE_EXCEEDED',
    'BATTERY_CHEMISTRY_UNSUPPORTED',
    'BMS_PROTOCOL_UNSUPPORTED',
    'MANUFACTURER_INCOMPATIBLE',
    'INVERTER_SURGE_KVA_INSUFFICIENT',
    'INVERTER_SURGE_DURATION_INSUFFICIENT',
    'BATTERY_MOTOR_START_POWER_INSUFFICIENT',
    'BATTERY_MOTOR_START_CURRENT_INSUFFICIENT',
})

WARNING_CODES = frozenset({
    'MISSING_CRITICAL_SPEC',
    'UNVERIFIED_DATASHEET',
    'THIRD_PARTY_SPEC_SOURCE',
    'ESTIMATED_TEMPERATURE_CONDITION',
    'LOW_VOLTAGE_MARGIN',
    'OUTSIDE_FULL_POWER_MPPT_RANGE',
    'MIXED_ORIENTATION_SAME_MPPT',
    'STRING_LENGTH_MISMATCH_SAME_MPPT',
    'MIXED_MODULE_MODELS_UNVERIFIED',
    'HIGH_DC_AC_RATIO',
    'LOW_DC_AC_RATIO',
    'BATTERY_NOMINAL_VOLTAGE_MISMATCH',
    'MISSING_APPROVED_COMPATIBILITY_LIST',
    'FIRMWARE_COMPATIBILITY_UNVERIFIED',
    'INVERTER_SURGE_KVA_UNVERIFIED',
    'INVERTER_SURGE_DURATION_UNVERIFIED',
    'MOTOR_START_ACTIVE_POWER_UNVERIFIED',
    'BATTERY_MOTOR_START_CURRENT_UNVERIFIED',
})
