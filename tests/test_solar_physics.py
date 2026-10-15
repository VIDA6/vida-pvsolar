from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.platform.models import ModuleSpec, InverterSpec, SolarPhysicsProfileInput
from app.platform.solar_physics import (
    solar_position, plane_of_array, cell_temperature_noct, dc_power_kw,
    inverter_ac_power_kw, simulate_pv_profile,
)
from app.platform.pvlib_physics import (
    solar_position_pvlib, plane_of_array_pvlib, library_version,
)
from app.platform.workflow import compile_design
from app.platform.models import DesignRequirements
from test_engineering_services import MODULE, INVERTER
from test_platform_workflow import rooftop_requirements


def module_spec(**updates):
    raw = dict(component_id='m1', revision=1, electrical=MODULE, width_m=1, height_m=2,
               noct_c=45, power_temperature_coefficient_fraction_per_c=-.004,
               evidence_ids=['module-datasheet'])
    raw.update(updates)
    return ModuleSpec(**raw)


def inverter_spec(**updates):
    raw = dict(component_id='i1', revision=1, electrical=INVERTER, startup_voltage_v=150,
               efficiency=.98, evidence_ids=['inverter-datasheet'])
    raw.update(updates)
    return InverterSpec(**raw)


def test_solar_position_equinox_reference_and_night_geometry():
    noon = solar_position(datetime(2025, 3, 20, 12, tzinfo=timezone.utc), 0, 0, 'UTC')
    assert noon['elevation_deg'] > 87
    assert noon['zenith_deg'] < 3
    midnight = solar_position(datetime(2025, 3, 20, 0, tzinfo=timezone.utc), 0, 0, 'UTC')
    assert midnight['elevation_deg'] < -85


def test_poa_noct_dc_and_inverter_clipping_golden():
    poa = plane_of_array(ghi_w_m2=1000, dni_w_m2=800, dhi_w_m2=200,
                         solar_zenith_deg=0, solar_azimuth_deg=180,
                         surface_tilt_deg=0, surface_azimuth_deg=180, albedo=.2)
    assert poa['poa_total_w_m2'] == pytest.approx(1000)
    assert cell_temperature_noct(20, 800, 45) == pytest.approx(45)
    assert dc_power_kw(10, 1000, 25, -.004) == pytest.approx(10)
    inv = inverter_ac_power_kw(10, .98, 8)
    assert inv['ac_kw'] == 8
    assert inv['clipping_kw'] == pytest.approx(1.8)


def test_profile_night_generation_zero_and_explicit_losses_are_sequential():
    times = [datetime(2025, 3, 20, 0, tzinfo=timezone.utc),
             datetime(2025, 3, 20, 12, tzinfo=timezone.utc)]
    profile = SolarPhysicsProfileInput(
        latitude_deg=0, longitude_deg=0, surface_tilt_deg=0, surface_azimuth_deg=180,
        albedo=.2, timezone='UTC', time_basis='PARTIAL', timestep_hours=12,
        weather=[
            dict(timestamp=times[0], ghi_w_m2=100, dni_w_m2=100, dhi_w_m2=20, ambient_temperature_c=20),
            dict(timestamp=times[1], ghi_w_m2=1000, dni_w_m2=800, dhi_w_m2=200, ambient_temperature_c=20),
        ], input_source='synthetic golden')
    out = simulate_pv_profile(profile, module_spec(), inverter_spec(), module_count=20, modules_per_string=10,
                              loss_factors=[dict(category='soiling', fraction=.1, source='explicit'),
                                            dict(category='availability', fraction=.1, source='explicit')])
    assert out['rows'][0]['net_ac_power_kw'] == 0
    assert out['rows'][0]['input_quality'] == 'SUSPECT'
    assert out['annual_energy_kwh'] is None
    assert out['period_energy_kwh'] == pytest.approx(out['gross_ac_energy_kwh'] * .81)
    assert out['losses']['waterfall'][0]['category'] == 'soiling'
    assert out['losses']['waterfall'][1]['category'] == 'availability'


def test_full_year_physics_yield_integrates_into_compiler_and_package():
    year = 2025
    times = [datetime(year, 1, 1, tzinfo=timezone.utc) + timedelta(hours=i) for i in range(8760)]
    weather = []
    for t in times:
        daylight = 8 <= t.hour < 16
        weather.append(dict(timestamp=t, ghi_w_m2=700 if daylight else 0,
                            dni_w_m2=600 if daylight else 0, dhi_w_m2=100 if daylight else 0,
                            ambient_temperature_c=25))
    raw = rooftop_requirements()
    raw['modules'][0].update(noct_c=45, power_temperature_coefficient_fraction_per_c=-.004)
    raw['inverters'][0].update(efficiency=.98)
    raw.pop('specific_yield_kwh_per_kwp')
    raw['solar_physics'] = dict(latitude_deg=35, longitude_deg=51, surface_tilt_deg=30,
                                surface_azimuth_deg=180, albedo=.2, timezone='UTC',
                                time_basis='CALENDAR_YEAR', timestep_hours=1,
                                weather=weather, input_source='synthetic weather')
    raw['loss_factors'] = [dict(category='soiling', fraction=.02, source='explicit')]
    data = DesignRequirements(**raw)
    out = compile_design(data)
    assert out['selected_candidate_id']
    candidate = out['valid_candidates'][0]
    assert candidate['solar_physics']['annual_energy_kwh'] > 0
    assert candidate['yield']['result']['annual_energy_kwh'] == pytest.approx(candidate['solar_physics']['annual_energy_kwh'])
    package = out['engineering_package']
    assert package['sections']['14_pv_physics']['annual_energy_kwh'] == pytest.approx(candidate['solar_physics']['annual_energy_kwh'])
    assert package['sections']['13_loss_analysis']['waterfall'][0]['category'] == 'soiling'
    stages = {s['stage']: s for s in out['stages']}
    assert stages['SOLAR_RESOURCE']['status'] == 'SUCCESS'
    assert stages['YIELD']['status'] == 'SUCCESS'


def test_physics_missing_required_component_inputs_remains_not_checked():
    raw = rooftop_requirements()
    raw.pop('specific_yield_kwh_per_kwp')
    t = datetime(2025, 1, 1, 12, tzinfo=timezone.utc)
    raw['solar_physics'] = dict(latitude_deg=0, longitude_deg=0, surface_tilt_deg=0,
                                surface_azimuth_deg=180, timezone='UTC', time_basis='PARTIAL',
                                weather=[dict(timestamp=t, ghi_w_m2=1000, dni_w_m2=800, dhi_w_m2=200,
                                              ambient_temperature_c=25)], input_source='test')
    out = compile_design(DesignRequirements(**raw))
    assert not out['valid_candidates']
    assert out['incomplete_candidates']
    assert any(q['category'].endswith('solar_physics_inputs') and q['status'] == 'NOT_CHECKED'
               for q in out['incomplete_candidates'][0]['qa'])


def test_solar_and_simulation_inputs_cannot_silently_mix_pv_sources():
    raw = rooftop_requirements()
    raw.pop('specific_yield_kwh_per_kwp')
    t = datetime(2025, 1, 1, tzinfo=timezone.utc)
    raw['solar_physics'] = dict(latitude_deg=0, longitude_deg=0, surface_tilt_deg=0,
                                surface_azimuth_deg=180, timezone='UTC', time_basis='PARTIAL',
                                weather=[dict(timestamp=t, ghi_w_m2=0, dni_w_m2=0, dhi_w_m2=0,
                                              ambient_temperature_c=25)], input_source='test')
    raw['simulation'] = dict(timestamps=[t], pv_ac_kw=[1], load_kw=[1], grid_connected=True,
                             strategy='SELF_CONSUMPTION', time_basis='PARTIAL', timezone='UTC', input_source='test')
    with pytest.raises(ValidationError):
        DesignRequirements(**raw)


def test_pvlib_adapter_reference_geometry_and_version():
    t = datetime(2025, 3, 20, 12, tzinfo=timezone.utc)
    pos = solar_position_pvlib(t, 0, 0)
    assert pos['elevation_deg'] > 87
    poa = plane_of_array_pvlib(
        timestamp=t, ghi_w_m2=1000, dni_w_m2=800, dhi_w_m2=200,
        solar_zenith_deg=0, solar_azimuth_deg=180,
        surface_tilt_deg=0, surface_azimuth_deg=180,
        albedo=.2, model='isotropic',
    )
    assert poa['poa_total_w_m2'] == pytest.approx(1000)
    assert poa['transposition_model'] == 'isotropic'
    assert library_version() == '0.16.1'


def test_pvlib_profile_is_explicit_and_preserves_loss_boundary():
    times = [
        datetime(2025, 3, 20, 0, tzinfo=timezone.utc),
        datetime(2025, 3, 20, 12, tzinfo=timezone.utc),
    ]
    profile = SolarPhysicsProfileInput(
        latitude_deg=0, longitude_deg=0, surface_tilt_deg=0,
        surface_azimuth_deg=180, albedo=.2, timezone='UTC',
        physics_engine='PVLIB', transposition_model='isotropic',
        time_basis='PARTIAL', timestep_hours=12,
        weather=[
            dict(timestamp=times[0], ghi_w_m2=100, dni_w_m2=100,
                 dhi_w_m2=20, ambient_temperature_c=20),
            dict(timestamp=times[1], ghi_w_m2=1000, dni_w_m2=800,
                 dhi_w_m2=200, ambient_temperature_c=20),
        ],
        input_source='synthetic pvlib adapter test',
    )
    out = simulate_pv_profile(
        profile, module_spec(), inverter_spec(),
        module_count=20, modules_per_string=10,
        loss_factors=[dict(category='soiling', fraction=.1, source='explicit')],
    )
    assert out['physics_engine'] == 'PVLIB'
    assert out['library_versions']['pvlib'] == '0.16.1'
    assert out['method'].startswith('pvlib_0.16.1_isotropic_')
    assert out['rows'][0]['net_ac_power_kw'] == 0
    assert out['period_energy_kwh'] == pytest.approx(
        out['gross_ac_energy_kwh'] * .9
    )


@pytest.mark.parametrize('model', ['isotropic', 'haydavies', 'perez'])
def test_pvlib_transposition_models_return_finite_positive_poa(model):
    t = datetime(2025, 6, 21, 12, tzinfo=timezone.utc)
    poa = plane_of_array_pvlib(
        timestamp=t, ghi_w_m2=900, dni_w_m2=700, dhi_w_m2=200,
        solar_zenith_deg=30, solar_azimuth_deg=180,
        surface_tilt_deg=25, surface_azimuth_deg=180,
        albedo=.2, model=model,
    )
    assert poa['poa_total_w_m2'] > 0
    assert poa['poa_beam_w_m2'] >= 0
    assert poa['poa_sky_diffuse_w_m2'] >= 0
    assert poa['poa_ground_reflected_w_m2'] >= 0


def test_pre_inverter_loss_respects_clipping_before_ac_attribution():
    t = datetime(2025, 3, 20, 12, tzinfo=timezone.utc)
    profile = SolarPhysicsProfileInput(
        latitude_deg=0, longitude_deg=0, surface_tilt_deg=0,
        surface_azimuth_deg=180, albedo=.2, timezone='UTC',
        time_basis='PARTIAL', timestep_hours=1,
        weather=[dict(timestamp=t, ghi_w_m2=1000, dni_w_m2=800,
                      dhi_w_m2=200, ambient_temperature_c=20)],
        input_source='clipping boundary test',
    )
    clipped = inverter_spec(electrical={**INVERTER, 'ac_nominal_power_kw': 8.0})
    out = simulate_pv_profile(
        profile, module_spec(), clipped, module_count=20, modules_per_string=10,
        loss_factors=[
            dict(category='soiling', fraction=.1, source='explicit'),
            dict(category='availability', fraction=.1, source='explicit'),
        ],
    )
    soiling, availability = out['losses']['waterfall']
    assert soiling['boundary'] == 'PRE_INVERTER_DC'
    assert soiling['dc_loss_kwh'] > 0
    assert soiling['loss_kwh'] == pytest.approx(0.0)
    assert availability['boundary'] == 'POST_INVERTER_AC'
    assert out['gross_ac_energy_kwh'] == pytest.approx(8.0)
    assert out['ac_energy_after_pre_inverter_losses_kwh'] == pytest.approx(8.0)
    assert out['period_energy_kwh'] == pytest.approx(7.2)
    assert out['losses']['total_loss_kwh'] == pytest.approx(.8)
