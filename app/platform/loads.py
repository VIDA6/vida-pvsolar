"""Universal load, schedule, profile and motor contracts for Vida PVSolar Phase 7."""
from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import Field, model_validator

from .equipment import CatalogEntryStatus, Confidence, Verification
from .models import Fraction, Identifier, Model

Sector = Literal[
    'RESIDENTIAL', 'OFFICE', 'COMMERCIAL', 'RETAIL', 'RESTAURANT', 'HOTEL',
    'HOSPITAL', 'HEALTHCARE', 'LABORATORY', 'SCHOOL', 'UNIVERSITY',
    'DATA_CENTER', 'TELECOM', 'AGRICULTURE', 'WATER_PUMPING', 'WASTEWATER',
    'INDUSTRIAL', 'FACTORY', 'MINING', 'OIL_GAS', 'WORKSHOP', 'WAREHOUSE',
    'COLD_STORAGE', 'TRANSPORTATION', 'EV_CHARGING', 'MARINE', 'CONSTRUCTION',
]
LoadType = Literal[
    'RESISTIVE', 'INDUCTIVE', 'MOTOR', 'ELECTRONIC', 'RECTIFIER',
    'COMPRESSOR', 'PUMP', 'HVAC', 'LIGHTING', 'IT', 'MEDICAL',
    'PROCESS', 'EV', 'UPS', 'OTHER',
]
Criticality = Literal[
    'NON_CRITICAL', 'IMPORTANT', 'CRITICAL', 'LIFE_SAFETY', 'MISSION_CRITICAL',
]
LoadSourceType = Literal[
    'MEASURED', 'MANUFACTURER_DATASHEET', 'DATABASE',
    'ENGINEERING_DEFAULT', 'ESTIMATED', 'REFERENCE_DATASET', 'USER_INPUT',
]
ElectricalPhase = Literal['SINGLE_PHASE', 'THREE_PHASE', 'DC']
ProfileType = Literal[
    'DETERMINISTIC', 'SCHEDULE_BASED', 'STOCHASTIC',
    'BILL_CALIBRATED', 'MEASURED', 'HYBRID',
]
ProfileSourceType = Literal['MEASURED', 'ESTIMATED', 'USER_INPUT', 'DATABASE', 'HYBRID']
PointQuality = Literal['MEASURED', 'MISSING', 'FILLED', 'ESTIMATED', 'CALCULATED']
StartingMethod = Literal[
    'DOL', 'STAR_DELTA', 'SOFT_STARTER', 'VFD',
    'AUTOTRANSFORMER', 'PART_WINDING', 'OTHER',
]
Positive = Annotated[float, Field(gt=0)]
NonNegative = Annotated[float, Field(ge=0)]
PositiveInt = Annotated[int, Field(gt=0, strict=True)]
PowerFactor = Annotated[float, Field(gt=0, le=1)]
Efficiency = Annotated[float, Field(gt=0, le=1)]

SUPPORTED_SECTORS: tuple[str, ...] = (
    'RESIDENTIAL', 'OFFICE', 'COMMERCIAL', 'RETAIL', 'RESTAURANT', 'HOTEL',
    'HOSPITAL', 'HEALTHCARE', 'LABORATORY', 'SCHOOL', 'UNIVERSITY',
    'DATA_CENTER', 'TELECOM', 'AGRICULTURE', 'WATER_PUMPING', 'WASTEWATER',
    'INDUSTRIAL', 'FACTORY', 'MINING', 'OIL_GAS', 'WORKSHOP', 'WAREHOUSE',
    'COLD_STORAGE', 'TRANSPORTATION', 'EV_CHARGING', 'MARINE', 'CONSTRUCTION',
)
SECTOR_CATEGORY_FOUNDATION: dict[str, tuple[str, ...]] = {
    'RESIDENTIAL': (
        'Lighting', 'TV', 'Desktop', 'Laptop', 'Monitor', 'Router', 'Modem',
        'Refrigerator', 'Freezer', 'Washing Machine', 'Dishwasher', 'Microwave',
        'Electric Oven', 'Electric Stove', 'Kettle', 'Iron', 'Vacuum',
        'Air Conditioner', 'Fan', 'Water Heater', 'Pump', 'Elevator', 'UPS',
        'EV Charger',
    ),
    'OFFICE': (
        'Desktop PC', 'Laptop', 'Monitor', 'Printer', 'Copier', 'Scanner',
        'Router', 'Switch', 'Server', 'UPS', 'Lighting', 'Split AC', 'VRF',
        'AHU', 'Fan', 'Elevator', 'Kitchen Equipment',
    ),
    'COMMERCIAL': (
        'Lighting', 'POS', 'Refrigeration', 'Freezers', 'Display', 'HVAC',
        'Escalator', 'Elevator', 'Signage', 'Security', 'Server', 'UPS',
    ),
    'RETAIL': (
        'Lighting', 'POS', 'Refrigeration', 'Freezers', 'Display', 'HVAC',
        'Escalator', 'Elevator', 'Signage', 'Security', 'Server', 'UPS',
    ),
    'HOSPITAL': (
        'MRI', 'CT Scan', 'X-Ray', 'Ultrasound', 'Ventilator',
        'Patient Monitor', 'Infusion Pump', 'Lab Analyzer', 'Autoclave',
        'Oxygen Concentrator', 'Refrigeration', 'HVAC', 'UPS',
        'Operating Room Loads',
    ),
    'HEALTHCARE': (
        'Diagnostic Equipment', 'Patient Care', 'Laboratory', 'Sterilization',
        'Refrigeration', 'HVAC', 'UPS',
    ),
    'INDUSTRIAL': (
        'Motor', 'Pump', 'Compressor', 'Fan', 'Blower', 'Conveyor', 'CNC',
        'Lathe', 'Milling', 'Welder', 'Crane', 'Hydraulic Unit',
        'Industrial Oven', 'Kiln', 'Chiller', 'Cooling Tower',
        'Process Heater', 'Transformer Loss', 'Instrumentation', 'PLC',
        'Control System',
    ),
    'FACTORY': (
        'Motor', 'Pump', 'Compressor', 'Fan', 'Blower', 'Conveyor', 'CNC',
        'Process Heating', 'Cooling', 'Controls',
    ),
    'AGRICULTURE': (
        'Irrigation Pump', 'Well Pump', 'Greenhouse Fan',
        'Greenhouse Cooling', 'Lighting', 'Cold Storage',
        'Milking Equipment', 'Feed Equipment', 'Ventilation',
    ),
    'TELECOM': (
        'Telecom BTS', 'Rectifier', 'Battery Charger', 'Router', 'Switch',
        'UPS', 'Cooling', 'Lighting',
    ),
    'DATA_CENTER': (
        'Server', 'Rack', 'Router', 'Switch', 'Storage', 'UPS',
        'Cooling', 'CRAC', 'Lighting',
    ),
    'EV_CHARGING': (
        'AC Level 1', 'AC Level 2', 'DC Fast Charging', 'Fleet Charging',
    ),
}
class LoadSource(Model):
    source_id: Identifier
    source_type: LoadSourceType
    source_reference: Annotated[str, Field(min_length=1, max_length=1024)]
    dataset: str | None = None
    document: str | None = None
    page: int | None = Field(default=None, ge=1, strict=True)
    url: str | None = None
    revision: str | None = None
    source_date: date | None = None
    confidence: Confidence = 'UNKNOWN'
    verification_status: Verification = 'UNVERIFIED'
    last_verified: datetime | None = None
    notes: str | None = None

    @model_validator(mode='after')
    def verified_has_date(self):
        if self.verification_status == 'VERIFIED' and self.last_verified is None:
            raise ValueError('VERIFIED source requires last_verified')
        return self


class LoadParameterProvenance(Model):
    parameter_name: Identifier
    source_id: Identifier
    raw_value: str | None = None
    normalized_value: str | None = None
    unit: str | None = None
    page: int | None = Field(default=None, ge=1, strict=True)
    confidence: Confidence = 'UNKNOWN'
    verification_status: Verification = 'UNVERIFIED'


class Seasonality(Model):
    monthly_multiplier: list[NonNegative] = Field(min_length=12, max_length=12)


class ScheduleWindow(Model):
    start_minute: Annotated[int, Field(ge=0, lt=1440, strict=True)]
    end_minute: Annotated[int, Field(gt=0, le=1440, strict=True)]

    @model_validator(mode='after')
    def nonzero_window(self):
        if self.start_minute == self.end_minute:
            raise ValueError('Schedule window cannot have zero duration')
        return self


class ScheduleRule(Model):
    days_of_week: list[Annotated[int, Field(ge=0, le=6, strict=True)]] = Field(
        min_length=1, max_length=7
    )
    months: list[Annotated[int, Field(ge=1, le=12, strict=True)]] = Field(
        default_factory=lambda: list(range(1, 13)), min_length=1, max_length=12
    )
    windows: list[ScheduleWindow] = Field(min_length=1, max_length=24)
    multiplier: Fraction = 1.0

    @model_validator(mode='after')
    def unique(self):
        if len(self.days_of_week) != len(set(self.days_of_week)):
            raise ValueError('Duplicate day-of-week in schedule rule')
        if len(self.months) != len(set(self.months)):
            raise ValueError('Duplicate month in schedule rule')
        return self


class ScheduleTemplate(Model):
    schedule_id: Identifier
    rules: list[ScheduleRule] = Field(default_factory=list, max_length=500)
    holiday_dates: list[date] = Field(default_factory=list, max_length=500)
    holiday_multiplier: Fraction | None = None
    source_type: LoadSourceType = 'USER_INPUT'
    source_reference: str = 'user supplied schedule'
    confidence: Confidence = 'UNKNOWN'
class CyclingPattern(Model):
    duty_cycle: Fraction = 1.0
    on_duration_min: Positive | None = None
    off_duration_min: Positive | None = None

    @model_validator(mode='after')
    def consistency(self):
        if (self.on_duration_min is None) != (self.off_duration_min is None):
            raise ValueError('on_duration_min and off_duration_min must be supplied together')
        if self.on_duration_min is not None:
            derived = self.on_duration_min / (self.on_duration_min + self.off_duration_min)
            if abs(derived - self.duty_cycle) > 0.02:
                raise ValueError('duty_cycle conflicts with on/off durations')
        return self


class StochasticLoadFoundation(Model):
    occupancy_reference: str | None = None
    start_time_distribution: str | None = None
    duration_distribution: str | None = None
    event_probability: Fraction | None = None
    random_seed: int | None = Field(default=None, ge=0, strict=True)


class EVChargingSpec(Model):
    arrival_minute: Annotated[int, Field(ge=0, lt=1440, strict=True)] | None = None
    departure_minute: Annotated[int, Field(ge=0, lt=1440, strict=True)] | None = None
    energy_required_kwh: Positive | None = None
    actual_power_w: Positive | None = None


class MotorModel(Model):
    motor_id: Identifier
    rated_power_kw: Positive
    rated_current_a: Positive | None = None
    voltage_v: Positive
    phase: Literal['SINGLE_PHASE', 'THREE_PHASE']
    frequency_hz: Positive
    power_factor: PowerFactor | None = None
    efficiency: Efficiency | None = None
    starting_method: StartingMethod
    starting_current_a: Positive | None = None
    starting_current_multiplier: Positive | None = None
    starting_power_kw: Positive | None = None
    starting_kva: Positive | None = None
    starting_pf: PowerFactor | None = None
    start_duration_sec: Positive | None = None
    starting_torque_percent: NonNegative | None = None
    locked_rotor_current_a: Positive | None = None
    locked_rotor_kva: Positive | None = None
    starts_per_hour: NonNegative | None = None
    simultaneous_start_group: str | None = None
    start_delay_sec: NonNegative = 0.0
    sequence: int | None = Field(default=None, ge=1, strict=True)
    priority: int | None = Field(default=None, ge=1, strict=True)
    source: LoadSource
    starting_parameter_source: LoadSource | None = None
    engineering_default_multiplier: Positive | None = None

    @model_validator(mode='after')
    def motor_evidence_rules(self):
        if self.engineering_default_multiplier is not None:
            src = self.starting_parameter_source or self.source
            if src.source_type != 'ENGINEERING_DEFAULT':
                raise ValueError('engineering_default_multiplier requires ENGINEERING_DEFAULT provenance')
        if self.starting_current_a is None and self.starting_current_multiplier is None and self.engineering_default_multiplier is None:
            if self.starting_kva is None:
                raise ValueError(
                    'Motor requires starting current, starting multiplier, starting kVA, or an explicit engineering default multiplier'
                )
        return self
class LoadCatalogRecord(Model):
    load_id: Identifier
    revision: Annotated[int, Field(ge=1, strict=True)]
    sector: Sector
    category: Annotated[str, Field(min_length=1, max_length=128)]
    subcategory: Annotated[str, Field(min_length=1, max_length=128)]
    load_type: LoadType
    device_name: Annotated[str, Field(min_length=1, max_length=256)]
    generic_name: Annotated[str, Field(min_length=1, max_length=256)]
    manufacturer: str | None = None
    model: str | None = None
    rated_power_w: Positive | None = None
    typical_power_w: Positive | None = None
    min_power_w: NonNegative | None = None
    max_power_w: Positive | None = None
    standby_power_w: NonNegative | None = None
    voltage_v: Positive | None = None
    phase: ElectricalPhase | None = None
    frequency_hz: Positive | None = None
    power_factor: PowerFactor | None = None
    efficiency: Efficiency | None = None
    motor_load: bool = False
    criticality: Criticality = 'NON_CRITICAL'
    interruptible_load: bool = False
    cycling: CyclingPattern = Field(default_factory=CyclingPattern)
    operating_hours_per_day: Annotated[float, Field(ge=0, le=24)] | None = None
    day_operation: bool | None = None
    night_operation: bool | None = None
    weekday_profile: str | None = None
    weekend_profile: str | None = None
    seasonality: Seasonality | None = None
    starting_power_w: Positive | None = None
    starting_current_a: Positive | None = None
    starting_current_multiplier: Positive | None = None
    starting_kva: Positive | None = None
    ev_charging: EVChargingSpec | None = None
    stochastic_foundation: StochasticLoadFoundation | None = None
    catalog_status: CatalogEntryStatus = 'UNKNOWN'
    verification_status: Verification = 'UNVERIFIED'
    confidence: Confidence = 'UNKNOWN'
    last_verified: datetime | None = None
    sources: list[LoadSource] = Field(min_length=1, max_length=100)
    parameter_provenance: list[LoadParameterProvenance] = Field(default_factory=list, max_length=500)

    @model_validator(mode='after')
    def catalog_consistency(self):
        if self.verification_status == 'VERIFIED':
            if self.last_verified is None:
                raise ValueError('VERIFIED load requires last_verified')
            if not any(s.verification_status == 'VERIFIED' for s in self.sources):
                raise ValueError('VERIFIED load requires a VERIFIED source')
        if self.min_power_w is not None and self.max_power_w is not None and self.min_power_w > self.max_power_w:
            raise ValueError('min_power_w exceeds max_power_w')
        if self.typical_power_w is not None:
            if self.min_power_w is not None and self.typical_power_w < self.min_power_w:
                raise ValueError('typical_power_w below min_power_w')
            if self.max_power_w is not None and self.typical_power_w > self.max_power_w:
                raise ValueError('typical_power_w above max_power_w')
        ids = [s.source_id for s in self.sources]
        if len(ids) != len(set(ids)):
            raise ValueError('Duplicate load source IDs')
        if not {p.source_id for p in self.parameter_provenance} <= set(ids):
            raise ValueError('Load parameter provenance references missing source')
        return self
class ProjectLoadInstance(Model):
    instance_id: Identifier
    load_catalog_id: Identifier | None = None
    load_catalog_revision: Annotated[int, Field(ge=1, strict=True)] | None = None
    name: Annotated[str, Field(min_length=1, max_length=256)]
    count: PositiveInt = 1
    rated_power_w: Positive | None = None
    typical_power_w: Positive
    standby_power_w: NonNegative = 0.0
    voltage_v: Positive | None = None
    phase: ElectricalPhase | None = None
    frequency_hz: Positive | None = None
    power_factor: PowerFactor | None = None
    operating_hours_per_day: Annotated[float, Field(ge=0, le=24)] | None = None
    cycling: CyclingPattern = Field(default_factory=CyclingPattern)
    criticality: Criticality = 'NON_CRITICAL'
    schedule: ScheduleTemplate | None = None
    seasonality: Seasonality | None = None
    day_night_pattern: Literal['DAY', 'NIGHT', 'MIXED', 'UNSPECIFIED'] = 'UNSPECIFIED'
    motor_parameters: MotorModel | None = None
    coincidence_factor: Fraction = 1.0
    diversity_factor: Positive = 1.0
    simultaneous_operation_group: str | None = None
    phase_assignment: Literal['L1', 'L2', 'L3', 'THREE_PHASE', 'DC', 'UNASSIGNED'] = 'UNASSIGNED'
    source_type: LoadSourceType = 'USER_INPUT'
    source_reference: Annotated[str, Field(min_length=1, max_length=1024)] = 'user project load'
    confidence: Confidence = 'UNKNOWN'

    @model_validator(mode='after')
    def instance_consistency(self):
        if self.load_catalog_revision is not None and self.load_catalog_id is None:
            raise ValueError('load_catalog_revision requires load_catalog_id')
        if self.motor_parameters is not None and self.motor_parameters.rated_power_kw * 1000 > self.typical_power_w * 20:
            raise ValueError('Motor rated power is implausibly inconsistent with project load typical power')
        return self


class ProfilePeriod(Model):
    start: datetime
    end: datetime

    @model_validator(mode='after')
    def order(self):
        if self.start.tzinfo is None or self.end.tzinfo is None:
            raise ValueError('Profile period timestamps must be timezone-aware')
        if self.end <= self.start:
            raise ValueError('Profile period end must be after start')
        return self


class DayNightWindow(Model):
    day_start_minute: Annotated[int, Field(ge=0, lt=1440, strict=True)] = 360
    day_end_minute: Annotated[int, Field(gt=0, le=1440, strict=True)] = 1080
    source_type: LoadSourceType = 'ENGINEERING_DEFAULT'
    source_reference: str = 'default 06:00-18:00 local day window'

    @model_validator(mode='after')
    def nonzero(self):
        if self.day_start_minute == self.day_end_minute:
            raise ValueError('Day window cannot have zero duration')
        return self


class LoadProfileGenerateRequest(Model):
    instances: list[ProjectLoadInstance] = Field(min_length=1, max_length=10000)
    resolution: Literal['15_MIN', 'HOURLY', 'DAILY', 'MONTHLY']
    timezone: Annotated[str, Field(min_length=1, max_length=128)]
    profile_type: Literal['DETERMINISTIC', 'SCHEDULE_BASED'] = 'SCHEDULE_BASED'
    time_basis: Literal['PARTIAL', 'CALENDAR_YEAR'] = 'PARTIAL'
    period: ProfilePeriod | None = None
    calendar_year: int | None = Field(default=None, ge=1900, le=2200, strict=True)
    day_night_window: DayNightWindow = Field(default_factory=DayNightWindow)

    @model_validator(mode='after')
    def period_rule(self):
        if self.time_basis == 'CALENDAR_YEAR':
            if self.calendar_year is None or self.period is not None:
                raise ValueError('CALENDAR_YEAR requires calendar_year and no explicit period')
        else:
            if self.period is None or self.calendar_year is not None:
                raise ValueError('PARTIAL requires period and no calendar_year')
        return self
class ProfilePoint(Model):
    timestamp: datetime
    power_kw: NonNegative | None
    energy_kwh: NonNegative | None
    reactive_power_kvar: float | None = None
    apparent_power_kva: NonNegative | None = None
    quality: PointQuality = 'CALCULATED'


class LoadProfileResult(Model):
    profile_type: ProfileType
    resolution: Literal['15_MIN', 'HOURLY', 'DAILY', 'MONTHLY']
    timezone: str
    source_type: ProfileSourceType
    confidence: Confidence
    points: list[ProfilePoint] = Field(min_length=1, max_length=100000)
    total_energy_kwh: NonNegative
    peak_kw: NonNegative
    peak_kva: NonNegative | None = None
    instantaneous_peak_kw: NonNegative | None = None
    peak_15min_kw: NonNegative | None = None
    peak_hourly_kw: NonNegative | None = None
    day_start_minute: Annotated[int, Field(ge=0, lt=1440, strict=True)] = 360
    day_end_minute: Annotated[int, Field(gt=0, le=1440, strict=True)] = 1080
    day_night_source_reference: str = 'default 06:00-18:00 local day window'
    day_energy_kwh: NonNegative
    night_energy_kwh: NonNegative
    critical_energy_kwh: NonNegative
    noncritical_energy_kwh: NonNegative
    load_factor: Fraction | None = None
    complete_for_simulation: bool
    assumptions: list[str] = Field(default_factory=list, max_length=100)
    warnings: list[str] = Field(default_factory=list, max_length=100)


class BillingMonth(Model):
    month: Annotated[str, Field(pattern=r'^\d{4}-\d{2}$')]
    monthly_kwh: NonNegative
    billing_days: PositiveInt | None = None
    monthly_peak_kw: NonNegative | None = None


class BillCalibrationRequest(Model):
    template: LoadProfileResult
    bills: list[BillingMonth] = Field(min_length=1, max_length=120)


class MeasuredPoint(Model):
    timestamp: datetime
    power_kw: NonNegative | None = None
    energy_kwh: NonNegative | None = None
    quality: Literal['MEASURED', 'MISSING', 'FILLED', 'ESTIMATED'] = 'MEASURED'

    @model_validator(mode='after')
    def timestamp_and_value(self):
        if self.timestamp.tzinfo is None:
            raise ValueError('Measured timestamp must be timezone-aware')
        if self.quality != 'MISSING' and self.power_kw is None and self.energy_kwh is None:
            raise ValueError('Non-missing measured point requires power or energy')
        return self


class MeasuredProfileRequest(Model):
    points: list[MeasuredPoint] = Field(min_length=1, max_length=100000)
    resolution: Literal['15_MIN', 'HOURLY', 'DAILY', 'MONTHLY']
    timezone: str
    source_reference: Annotated[str, Field(min_length=1, max_length=1024)]
    confidence: Confidence = 'HIGH'
    day_night_window: DayNightWindow = Field(default_factory=DayNightWindow)


class AggregateProfilesRequest(Model):
    profiles: list[LoadProfileResult] = Field(min_length=1, max_length=1000)
class MotorStartResult(Model):
    motor_id: Identifier
    rated_kw: Positive
    rated_current_a: Positive
    starting_current_a: Positive
    starting_multiplier: Positive
    starting_kva: Positive
    starting_kw: Positive | None = None
    start_duration_sec: Positive | None = None
    starting_method: StartingMethod
    phase: Literal['SINGLE_PHASE', 'THREE_PHASE']
    voltage_v: Positive
    source_type: LoadSourceType
    source_reference: str
    verification_status: Verification
    confidence: Confidence
    assumptions: list[str] = Field(default_factory=list, max_length=50)
    warnings: list[str] = Field(default_factory=list, max_length=50)
    simultaneous_start_group: str | None = None
    start_delay_sec: NonNegative = 0.0
    sequence: int | None = None
    priority: int | None = None


class MotorStartEvent(Model):
    motor_id: Identifier
    start_offset_sec: NonNegative
    starting_kva: Positive
    starting_kw: Positive | None = None
    starting_current_a: Positive
    duration_sec: Positive
    voltage_v: Positive
    phase: Literal['SINGLE_PHASE', 'THREE_PHASE']
    starting_method: StartingMethod
    simultaneous_start_group: str | None = None


class MotorAggregateResult(Model):
    events: list[MotorStartEvent] = Field(min_length=1, max_length=10000)
    largest_motor_start_kva: Positive
    largest_simultaneous_group_kva: Positive
    worst_case_starting_kva: Positive
    worst_case_starting_kw: Positive | None = None
    worst_case_starting_current_a: Positive | None = None
    worst_case_window_start_sec: NonNegative
    simultaneous_group: str | None = None
    assumptions: list[str] = Field(default_factory=list, max_length=50)
    warnings: list[str] = Field(default_factory=list, max_length=50)


class ProjectLoadSummary(Model):
    connected_load_kw: NonNegative
    estimated_peak_kw: NonNegative
    peak_kva: NonNegative | None = None
    daily_energy_kwh: NonNegative
    annual_energy_kwh: NonNegative | None = None
    day_energy_kwh: NonNegative
    night_energy_kwh: NonNegative
    critical_energy_kwh: NonNegative
    noncritical_energy_kwh: NonNegative
    motor_running_kw: NonNegative
    largest_motor_kw: NonNegative
    largest_starting_kva: NonNegative
    phase_connected_kw: dict[str, NonNegative] = Field(default_factory=dict)
    phase_imbalance_percent: NonNegative | None = None


class ProjectLoadSummaryRequest(Model):
    instances: list[ProjectLoadInstance] = Field(min_length=1, max_length=10000)
    profile: LoadProfileResult
    motor_start_summary: MotorAggregateResult | None = None


class MotorAggregateRequest(Model):
    motors: list[MotorModel] = Field(min_length=1, max_length=10000)
