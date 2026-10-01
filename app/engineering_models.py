"""Validated, unit-explicit inputs shared by calculation services and MCP."""
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Positive = Annotated[float, Field(gt=0)]
NonNegative = Annotated[float, Field(ge=0)]
Fraction = Annotated[float, Field(ge=0, lt=1)]
Efficiency = Annotated[float, Field(gt=0, le=1)]
Count = Annotated[int, Field(gt=0, le=100000, strict=True)]
Temperature = Annotated[float, Field(ge=-100, le=150)]


class InputModel(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)
    input_source: str = 'caller-supplied; not independently verified'


class SystemSizingInput(InputModel):
    required_daily_energy_kwh: Positive | None = None
    required_annual_energy_kwh: Positive | None = None
    peak_load_kw: Positive | None = None
    module_power_w: Positive | None = None
    available_area_m2: NonNegative | None = None
    module_area_m2: Positive | None = None
    target_dc_ac_ratio: Positive | None = None
    specific_yield_kwh_per_kwp: Positive | None = None
    reserve_fraction: Fraction = 0


class ModuleData(InputModel):
    voc_v: Positive | None = None
    vmp_v: Positive | None = None
    isc_a: Positive | None = None
    imp_a: Positive | None = None
    voc_temperature_coefficient: float | None = None
    vmp_temperature_coefficient: float | None = None
    coefficient_unit: Literal['percent_per_c', 'volt_per_c'] | None = None
    reference_temperature_c: Temperature | None = None
    power_w: Positive | None = None

    @model_validator(mode='after')
    def consistent(self):
        if self.voc_v is not None and self.vmp_v is not None and self.vmp_v >= self.voc_v:
            raise ValueError('Vmp must be less than Voc')
        if self.isc_a is not None and self.imp_a is not None and self.imp_a > self.isc_a:
            raise ValueError('Imp cannot exceed Isc')
        return self


class InverterData(InputModel):
    max_dc_voltage_v: Positive | None = None
    mppt_min_voltage_v: Positive | None = None
    mppt_max_voltage_v: Positive | None = None
    max_input_current_a: Positive | None = None
    max_short_circuit_current_a: Positive | None = None
    current_limit_scope: Literal['per_mppt', 'total'] | None = None
    mppt_count: Count | None = None
    inputs_per_mppt: Count | None = None
    input_count: Count | None = None
    ac_nominal_power_kw: Positive | None = None
    max_dc_power_kw: Positive | None = None

    @model_validator(mode='after')
    def consistent(self):
        if self.mppt_min_voltage_v is not None and self.mppt_max_voltage_v is not None:
            if self.mppt_min_voltage_v > self.mppt_max_voltage_v:
                raise ValueError('MPPT minimum cannot exceed maximum')
        if self.max_dc_voltage_v is not None and self.mppt_max_voltage_v is not None:
            if self.mppt_max_voltage_v > self.max_dc_voltage_v:
                raise ValueError('MPPT maximum cannot exceed absolute DC maximum')
        return self


class StringSizingInput(InputModel):
    module: ModuleData = Field(default_factory=ModuleData)
    inverter: InverterData = Field(default_factory=InverterData)
    minimum_cell_temperature_c: Temperature | None = None
    maximum_cell_temperature_c: Temperature | None = None
    modules_per_string: Count | None = None
    parallel_strings: Count | None = None

    @model_validator(mode='after')
    def ordered_temperatures(self):
        if self.minimum_cell_temperature_c is not None and self.maximum_cell_temperature_c is not None:
            if self.minimum_cell_temperature_c > self.maximum_cell_temperature_c:
                raise ValueError('Minimum cell temperature exceeds maximum')
        return self


class InverterCompatibilityInput(StringSizingInput):
    strings_per_mppt: list[Annotated[int, Field(ge=0, le=100000, strict=True)]] | None = Field(default=None, min_length=1, max_length=1000)
    pv_dc_nominal_power_kw: Positive | None = None
    dc_ac_ratio_min: Positive | None = None
    dc_ac_ratio_max: Positive | None = None

    @model_validator(mode='after')
    def ratio_order(self):
        if self.dc_ac_ratio_min is not None and self.dc_ac_ratio_max is not None:
            if self.dc_ac_ratio_min > self.dc_ac_ratio_max:
                raise ValueError('DC/AC ratio minimum exceeds maximum')
        if self.parallel_strings is not None:
            raise ValueError('Use strings_per_mppt for inverter compatibility')
        return self


class BessSizingInput(InputModel):
    required_energy_kwh: Positive | None = None
    peak_power_kw: Positive | None = None
    autonomy_hours: Positive | None = None
    nominal_system_voltage_v: Positive | None = None
    usable_dod: Efficiency | None = None
    discharge_efficiency: Efficiency | None = None
    round_trip_efficiency: Efficiency | None = None
    reserve_fraction: Fraction = 0
    battery_module_energy_kwh: Positive | None = None
    battery_module_voltage_v: Positive | None = None
    module_max_continuous_power_kw: Positive | None = None
    max_c_rate: Positive | None = None
    series_connection_supported: bool | None = None
    max_modules_in_series: Count | None = None
    max_parallel_strings: Count | None = None
    bms_compatible: bool | None = None


class PVGISInput(InputModel):
    latitude: Annotated[float, Field(ge=-90, le=90)]
    longitude: Annotated[float, Field(ge=-180, le=180)]
    tilt_deg: Annotated[float, Field(ge=0, le=90)]
    azimuth_deg: Annotated[float, Field(ge=-180, le=180, description='PVGIS convention: 0 south, -90 east, +90 west')]
    peak_power_kwp: Positive
    system_loss_percent: Annotated[float, Field(ge=0, lt=100)]
    radiation_database: Literal['PVGIS-SARAH3', 'PVGIS-ERA5', 'PVGIS-NSRDB'] | None = None


class PVGISMonthly(BaseModel):
    model_config = ConfigDict(extra='allow', allow_inf_nan=False)
    month: Annotated[int, Field(ge=1, le=12, strict=True)]
    E_m: NonNegative


class YieldInput(InputModel):
    installed_dc_kwp: Positive
    annual_specific_yield_kwh_per_kwp: NonNegative | None = None
    monthly_specific_yield_kwh_per_kwp: list[NonNegative] | None = Field(default=None, min_length=12, max_length=12)
    monthly_poa_irradiation_kwh_m2: list[NonNegative] | None = Field(default=None, min_length=12, max_length=12)
    performance_ratio: Efficiency | None = None
    total_system_loss_fraction: Fraction | None = None
    degradation_fraction: Fraction = 0
    operating_year: Annotated[int, Field(ge=1, le=100, strict=True)] = 1
    pvgis_result: dict[str, Any] | None = None

    @model_validator(mode='after')
    def one_basis(self):
        bases = [self.annual_specific_yield_kwh_per_kwp, self.monthly_specific_yield_kwh_per_kwp,
                 self.monthly_poa_irradiation_kwh_m2, self.pvgis_result]
        if sum(x is not None for x in bases) > 1:
            raise ValueError('Supply exactly one yield basis; do not mix production sources')
        if self.performance_ratio is not None and self.total_system_loss_fraction is not None:
            raise ValueError('Use performance_ratio OR total_system_loss_fraction to avoid double-counting')
        if self.monthly_poa_irradiation_kwh_m2 is None and (self.performance_ratio is not None or self.total_system_loss_fraction is not None):
            raise ValueError('Specific-yield and PVGIS inputs are already net of losses')
        return self


class FinancialInput(InputModel):
    capex: Positive
    annual_opex: NonNegative
    annual_generation_kwh: NonNegative
    electricity_value_per_kwh: NonNegative
    currency: Annotated[str, Field(min_length=1, max_length=32)]
    revenue_escalation_fraction: Annotated[float, Field(gt=-1, le=1)]
    opex_escalation_fraction: Annotated[float, Field(gt=-1, le=1)]
    degradation_fraction: Fraction
    discount_rate: Annotated[float, Field(ge=0, le=1)]
    project_life_years: Annotated[int, Field(ge=1, le=100, strict=True)]
    replacement_cost: NonNegative | None = None
    replacement_year: Annotated[int, Field(ge=1, le=100, strict=True)] | None = None
    tax_fraction: Fraction | None = None
    residual_value: NonNegative | None = None

    @model_validator(mode='after')
    def consistent_finance(self):
        if not self.currency.strip():
            raise ValueError('Currency must be explicit')
        if (self.replacement_cost is None) != (self.replacement_year is None):
            raise ValueError('Replacement cost and year must be supplied together')
        if self.replacement_year is not None and self.replacement_year > self.project_life_years:
            raise ValueError('Replacement year exceeds project life')
        return self


class Check(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)
    category: str
    status: Literal['PASS', 'WARNING', 'FAIL', 'NOT_CHECKED']
    limit: Any = None
    calculated_value: Any = None
    reason: str
    source: str


class DesignValidationInput(InputModel):
    system_sizing: dict[str, Any] | None = None
    module_data: ModuleData | None = None
    string_sizing: dict[str, Any] | None = None
    inverter_compatibility: dict[str, Any] | None = None
    bess_sizing: dict[str, Any] | None = None
    yield_estimate: dict[str, Any] | None = None
