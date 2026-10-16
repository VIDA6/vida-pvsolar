import pytest
from pydantic import ValidationError

from app.adapters.tespy import (
    build_tespy_payload,
    run_tespy_network,
    tespy_dependency_available,
)
from app.platform.thermal import (
    ThermalComponent,
    ThermalConnection,
    ThermalNetwork,
    ThermalNetworkStudyRequest,
)


def network():
    return ThermalNetwork(
        network_id='thermal.test',
        components=[
            ThermalComponent(component_id='source', kind='SOURCE'),
            ThermalComponent(
                component_id='pump',
                kind='PUMP',
                parameters={'efficiency': 0.8},
            ),
            ThermalComponent(component_id='sink', kind='SINK'),
        ],
        connections=[
            ThermalConnection(
                connection_id='c1',
                from_component='source',
                from_port='out1',
                to_component='pump',
                to_port='in1',
                fluid='water',
                mass_flow_kg_s=2,
                temperature_k=300,
                pressure_bar=1,
            ),
            ThermalConnection(
                connection_id='c2',
                from_component='pump',
                from_port='out1',
                to_component='sink',
                to_port='in1',
                fluid='water',
            ),
        ],
        source='TEST FIXTURE',
    )


def test_thermal_network_rejects_unknown_component_reference():
    with pytest.raises(ValidationError, match='unknown component'):
        ThermalNetwork(
            network_id='bad',
            components=[
                ThermalComponent(component_id='source', kind='SOURCE'),
                ThermalComponent(component_id='sink', kind='SINK'),
            ],
            connections=[
                ThermalConnection(
                    connection_id='c',
                    from_component='source',
                    from_port='out1',
                    to_component='missing',
                    to_port='in1',
                    fluid='water',
                )
            ],
            source='fixture',
        )


def test_tespy_payload_preserves_components_ports_and_state_inputs():
    payload = build_tespy_payload(
        ThermalNetworkStudyRequest(study_id='thermal', network=network())
    )

    assert payload.executable is True
    assert payload.source_license == 'MIT'
    assert payload.component_records[1]['kind'] == 'PUMP'
    assert payload.component_records[1]['parameters']['efficiency'] == pytest.approx(0.8)
    assert payload.connection_records[0]['from_port'] == 'out1'
    assert payload.connection_records[0]['to_port'] == 'in1'
    assert payload.connection_records[0]['mass_flow_kg_s'] == pytest.approx(2)
    assert payload.connection_records[0]['temperature_k'] == pytest.approx(300)


def test_tespy_runtime_dependency_boundary_is_explicit():
    if not tespy_dependency_available():
        request = ThermalNetworkStudyRequest(study_id='thermal', network=network())
        with pytest.raises(RuntimeError, match='DEPENDENCY_UNAVAILABLE'):
            run_tespy_network(request)
    else:
        assert tespy_dependency_available() is True
