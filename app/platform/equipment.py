"""Typed master-equipment catalog records with source provenance."""
from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import Field, model_validator

from .models import Model, Identifier, Fraction
from ..engineering_models import NonNegative, Positive, Efficiency

Verification = Literal['UNVERIFIED', 'VERIFIED', 'STALE', 'CONFLICTING']
CatalogEntryStatus = Literal[
    'VERIFIED', 'LEGACY_VERIFIED_SOURCE', 'UNVERIFIED', 'CONFLICTED',
    'DISCONTINUED', 'OBSOLETE', 'UNKNOWN',
]
Confidence = Literal['HIGH', 'MEDIUM', 'LOW', 'UNKNOWN']
Lifecycle = Literal['ACTIVE', 'DISCONTINUED', 'UNKNOWN']
ConflictStatus = Literal['NONE', 'OPEN', 'RESOLVED', 'ACCEPTED_DIFFERENCE']
SourceType = Literal[
    'CEC', 'SAM', 'PVSYST_PAN', 'PVSYST_OND',
    'OFFICIAL_MANUFACTURER', 'MANUFACTURER_DATASHEET',
    'MANUFACTURER_MANUAL', 'CERTIFICATION',
    'OFFICIAL_DISTRIBUTOR', 'THIRD_PARTY', 'REFERENCE_DATASET',
    'ENGINEERING_DEFAULT', 'USER_SUPPLIED',
]


class EquipmentProvenance(Model):
    source_id: Identifier
    source_type: SourceType
    source_reference: Annotated[str, Field(min_length=1, max_length=1024)]
    source_date: date | None = None
    document_hash: Annotated[str, Field(min_length=8, max_length=128)] | None = None
    document_revision: Annotated[str, Field(min_length=1, max_length=128)] | None = None
    verification_status: Verification = 'UNVERIFIED'
    last_verified: datetime | None = None
    confidence: Confidence = 'UNKNOWN'
    notes: str | None = None
    @model_validator(mode='after')
    def verified_has_timestamp(self):
        if self.verification_status != 'VERIFIED':
            return self
        if self.last_verified is None:
            raise ValueError('VERIFIED source requires last_verified')
        return self


class EquipmentParameterProvenance(Model):
    parameter_name: Identifier
    source_id: Identifier
    page: int | None = Field(default=None, ge=1, strict=True)
    raw_label: str | None = None
    raw_value: str | None = None
    normalized_value: str | None = None
    unit: str | None = None
    extraction_method: Annotated[str, Field(min_length=1, max_length=128)]
    verification_status: Verification = 'UNVERIFIED'
    confidence: Confidence = 'UNKNOWN'


class EquipmentRecord(Model):
    catalog_id: Identifier
    revision: Annotated[int, Field(ge=1, strict=True)]
    equipment_type: Literal['PV_MODULE', 'INVERTER', 'BATTERY']
    manufacturer: Annotated[str, Field(min_length=1, max_length=256)]
    series: Annotated[str, Field(min_length=1, max_length=256)] | None = None
    model: Annotated[str, Field(min_length=1, max_length=256)]
    lifecycle_status: Lifecycle = 'UNKNOWN'
    catalog_status: CatalogEntryStatus = 'UNKNOWN'
    verification_status: Verification = 'UNVERIFIED'
    last_verified: datetime | None = None
    confidence: Confidence = 'UNKNOWN'
    effective_date: date | None = None
    superseded_revision: int | None = Field(default=None, ge=1, strict=True)
    ingestion_timestamp: datetime | None = None
    conflict_status: ConflictStatus = 'NONE'
    sources: list[EquipmentProvenance] = Field(min_length=1, max_length=100)
    parameter_provenance: list[EquipmentParameterProvenance] = Field(
        default_factory=list, max_length=1000
    )

    @model_validator(mode='after')
    def record_verification_is_evidenced(self):
        if self.verification_status == 'VERIFIED':
            if self.last_verified is None:
                raise ValueError('VERIFIED equipment requires last_verified')
            if not any(s.verification_status == 'VERIFIED' for s in self.sources):
                raise ValueError('VERIFIED equipment requires a VERIFIED source')
        if self.superseded_revision is not None and self.superseded_revision >= self.revision:
            raise ValueError('superseded_revision must be older than revision')
        if self.conflict_status == 'OPEN' and self.verification_status == 'VERIFIED':
            raise ValueError('Open conflicts cannot be marked VERIFIED')
        ids = [s.source_id for s in self.sources]
        if len(ids) != len(set(ids)):
            raise ValueError('Duplicate equipment source_id')
        known_sources = set(ids)
        if any(p.source_id not in known_sources for p in self.parameter_provenance):
            raise ValueError('Parameter provenance references unknown source_id')
        keys = [
            (p.parameter_name, p.source_id, p.extraction_method)
            for p in self.parameter_provenance
        ]
        if len(keys) != len(set(keys)):
            raise ValueError('Duplicate parameter provenance key')
        return self
class PVModuleCatalogRecord(EquipmentRecord):
    equipment_type: Literal['PV_MODULE'] = 'PV_MODULE'
    technology: str | None = None
    cell_type: str | None = None
    pmax_w: Positive | None = None
    voc_v: Positive | None = None
    vmp_v: Positive | None = None
    isc_a: Positive | None = None
    imp_a: Positive | None = None
    efficiency_fraction: Efficiency | None = None
    pmax_temp_coeff_per_c: float | None = Field(default=None, ge=-0.05, le=0.05)
    voc_temp_coeff_per_c: float | None = Field(default=None, ge=-0.05, le=0.05)
    vmp_temp_coeff_per_c: float | None = Field(default=None, ge=-0.05, le=0.05)
    isc_temp_coeff_per_c: float | None = Field(default=None, ge=-0.05, le=0.05)
    noct_c: float | None = Field(default=None, ge=-100, le=150)
    nmot_c: float | None = Field(default=None, ge=-100, le=150)
    max_system_voltage_v: Positive | None = None
    max_fuse_a: Positive | None = None
    width_m: Positive | None = None
    height_m: Positive | None = None
    thickness_m: Positive | None = None
    weight_kg: Positive | None = None
    cell_count: int | None = Field(default=None, gt=0, le=1000, strict=True)
    connector: str | None = None
    mechanical_load_pa: Positive | None = None
    operating_temperature_min_c: float | None = Field(default=None, ge=-100, le=150)
    operating_temperature_max_c: float | None = Field(default=None, ge=-100, le=150)
    bifacial: bool | None = None
    bifaciality_fraction: Fraction | None = None
    warranty_years: NonNegative | None = None
    certifications: list[str] = Field(default_factory=list, max_length=100)
class InverterCatalogRecord(EquipmentRecord):
    equipment_type: Literal['INVERTER'] = 'INVERTER'
    inverter_type: Literal['STRING', 'CENTRAL', 'HYBRID', 'MICRO', 'OTHER'] | None = None
    operating_mode: Literal['GRID_TIED', 'OFF_GRID', 'HYBRID', 'UNKNOWN'] | None = None
    rated_ac_power_kw: Positive | None = None
    max_ac_power_kw: Positive | None = None
    max_apparent_power_kva: Positive | None = None
    ac_voltage_v: Positive | None = None
    ac_phase: Literal['SINGLE_PHASE', 'THREE_PHASE'] | None = None
    frequency_hz: Positive | None = None
    rated_ac_current_a: Positive | None = None
    grid_connection: str | None = None
    rated_dc_power_kw: Positive | None = None
    max_dc_power_kw: Positive | None = None
    max_dc_voltage_v: Positive | None = None
    startup_voltage_v: Positive | None = None
    nominal_dc_voltage_v: Positive | None = None
    mppt_min_voltage_v: Positive | None = None
    mppt_max_voltage_v: Positive | None = None
    full_power_mppt_min_voltage_v: Positive | None = None
    full_power_mppt_max_voltage_v: Positive | None = None
    mppt_count: int | None = Field(default=None, gt=0, le=1000, strict=True)
    inputs_per_mppt: int | None = Field(default=None, gt=0, le=1000, strict=True)
    input_count: int | None = Field(default=None, gt=0, le=10000, strict=True)
    max_current_per_mppt_a: Positive | None = None
    max_isc_per_mppt_a: Positive | None = None
    efficiency_fraction: Efficiency | None = None
    euro_efficiency_fraction: Efficiency | None = None
    power_factor_min: float | None = Field(default=None, ge=-1, le=1)
    power_factor_max: float | None = Field(default=None, ge=-1, le=1)
    thd_fraction: Fraction | None = None
    surge_power_kw: NonNegative | None = None
    surge_apparent_power_kva: NonNegative | None = None
    overload_fraction: NonNegative | None = None
    battery_voltage_min_v: Positive | None = None
    battery_voltage_max_v: Positive | None = None
    battery_current_max_a: Positive | None = None
    charge_current_max_a: Positive | None = None
    discharge_current_max_a: Positive | None = None
    battery_charge_power_max_kw: Positive | None = None
    battery_discharge_power_max_kw: Positive | None = None
    surge_duration_s: Positive | None = None
    can_supported: bool | None = None
    rs485_supported: bool | None = None
    modbus_supported: bool | None = None
    supported_battery_chemistries: list[str] = Field(default_factory=list, max_length=100)
    approved_batteries: list[str] = Field(default_factory=list, max_length=1000)
    incompatible_batteries: list[str] = Field(default_factory=list, max_length=1000)
    minimum_bms_firmware: str | None = None
    protocol_version: str | None = None
    ip_rating: str | None = None
    operating_temperature_min_c: float | None = Field(default=None, ge=-100, le=150)
    operating_temperature_max_c: float | None = Field(default=None, ge=-100, le=150)
    width_m: Positive | None = None
    height_m: Positive | None = None
    depth_m: Positive | None = None
    weight_kg: Positive | None = None

    @model_validator(mode='after')
    def ordered_windows(self):
        if self.mppt_min_voltage_v and self.mppt_max_voltage_v:
            if self.mppt_min_voltage_v > self.mppt_max_voltage_v:
                raise ValueError('MPPT minimum exceeds maximum')
        if self.full_power_mppt_min_voltage_v and self.full_power_mppt_max_voltage_v:
            if self.full_power_mppt_min_voltage_v > self.full_power_mppt_max_voltage_v:
                raise ValueError('Full-power MPPT minimum exceeds maximum')
        if self.power_factor_min is not None and self.power_factor_max is not None:
            if self.power_factor_min > self.power_factor_max:
                raise ValueError('Power-factor minimum exceeds maximum')
        if self.battery_voltage_min_v and self.battery_voltage_max_v:
            if self.battery_voltage_min_v > self.battery_voltage_max_v:
                raise ValueError('Battery voltage minimum exceeds maximum')
        return self
class BatteryCatalogRecord(EquipmentRecord):
    equipment_type: Literal['BATTERY'] = 'BATTERY'
    battery_architecture: Literal[
        'LV_BATTERY', 'HV_BATTERY', 'RACK_BATTERY', 'BATTERY_MODULE',
        'BATTERY_CABINET', 'INTEGRATED_BESS', 'UNKNOWN',
    ] | None = None
    chemistry: str | None = None
    vmin_v: Positive | None = None
    vnom_v: Positive | None = None
    vmax_v: Positive | None = None
    capacity_ah: Positive | None = None
    nominal_energy_kwh: Positive | None = None
    usable_energy_kwh: Positive | None = None
    continuous_current_a: Positive | None = None
    peak_current_a: Positive | None = None
    charge_current_max_a: Positive | None = None
    discharge_current_max_a: Positive | None = None
    continuous_power_kw: Positive | None = None
    peak_power_kw: Positive | None = None
    charge_power_max_kw: Positive | None = None
    peak_duration_s: Positive | None = None
    c_rate: Positive | None = None
    charge_c_rate: Positive | None = None
    discharge_c_rate: Positive | None = None
    dod_fraction: Fraction | None = None
    soc_min_fraction: Fraction | None = None
    soc_max_fraction: Fraction | None = None
    round_trip_efficiency: Efficiency | None = None
    cycle_life: NonNegative | None = None
    series_limit: int | None = Field(default=None, gt=0, strict=True)
    parallel_limit: int | None = Field(default=None, gt=0, strict=True)
    bms: str | None = None
    can_supported: bool | None = None
    rs485_supported: bool | None = None
    modbus_supported: bool | None = None
    minimum_inverter_firmware: str | None = None
    protocol_version: str | None = None
    ip_rating: str | None = None
    operating_temperature_min_c: float | None = Field(default=None, ge=-100, le=150)
    operating_temperature_max_c: float | None = Field(default=None, ge=-100, le=150)
    width_m: Positive | None = None
    height_m: Positive | None = None
    depth_m: Positive | None = None
    weight_kg: Positive | None = None
    warranty_years: NonNegative | None = None
    compatible_inverters: list[str] = Field(default_factory=list, max_length=1000)
    incompatible_inverters: list[str] = Field(default_factory=list, max_length=1000)
    @model_validator(mode='after')
    def ordered_limits(self):
        voltages = [self.vmin_v, self.vnom_v, self.vmax_v]
        if all(v is not None for v in voltages):
            if not self.vmin_v <= self.vnom_v <= self.vmax_v:
                raise ValueError('Battery voltage order must be Vmin <= Vnom <= Vmax')
        if self.nominal_energy_kwh and self.usable_energy_kwh:
            if self.usable_energy_kwh > self.nominal_energy_kwh:
                raise ValueError('Usable energy exceeds nominal energy')
        if self.continuous_current_a and self.peak_current_a:
            if self.peak_current_a < self.continuous_current_a:
                raise ValueError('Peak current below continuous current')
        if self.continuous_power_kw and self.peak_power_kw:
            if self.peak_power_kw < self.continuous_power_kw:
                raise ValueError('Peak power below continuous power')
        if self.soc_min_fraction is not None and self.soc_max_fraction is not None:
            if self.soc_min_fraction > self.soc_max_fraction:
                raise ValueError('SOC minimum exceeds maximum')
        if self.operating_temperature_min_c is not None and self.operating_temperature_max_c is not None:
            if self.operating_temperature_min_c > self.operating_temperature_max_c:
                raise ValueError('Operating temperature minimum exceeds maximum')
        return self


CatalogRecord = PVModuleCatalogRecord | InverterCatalogRecord | BatteryCatalogRecord
