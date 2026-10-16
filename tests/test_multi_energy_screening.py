import pytest
from pydantic import ValidationError

from app.platform.multi_energy import (
    CCHPConversionSpec,
    CHPConversionSpec,
    CHPCCHPScreeningRequest,
    EnergyDemandSummary,
    WasteHeatScreeningRequest,
    WasteHeatSink,
    WasteHeatSource,
    WasteHeatTechnologySpec,
)
from app.services.multi_energy import (
    evaluate_chp_cchp,
    screen_waste_heat,
)


def chp():
    return CHPConversionSpec(
        spec_id='chp1',
        fuel_input_mwh=100,
        electric_efficiency=0.35,
        useful_heat_efficiency=0.45,
        source='TEST FIXTURE',
    )


def test_chp_energy_accounting_uses_only_explicit_efficiencies():
    result = evaluate_chp_cchp(
        CHPCCHPScreeningRequest(
            study_id='chp',
            demand=EnergyDemandSummary(
                electricity_mwh=40,
                useful_heat_mwh=50,
                cooling_mwh=0,
            ),
            conversion=chp(),
        )
    )

    assert result.mode == 'CHP'
    assert result.electricity_output_mwh == pytest.approx(35)
    assert result.gross_useful_heat_output_mwh == pytest.approx(45)
    assert result.chp_overall_efficiency == pytest.approx(0.8)
    assert result.unmet_electricity_mwh == pytest.approx(5)
    assert result.unmet_heat_mwh == pytest.approx(5)


def test_cchp_consumes_heat_to_produce_cooling_without_double_counting():
    result = evaluate_chp_cchp(
        CHPCCHPScreeningRequest(
            study_id='cchp',
            demand=EnergyDemandSummary(
                electricity_mwh=30,
                useful_heat_mwh=30,
                cooling_mwh=12,
            ),
            conversion=CCHPConversionSpec(
                chp=chp(),
                heat_to_cooling_mwh=10,
                absorption_cop=1.2,
            ),
        )
    )

    assert result.mode == 'CCHP'
    assert result.gross_useful_heat_output_mwh == pytest.approx(45)
    assert result.heat_used_for_cooling_mwh == pytest.approx(10)
    assert result.net_useful_heat_output_mwh == pytest.approx(35)
    assert result.cooling_output_mwh == pytest.approx(12)
    assert result.chp_overall_efficiency == pytest.approx(0.8)


def test_chp_rejects_first_law_efficiency_above_one():
    with pytest.raises(ValidationError, match='cannot exceed 1'):
        CHPConversionSpec(
            spec_id='bad',
            fuel_input_mwh=100,
            electric_efficiency=0.6,
            useful_heat_efficiency=0.5,
            source='fixture',
        )


def test_cchp_rejects_more_heat_to_cooling_than_chp_produces():
    with pytest.raises(ValueError, match='cannot exceed CHP useful heat output'):
        evaluate_chp_cchp(
            CHPCCHPScreeningRequest(
                study_id='bad',
                demand=EnergyDemandSummary(),
                conversion=CCHPConversionSpec(
                    chp=chp(),
                    heat_to_cooling_mwh=50,
                    absorption_cop=1,
                ),
            )
        )


def source(temp=450, duty=2, hours=4000):
    return WasteHeatSource(
        source_id='wh',
        source_temperature_k=temp,
        available_thermal_duty_mw=duty,
        annual_hours=hours,
        source='TEST FIXTURE',
    )


def sink(temp=370, duty=1):
    return WasteHeatSink(
        sink_id='sink',
        required_temperature_k=temp,
        required_thermal_duty_mw=duty,
    )


def test_direct_waste_heat_recovery_checks_temperature_and_duty():
    result = screen_waste_heat(
        WasteHeatScreeningRequest(
            study_id='wh',
            source=source(),
            sink=sink(),
            technology=WasteHeatTechnologySpec(
                technology='ECONOMIZER',
                minimum_approach_k=20,
                thermal_recovery_efficiency=0.8,
            ),
        )
    )

    assert result.technically_screenable is True
    assert result.available_heat_mwh_per_year == pytest.approx(8000)
    # Sink is limited to 1 MW for 4000 h, then explicit 80% recovery.
    assert result.useful_heat_mwh_per_year == pytest.approx(3200)


def test_direct_recovery_fails_closed_on_insufficient_temperature():
    result = screen_waste_heat(
        WasteHeatScreeningRequest(
            study_id='wh',
            source=source(temp=380),
            sink=sink(temp=370),
            technology=WasteHeatTechnologySpec(
                technology='RECUPERATOR',
                minimum_approach_k=20,
                thermal_recovery_efficiency=0.8,
            ),
        )
    )
    assert result.technically_screenable is False
    assert 'INSUFFICIENT_SOURCE_TEMPERATURE_FOR_DIRECT_RECOVERY' in result.warnings


def test_heat_pump_requires_explicit_cop_and_reports_electricity():
    result = screen_waste_heat(
        WasteHeatScreeningRequest(
            study_id='hp',
            source=source(temp=320, duty=1, hours=1000),
            sink=sink(temp=360, duty=1.2),
            technology=WasteHeatTechnologySpec(
                technology='HEAT_PUMP',
                heat_pump_cop=4,
            ),
        )
    )
    assert result.technically_screenable is True
    assert result.temperature_lift_k == pytest.approx(40)
    assert result.useful_heat_mwh_per_year == pytest.approx(1200)
    assert result.heat_pump_electricity_mwh_per_year == pytest.approx(300)


def test_orc_output_uses_explicit_efficiency_not_temperature_correlation():
    result = screen_waste_heat(
        WasteHeatScreeningRequest(
            study_id='orc',
            source=source(temp=500, duty=2, hours=3000),
            technology=WasteHeatTechnologySpec(
                technology='ORC',
                orc_electric_efficiency=0.12,
            ),
        )
    )
    assert result.available_heat_mwh_per_year == pytest.approx(6000)
    assert result.electric_output_mwh_per_year == pytest.approx(720)


def test_waste_heat_technology_requires_performance_parameter():
    with pytest.raises(ValidationError, match='requires explicit'):
        WasteHeatTechnologySpec(technology='ORC')
