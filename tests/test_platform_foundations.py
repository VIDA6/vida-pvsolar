from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from app.platform import foundations as f
from app.platform.capabilities import FEATURES, registry, operational


def test_weather_missing_components_preserved_and_naive_rejected():
    raw = dict(dataset_id='weather', kind='USER_SUPPLIED', source='fixture', latitude_deg=35, longitude_deg=51,
               timezone='UTC', interval_minutes=60, records=[dict(timestamp=datetime(2025, 1, 1, tzinfo=timezone.utc), ghi_w_m2=100)])
    record = f.ResourceDataset(**raw).records[0]
    assert record.dni_w_m2 is None and record.dhi_w_m2 is None
    raw['records'][0]['timestamp'] = datetime(2025, 1, 1)
    with pytest.raises(ValidationError): f.ResourceDataset(**raw)


def test_foundations_have_typed_operational_boundaries():
    assert f.Scene(scene_id='scene').albedo is None
    assert f.TransformerSpec(component_id='t', revision=1, evidence_ids=[]).impedance_fraction is None
    assert f.Warranty(component_id='b', evidence_id='e').cycle_limit is None
    assert f.StudyResult(study_id='study', reason='Solver absent').status == 'NOT_CHECKED'
    assert f.ProtectionDevice(device_id='fuse').trip_curve_reference is None
    assert f.StructuralInput().roof_allowable_load_pa is None
    assert f.FailureMode(mode_id='f', component_id='i', effect='offline', source='user').failure_rate_per_year is None
    with pytest.raises(ValidationError): f.Scene(scene_id='scene', horizon_azimuth_deg=[0], horizon_elevation_deg=[])


def test_financing_procurement_and_standards_require_explicit_metadata():
    with pytest.raises(ValidationError): f.Financing(currency='USD', debt_amount=100)
    with pytest.raises(ValidationError): f.CurrencyAssumption(from_currency='IRR', to_currency='TOMAN', rate=10)
    with pytest.raises(ValidationError): f.StandardReference(identifier='IEC')
    with pytest.raises(ValidationError): f.ProcurementQuote(vendor='v', catalog_id='m', revision=1, price=100)
    with pytest.raises(ValidationError): f.PerformanceGuarantee(guarantee_id='g', metric='yield', contracted_value=100, unit='kWh')


def test_calibration_validation_periods_do_not_overlap():
    dates = [datetime(2025, m, 1, tzinfo=timezone.utc) for m in (1, 2, 3)]
    with pytest.raises(ValidationError): f.TwinModel(project_id='p', maturity='VALIDATED', model_version='1',
        raw_evidence_ids=['source'], calibration_period=(dates[0], dates[2]), validation_period=(dates[1], dates[2]))


def test_registry_foundations_are_never_operational():
    from app.platform.requirements import requirement_matrix
    assert len({feature.feature for feature in FEATURES}) == len(FEATURES)
    assert all(feature.tests and feature.module for feature in FEATURES if feature.status != 'NOT_IMPLEMENTED')
    assert set(operational()) == {feature.feature for feature in FEATURES if feature.status == 'IMPLEMENTED'}
    assert 'solar_position_transposition' in operational()
    assert 'peak_reduction' in operational()
    matrix = requirement_matrix()
    assert len(matrix) == 317 and len({r['requirement_id'] for r in matrix}) == 317
    assert all(r['status'] in {
        'IMPLEMENTED',
        'FOUNDATION_ONLY',
        'HOST_REQUIRED',
        'EXTERNAL_CREDENTIAL_REQUIRED',
        'NOT_IMPLEMENTED',
    } for r in matrix)


def test_interoperability_ml_jobs_and_renderer_interfaces_are_present():
    metric = f.InteroperabilityMetric(metric='annual_energy', value=100, unit='kWh', period='2025',
        system_boundary='net AC', tool='SAM', tool_version='user', source='supplied')
    assert metric.tool == 'SAM'
    assert f.Job(job_id='j', method='experiment', input_hash='x', state='PENDING').result_reference is None
    assert f.Renderer and f.CalendarAdapter and f.ProviderAdapter
    with pytest.raises(ValidationError): f.MLModelRecord(model_id='m', version='1')
    with pytest.raises(ValidationError): f.Experiment(experiment_id='x')
    quality = f.QualityDimensions(source_quality='UNKNOWN', model_applicability='NOT_CHECKED',
                                 validation_status='NOT_CHECKED', not_checked_count=7)
    assert f.BankabilityReview(project_id='p', quality=quality).bank_approval == 'NOT_CHECKED'
