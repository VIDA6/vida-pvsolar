from dataclasses import replace

from fastapi.testclient import TestClient

from app import main
from app.main import app
from app.services.load_catalog import insert_revision
from app.services.motor_starting import calculate_start, to_surge_requirement
from test_load_catalog import record
from test_load_profile import instance, partial_request
from test_motor_starting import battery, inverter, motor

client = TestClient(app)


def configure(monkeypatch, tmp_path):
    load_db = tmp_path / 'loads.sqlite3'
    equipment_db = tmp_path / 'equipment.sqlite3'
    monkeypatch.setattr(
        main, 'settings',
        replace(
            main.settings,
            load_db_path=str(load_db),
            equipment_db_path=str(equipment_db),
        ),
    )
    return load_db, equipment_db


def test_load_catalog_status_and_categories_are_read_only(monkeypatch, tmp_path):
    load_db, _ = configure(monkeypatch, tmp_path)
    response = client.get('/v1/loads/status')
    assert response.status_code == 200
    assert response.json()['state'] == 'EMPTY_NOT_INITIALIZED'
    assert not load_db.exists()

    response = client.get('/v1/loads/categories')
    assert response.status_code == 200
    assert len(response.json()['sectors']) == 27
    assert not load_db.exists()
def test_load_catalog_search_and_resolve(monkeypatch, tmp_path):
    load_db, _ = configure(monkeypatch, tmp_path)
    insert_revision(load_db, record())

    response = client.get(
        '/v1/loads/search',
        params={'q': 'induction', 'sector': 'INDUSTRIAL'},
    )
    assert response.status_code == 200
    assert response.json()['count'] == 1

    response = client.get(
        '/v1/loads/resolve',
        params={'load_id': 'load.fixture.motor.7p5kw', 'revision': 1},
    )
    assert response.status_code == 200
    assert response.json()['model'] == 'FM-7P5'


def test_profile_generate_and_summary_api(monkeypatch, tmp_path):
    configure(monkeypatch, tmp_path)
    req = partial_request(instance()).model_dump(mode='json')
    response = client.post('/v1/load-profile/generate', json=req)
    assert response.status_code == 200
    body = response.json()
    assert body['total_energy_kwh'] == 24.0
    assert body['peak_15min_kw'] is None

    response = client.post('/v1/load-profile/summary', json={
        'instances': req['instances'],
        'profile': body,
    })
    assert response.status_code == 200
    assert response.json()['connected_load_kw'] == 1.0
def test_motor_calculate_aggregate_and_compatibility_api(monkeypatch, tmp_path):
    configure(monkeypatch, tmp_path)
    motor_a = motor().model_dump(mode='json')
    response = client.post('/v1/motor-start/calculate', json=motor_a)
    assert response.status_code == 200
    calculated = response.json()
    assert calculated['starting_kva'] > 0

    motor_b = motor(
        'motor.fixture.2', start_delay_sec=2,
        simultaneous_start_group='G1',
    ).model_dump(mode='json')
    motor_a['simultaneous_start_group'] = 'G1'
    response = client.post('/v1/motor-start/aggregate', json={
        'motors': [motor_a, motor_b],
    })
    assert response.status_code == 200
    assert response.json()['worst_case_starting_kva'] > calculated['starting_kva']

    surge = to_surge_requirement(calculate_start(motor()))
    payload = {
        'motor_surge': surge.model_dump(mode='json'),
        'inverter': {'explicit': inverter().model_dump(mode='json')},
        'battery': {'explicit': battery().model_dump(mode='json')},
        'battery_series': 4,
        'battery_parallel': 1,
    }
    response = client.post('/v1/motor-start/compatibility', json=payload)
    assert response.status_code == 200
    assert response.json()['overall_status'] == 'PASS'
