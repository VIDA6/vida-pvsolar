"""CHP/CCHP and waste-heat screening contracts."""
from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from .energy_intelligence import NonNegative, Positive
from .models import Fraction, Identifier, Model


class EnergyDemandSummary(Model):
    electricity_mwh: NonNegative = 0.0
    useful_heat_mwh: NonNegative = 0.0
    cooling_mwh: NonNegative = 0.0


class CHPConversionSpec(Model):
    spec_id: Identifier
    fuel_input_mwh: NonNegative
    electric_efficiency: Fraction
    useful_heat_efficiency: Fraction
    source: str

    @model_validator(mode='after')
    def first_law_bound(self):
        if self.electric_efficiency + self.useful_heat_efficiency > 1 + 1e-12:
            raise ValueError('CHP electric + useful heat efficiency cannot exceed 1')
        return self


class CCHPConversionSpec(Model):
    chp: CHPConversionSpec
    heat_to_cooling_mwh: NonNegative
    absorption_cop: Positive


class CHPCCHPScreeningRequest(Model):
    study_id: Identifier
    demand: EnergyDemandSummary
    conversion: CHPConversionSpec | CCHPConversionSpec


class CHPCCHPScreeningResult(Model):
    study_id: Identifier
    mode: Literal['CHP', 'CCHP']
    fuel_input_mwh: NonNegative
    electricity_output_mwh: NonNegative
    gross_useful_heat_output_mwh: NonNegative
    heat_used_for_cooling_mwh: NonNegative
    net_useful_heat_output_mwh: NonNegative
    cooling_output_mwh: NonNegative
    electric_efficiency: Fraction
    useful_heat_efficiency: Fraction
    chp_overall_efficiency: Fraction
    unmet_electricity_mwh: NonNegative
    unmet_heat_mwh: NonNegative
    unmet_cooling_mwh: NonNegative
    surplus_electricity_mwh: NonNegative
    surplus_heat_mwh: NonNegative
    surplus_cooling_mwh: NonNegative
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


WasteHeatTechnology = Literal[
    'ECONOMIZER',
    'RECUPERATOR',
    'WASTE_HEAT_BOILER',
    'HEAT_PUMP',
    'ORC',
    'THERMAL_STORAGE',
]


class WasteHeatSource(Model):
    source_id: Identifier
    source_temperature_k: Positive
    available_thermal_duty_mw: NonNegative
    annual_hours: NonNegative
    source: str

    @model_validator(mode='after')
    def annual_hours_limit(self):
        if self.annual_hours > 8784:
            raise ValueError('annual_hours cannot exceed leap-year hours')
        return self


class WasteHeatSink(Model):
    sink_id: Identifier
    required_temperature_k: Positive
    required_thermal_duty_mw: NonNegative


class WasteHeatTechnologySpec(Model):
    technology: WasteHeatTechnology
    minimum_approach_k: NonNegative | None = None
    thermal_recovery_efficiency: Fraction | None = None
    heat_pump_cop: Positive | None = None
    orc_electric_efficiency: Fraction | None = None

    @model_validator(mode='after')
    def required_performance_data(self):
        if self.technology == 'HEAT_PUMP' and self.heat_pump_cop is None:
            raise ValueError('HEAT_PUMP screening requires explicit heat_pump_cop')
        if self.technology == 'ORC' and self.orc_electric_efficiency is None:
            raise ValueError('ORC screening requires explicit orc_electric_efficiency')
        if self.technology in {
            'ECONOMIZER', 'RECUPERATOR', 'WASTE_HEAT_BOILER', 'THERMAL_STORAGE'
        } and self.thermal_recovery_efficiency is None:
            raise ValueError(
                f'{self.technology} screening requires explicit thermal_recovery_efficiency'
            )
        return self


class WasteHeatScreeningRequest(Model):
    study_id: Identifier
    source: WasteHeatSource
    sink: WasteHeatSink | None = None
    technology: WasteHeatTechnologySpec


class WasteHeatScreeningResult(Model):
    study_id: Identifier
    technology: WasteHeatTechnology
    technically_screenable: bool
    available_heat_mwh_per_year: NonNegative
    useful_heat_mwh_per_year: NonNegative | None = None
    electric_output_mwh_per_year: NonNegative | None = None
    heat_pump_electricity_mwh_per_year: NonNegative | None = None
    source_temperature_k: Positive
    sink_temperature_k: Positive | None = None
    temperature_lift_k: float | None = None
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
