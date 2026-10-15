"""Strict typed inputs; field names carry units and unknown values remain None."""
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..engineering_models import (ModuleData, InverterData, FinancialInput,
                                  NonNegative, Positive, Efficiency, Temperature)

Fraction = Annotated[float, Field(ge=0, le=1)]
Identifier = Annotated[str, Field(min_length=1, max_length=128, pattern=r'^[A-Za-z0-9_.:-]+$')]


class Model(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)


class Evidence(Model):
    evidence_id: Identifier
    type: Literal['USER_INPUT', 'MANUFACTURER_DATASHEET', 'MEASURED_DATA', 'EXTERNAL_PROVIDER',
                  'SIMULATION', 'CALCULATION', 'STANDARD', 'CONTRACTUAL_INPUT', 'ASSUMPTION', 'DERIVED_VALUE']
    source: Annotated[str, Field(min_length=1, max_length=512)]
    source_reference: str | None = None
    timestamp: datetime | None = None
    effective_date: str | None = None
    value: float | str | bool | None = None
    unit: str | None = None
    revision: Annotated[int, Field(ge=1, strict=True)] = 1
    notes: str | None = None
    quality: Literal['UNVERIFIED', 'VERIFIED', 'MEASURED'] = 'UNVERIFIED'


class ModuleSpec(Model):
    component_id: Identifier
    revision: Annotated[int, Field(ge=1, strict=True)]
    manufacturer: str | None = None
    model: str | None = None
    technology: str | None = None
    electrical: ModuleData
    width_m: Positive | None = None
    height_m: Positive | None = None
    weight_kg: Positive | None = None
    efficiency: Efficiency | None = None
    noct_c: Temperature | None = None
    power_temperature_coefficient_fraction_per_c: Annotated[float, Field(ge=-0.02, le=0.02)] | None = None
    bifaciality: Fraction | None = None
    degradation_fraction_per_year: Fraction | None = None
    evidence_ids: list[Identifier] = Field(min_length=1, max_length=100)
    parameter_evidence: dict[str, Identifier] = Field(default_factory=dict)


class InverterSpec(Model):
    component_id: Identifier
    revision: Annotated[int, Field(ge=1, strict=True)]
    manufacturer: str | None = None
    model: str | None = None
    electrical: InverterData
    startup_voltage_v: Positive | None = None
    efficiency: Efficiency | None = None
    apparent_power_kva: Positive | None = None
    minimum_power_factor: Efficiency | None = None
    architecture: Literal['STRING', 'CENTRAL', 'UNSPECIFIED'] = 'UNSPECIFIED'
    evidence_ids: list[Identifier] = Field(min_length=1, max_length=100)


class BatterySpec(Model):
    component_id: Identifier
    revision: Annotated[int, Field(ge=1, strict=True)]
    chemistry: str | None = None
    nominal_voltage_v: Positive | None = None
    nominal_energy_kwh: Positive
    charge_power_kw: NonNegative
    discharge_power_kw: NonNegative
    charge_efficiency: Efficiency
    discharge_efficiency: Efficiency
    soc_min: Fraction
    soc_max: Fraction
    initial_soc: Fraction
    reserve_soc: Fraction
    coupling: Literal['AC'] = 'AC'
    bms_compatible: bool | None = None
    pcs_compatible: bool | None = None
    max_c_rate_per_hour: Positive | None = None
    calendar_degradation_fraction_per_year: Fraction | None = None
    warranted_throughput_kwh: Positive | None = None
    warranty_years: Positive | None = None
    evidence_ids: list[Identifier] = Field(min_length=1, max_length=100)

    @model_validator(mode='after')
    def soc_order(self):
        if not self.soc_min <= self.reserve_soc <= self.soc_max or self.soc_min >= self.soc_max:
            raise ValueError('SOC must satisfy min <= reserve <= max with min < max')
        if not self.soc_min <= self.initial_soc <= self.soc_max:
            raise ValueError('Initial SOC outside operating window')
        return self


class SimulationInput(Model):
    timestamps: list[datetime] = Field(min_length=1, max_length=8784)
    pv_ac_kw: list[NonNegative] | None = Field(default=None, max_length=100000)
    load_kw: list[NonNegative] = Field(min_length=1, max_length=100000)
    critical_load_kw: list[NonNegative] | None = Field(default=None, max_length=100000)
    grid_connected: bool
    grid_available: list[bool] | None = Field(default=None, max_length=100000)
    import_limit_kw: NonNegative | None = None
    export_limit_kw: NonNegative | None = None
    battery: BatterySpec | None = None
    strategy: Literal['SELF_CONSUMPTION', 'BACKUP_RESERVE', 'ZERO_EXPORT', 'OFF_GRID_LOAD_FOLLOWING', 'PEAK_REDUCTION']
    timestep_hours: Annotated[float, Field(gt=0, le=24)] = 1.0
    peak_import_target_kw: NonNegative | None = None
    time_basis: Literal['PARTIAL', 'CALENDAR_YEAR']
    timezone: str
    input_source: Annotated[str, Field(min_length=1, max_length=512)]


class CableInput(Model):
    cable_id: Identifier
    one_way_length_m: NonNegative
    section_mm2: Positive
    resistivity_ohm_mm2_per_m: Positive
    resistance_temperature_coefficient_per_c: float
    conductor_temperature_c: Temperature
    reference_temperature_c: Temperature
    current_a: NonNegative
    voltage_v: Positive
    circuit: Literal['DC_TWO_WIRE', 'AC_SINGLE_PHASE_RESISTIVE', 'AC_THREE_PHASE_RESISTIVE']
    operating_hours: NonNegative | None = None
    allowable_voltage_drop_fraction: Fraction | None = None
    reference_ampacity_a: Positive | None = None
    ambient_derating: Efficiency | None = None
    grouping_derating: Efficiency | None = None
    installation_method: str | None = None
    standards_reference: str | None = None
    source: Annotated[str, Field(min_length=1)]


class LayoutInput(Model):
    boundary: dict[str, Any]
    exclusions: list[dict[str, Any]] = Field(default_factory=list, max_length=100)
    crs: Literal['metric', 'EPSG:4326']
    gap_x_m: NonNegative
    gap_y_m: NonNegative
    setback_m: NonNegative
    footprint_rotation_deg: Annotated[float, Field(ge=0, lt=360)]


class LossFactor(Model):
    category: Identifier
    fraction: Annotated[float, Field(ge=0, lt=1)]
    source: Annotated[str, Field(min_length=1, max_length=512)]
    boundary: Literal['AUTO', 'PRE_INVERTER_DC', 'POST_INVERTER_AC'] = 'AUTO'


class LossInput(Model):
    gross_energy_kwh: NonNegative
    basis: Literal['GROSS_BEFORE_LISTED_LOSSES']
    ordered_factors: list[LossFactor] = Field(default_factory=list, max_length=30)


class SolarWeatherInterval(Model):
    timestamp: datetime
    ghi_w_m2: NonNegative
    dni_w_m2: NonNegative
    dhi_w_m2: NonNegative
    ambient_temperature_c: Temperature


class SolarPhysicsProfileInput(Model):
    latitude_deg: Annotated[float, Field(ge=-90, le=90)]
    longitude_deg: Annotated[float, Field(ge=-180, le=180)]
    surface_tilt_deg: Annotated[float, Field(ge=0, le=90)]
    surface_azimuth_deg: Annotated[float, Field(ge=0, lt=360, description='Degrees clockwise from north')]
    albedo: Fraction = 0.2
    physics_engine: Literal['VIDA_SCREENING', 'PVLIB'] = 'VIDA_SCREENING'
    transposition_model: Literal['isotropic', 'haydavies', 'perez'] = 'isotropic'
    timezone: Annotated[str, Field(min_length=1, max_length=128)]
    timestep_hours: Annotated[float, Field(gt=0, le=24)] = 1.0
    time_basis: Literal['PARTIAL', 'CALENDAR_YEAR'] = 'PARTIAL'
    weather: list[SolarWeatherInterval] = Field(min_length=1, max_length=100000)
    input_source: Annotated[str, Field(min_length=1, max_length=512)]


class DesignRequirements(Model):
    project_id: Identifier
    revision: Annotated[int, Field(ge=1, strict=True)]
    project_type: Literal['ROOFTOP', 'GROUND', 'HYBRID', 'OFF_GRID']
    intent: Literal['TARGET_CAPACITY', 'MINIMIZE_CAPEX', 'MAXIMIZE_NPV', 'MINIMIZE_LCOE',
                    'MAXIMIZE_SELF_CONSUMPTION', 'MAXIMIZE_RELIABILITY', 'MINIMIZE_UNSERVED_ENERGY',
                    'ZERO_EXPORT', 'BACKUP', 'OFF_GRID']
    modules: list[ModuleSpec] = Field(min_length=1, max_length=20)
    inverters: list[InverterSpec] = Field(min_length=1, max_length=20)
    modules_per_string_options: list[Annotated[int, Field(ge=1, le=100, strict=True)]] = Field(min_length=1, max_length=20)
    strings_per_mppt_options: list[list[Annotated[int, Field(ge=0, le=20, strict=True)]]] = Field(min_length=1, max_length=20)
    minimum_cell_temperature_c: Temperature
    maximum_cell_temperature_c: Temperature
    target_dc_kwp: Positive | None = None
    max_dc_kwp: Positive | None = None
    dc_ac_ratio_min: Positive | None = None
    dc_ac_ratio_max: Positive | None = None
    layout: LayoutInput | None = None
    solar_physics: SolarPhysicsProfileInput | None = None
    loss_factors: list[LossFactor] = Field(default_factory=list, max_length=30)
    specific_yield_kwh_per_kwp: NonNegative | None = None
    finance: FinancialInput | None = Field(default=None, description='Legacy financial assumptions; annual_generation_kwh is replaced by authoritative compiled yield and retained in calculation trace. Currency remains explicit.')
    simulation: SimulationInput | None = None
    simulation_reference_dc_kwp: Positive | None = None
    module_lock: Identifier | None = None
    inverter_lock: Identifier | None = None
    max_candidates: Annotated[int, Field(ge=1, le=200, strict=True)] = 100
    evidence: list[Evidence] = Field(min_length=1, max_length=1000)
    assumptions: list[str] = Field(default_factory=list, max_length=100)

    @model_validator(mode='after')
    def consistent(self):
        if self.minimum_cell_temperature_c > self.maximum_cell_temperature_c:
            raise ValueError('Minimum temperature exceeds maximum')
        if self.dc_ac_ratio_min is not None and self.dc_ac_ratio_max is not None and self.dc_ac_ratio_min > self.dc_ac_ratio_max:
            raise ValueError('DC/AC bounds reversed')
        if self.intent == 'TARGET_CAPACITY' and self.target_dc_kwp is None:
            raise ValueError('TARGET_CAPACITY requires target_dc_kwp')
        if self.simulation is not None and self.solar_physics is None and self.simulation_reference_dc_kwp is None:
            raise ValueError('Simulation scaling requires explicit reference DC capacity unless solar physics generates the PV profile')
        if self.simulation is not None and self.solar_physics is None and self.simulation.pv_ac_kw is None:
            raise ValueError('Simulation requires pv_ac_kw unless solar physics generates it')
        if self.solar_physics is not None and self.simulation_reference_dc_kwp is not None:
            raise ValueError('Do not supply simulation_reference_dc_kwp with solar physics; the physical profile is candidate-specific')
        if self.solar_physics is not None and self.simulation is not None and self.simulation.pv_ac_kw is not None:
            raise ValueError('Do not mix supplied PV AC profile with solar-physics-generated PV')
        if self.solar_physics is not None and self.simulation is not None:
            weather_times = [w.timestamp for w in self.solar_physics.weather]
            if self.simulation.timestamps != weather_times:
                raise ValueError('Simulation timestamps must exactly match solar_physics weather timestamps')
            if len(self.simulation.load_kw) != len(weather_times):
                raise ValueError('Simulation load profile length must match solar_physics weather profile')
            if not abs(self.simulation.timestep_hours - self.solar_physics.timestep_hours) <= 1e-12:
                raise ValueError('Simulation and solar_physics timestep_hours must match')
            if self.simulation.timezone != self.solar_physics.timezone or self.simulation.time_basis != self.solar_physics.time_basis:
                raise ValueError('Simulation and solar_physics time basis/timezone must match')
        if self.simulation is not None and self.specific_yield_kwh_per_kwp is not None:
            raise ValueError('Choose simulation OR net specific-yield basis; production sources cannot be mixed')
        if self.solar_physics is not None and self.specific_yield_kwh_per_kwp is not None:
            raise ValueError('Choose solar physics OR net specific-yield basis; production sources cannot be mixed')
        if self.loss_factors and self.solar_physics is None:
            raise ValueError('Explicit staged loss factors require solar_physics to avoid double-counting already-net yield/profile inputs')
        already_modeled_losses = {
            'orientation', 'tilt', 'temperature', 'temperature_loss',
            'inverter', 'inverter_efficiency', 'clipping',
        }
        if self.solar_physics is not None and any(f.category.lower() in already_modeled_losses for f in self.loss_factors):
            raise ValueError('Orientation/tilt, temperature, inverter efficiency and clipping are already modeled in the solar physics chain')
        if self.intent == 'ZERO_EXPORT' and (self.simulation is None or self.simulation.strategy != 'ZERO_EXPORT'):
            raise ValueError('ZERO_EXPORT intent requires a ZERO_EXPORT simulation')
        if self.intent == 'OFF_GRID' and (self.simulation is None or self.simulation.grid_connected):
            raise ValueError('OFF_GRID intent requires an off-grid simulation')
        if self.project_type == 'OFF_GRID' and self.simulation is not None and self.simulation.grid_connected:
            raise ValueError('OFF_GRID project cannot connect to grid')
        if self.intent == 'BACKUP' and (self.simulation is None or self.simulation.strategy != 'BACKUP_RESERVE' or self.simulation.critical_load_kw is None or self.simulation.grid_available is None):
            raise ValueError('BACKUP requires reserve dispatch, critical load and explicit outage availability')
        ids = [e.evidence_id for e in self.evidence]
        if len(ids) != len(set(ids)):
            raise ValueError('Duplicate evidence IDs')
        for catalog in (self.modules, self.inverters):
            keys = [(c.component_id, c.revision) for c in catalog]
            if len(keys) != len(set(keys)):
                raise ValueError('Duplicate component revision')
            for c in catalog:
                if not set(c.evidence_ids) <= set(ids):
                    raise ValueError('Missing component evidence reference')
        for m in self.modules:
            if not set(m.parameter_evidence.values()) <= set(ids):
                raise ValueError('Missing parameter evidence reference')
        if self.simulation and self.simulation.battery and not set(self.simulation.battery.evidence_ids) <= set(ids):
            raise ValueError('Missing battery evidence reference')
        return self
