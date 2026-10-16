"""Vida-owned CHP/CCHP and waste-heat screening."""
from __future__ import annotations

from ..platform.multi_energy import (
    CCHPConversionSpec,
    CHPCCHPScreeningRequest,
    CHPCCHPScreeningResult,
    WasteHeatScreeningRequest,
    WasteHeatScreeningResult,
)


def evaluate_chp_cchp(
    request: CHPCCHPScreeningRequest,
) -> CHPCCHPScreeningResult:
    conversion = request.conversion
    if isinstance(conversion, CCHPConversionSpec):
        chp = conversion.chp
        mode = 'CCHP'
        heat_for_cooling = float(conversion.heat_to_cooling_mwh)
        cooling_output = heat_for_cooling * float(conversion.absorption_cop)
    else:
        chp = conversion
        mode = 'CHP'
        heat_for_cooling = 0.0
        cooling_output = 0.0

    fuel = float(chp.fuel_input_mwh)
    electricity = fuel * float(chp.electric_efficiency)
    gross_heat = fuel * float(chp.useful_heat_efficiency)
    if heat_for_cooling > gross_heat + 1e-9:
        raise ValueError('heat_to_cooling_mwh cannot exceed CHP useful heat output')
    net_heat = gross_heat - heat_for_cooling

    demand = request.demand
    warnings: list[str] = []
    if mode == 'CCHP' and demand.cooling_mwh == 0 and cooling_output > 0:
        warnings.append('COOLING_OUTPUT_WITHOUT_STATED_COOLING_DEMAND')

    return CHPCCHPScreeningResult(
        study_id=request.study_id,
        mode=mode,
        fuel_input_mwh=fuel,
        electricity_output_mwh=electricity,
        gross_useful_heat_output_mwh=gross_heat,
        heat_used_for_cooling_mwh=heat_for_cooling,
        net_useful_heat_output_mwh=net_heat,
        cooling_output_mwh=cooling_output,
        electric_efficiency=chp.electric_efficiency,
        useful_heat_efficiency=chp.useful_heat_efficiency,
        chp_overall_efficiency=float(chp.electric_efficiency)
        + float(chp.useful_heat_efficiency),
        unmet_electricity_mwh=max(float(demand.electricity_mwh) - electricity, 0.0),
        unmet_heat_mwh=max(float(demand.useful_heat_mwh) - net_heat, 0.0),
        unmet_cooling_mwh=max(float(demand.cooling_mwh) - cooling_output, 0.0),
        surplus_electricity_mwh=max(electricity - float(demand.electricity_mwh), 0.0),
        surplus_heat_mwh=max(net_heat - float(demand.useful_heat_mwh), 0.0),
        surplus_cooling_mwh=max(cooling_output - float(demand.cooling_mwh), 0.0),
        warnings=warnings,
        limitations=[
            'Screening energy accounting only; no hourly dispatch, part-load curve or start/stop model.',
            'Fuel input, efficiencies and absorption COP are caller-supplied; Vida does not invent technology performance.',
            'CHP overall efficiency is electric plus useful-heat efficiency before cooling conversion.',
            'Cooling output is not added to CHP overall efficiency because that would mix service output with first-law conversion efficiency.',
            'No CAPEX, OPEX, emissions factor, grid tariff or resilience value is inferred.',
        ],
    )


def screen_waste_heat(
    request: WasteHeatScreeningRequest,
) -> WasteHeatScreeningResult:
    source = request.source
    spec = request.technology
    available_heat = (
        float(source.available_thermal_duty_mw) * float(source.annual_hours)
    )
    sink_temp = (
        None if request.sink is None else float(request.sink.required_temperature_k)
    )
    lift = (
        None
        if sink_temp is None
        else sink_temp - float(source.source_temperature_k)
    )
    warnings: list[str] = []
    screenable = True
    useful_heat = None
    electric_output = None
    hp_electricity = None

    if spec.technology in {'ECONOMIZER', 'RECUPERATOR', 'WASTE_HEAT_BOILER'}:
        if request.sink is None:
            screenable = False
            warnings.append('THERMAL_SINK_REQUIRED')
        else:
            approach = float(spec.minimum_approach_k or 0.0)
            if float(source.source_temperature_k) < sink_temp + approach:
                screenable = False
                warnings.append('INSUFFICIENT_SOURCE_TEMPERATURE_FOR_DIRECT_RECOVERY')
        if screenable:
            duty_limit = min(
                float(source.available_thermal_duty_mw),
                float(request.sink.required_thermal_duty_mw),
            )
            useful_heat = (
                duty_limit
                * float(source.annual_hours)
                * float(spec.thermal_recovery_efficiency)
            )

    elif spec.technology == 'HEAT_PUMP':
        if request.sink is None:
            screenable = False
            warnings.append('THERMAL_SINK_REQUIRED')
        else:
            delivered = min(
                float(request.sink.required_thermal_duty_mw)
                * float(source.annual_hours),
                available_heat
                / max(
                    1.0 - 1.0 / float(spec.heat_pump_cop),
                    1e-12,
                )
                if float(spec.heat_pump_cop) > 1
                else 0.0,
            )
            if float(spec.heat_pump_cop) <= 1:
                screenable = False
                warnings.append('HEAT_PUMP_COP_MUST_EXCEED_ONE_FOR_HEATING_SCREENING')
            else:
                useful_heat = delivered
                hp_electricity = delivered / float(spec.heat_pump_cop)

    elif spec.technology == 'ORC':
        electric_output = (
            available_heat * float(spec.orc_electric_efficiency)
        )

    elif spec.technology == 'THERMAL_STORAGE':
        useful_heat = (
            available_heat * float(spec.thermal_recovery_efficiency)
        )
        warnings.append('STORAGE_POWER_ENERGY_DURATION_NOT_SIZED_BY_THIS_SCREENING')

    return WasteHeatScreeningResult(
        study_id=request.study_id,
        technology=spec.technology,
        technically_screenable=screenable,
        available_heat_mwh_per_year=available_heat,
        useful_heat_mwh_per_year=useful_heat,
        electric_output_mwh_per_year=electric_output,
        heat_pump_electricity_mwh_per_year=hp_electricity,
        source_temperature_k=source.source_temperature_k,
        sink_temperature_k=sink_temp,
        temperature_lift_k=lift,
        warnings=warnings,
        limitations=[
            'Screening only; no equipment vendor correlation, pinch analysis, pressure drop or detailed process integration.',
            'Performance efficiency/COP is caller-supplied and must come from an engineering source.',
            'Annual-hours aggregation does not model chronological coincidence between source and sink.',
            'ORC result uses explicit conversion efficiency only and does not infer fluid/cycle performance from source temperature.',
            'Heat-pump result is a first-law screening balance, not a detailed thermodynamic cycle model.',
        ],
    )
