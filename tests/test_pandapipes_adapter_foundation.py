import pytest
from pydantic import ValidationError

from app.adapters.pandapipes import (
    build_pandapipes_payload,
    pandapipes_dependency_available,
    run_pandapipes_pipeflow,
)
from app.platform.gas import (
    GasCompressor,
    GasExternalGrid,
    GasJunction,
    GasNetwork,
    GasNetworkStudyRequest,
    GasPipe,
    GasSink,
    GasSource,
)


def network():
    return GasNetwork(
        network_id='gas.test',
        fluid='methane',
        junctions=[
            GasJunction(junction_id='j1', nominal_pressure_bar=30, temperature_k=288.15),
            GasJunction(junction_id='j2', nominal_pressure_bar=20, temperature_k=288.15),
        ],
        pipes=[
            GasPipe(
                pipe_id='p1',
                from_junction='j1',
                to_junction='j2',
                length_km=10,
                inner_diameter_mm=300,
                roughness_mm=0.05,
            )
        ],
        sources=[GasSource(source_id='s1', junction_id='j1', mass_flow_kg_s=5)],
        sinks=[GasSink(sink_id='d1', junction_id='j2', mass_flow_kg_s=4)],
        compressors=[
            GasCompressor(
                compressor_id='c1',
                from_junction='j1',
                to_junction='j2',
                pressure_ratio=1.2,
            )
        ],
        external_grids=[
            GasExternalGrid(
                external_grid_id='eg1',
                junction_id='j1',
                pressure_bar=30,
                temperature_k=288.15,
            )
        ],
        source='TEST FIXTURE',
    )


def test_gas_network_rejects_unknown_junction_reference():
    with pytest.raises(ValidationError, match='unknown junction'):
        GasNetwork(
            network_id='bad',
            junctions=[
                GasJunction(junction_id='j1', nominal_pressure_bar=10, temperature_k=290)
            ],
            pipes=[
                GasPipe(
                    pipe_id='p',
                    from_junction='j1',
                    to_junction='missing',
                    length_km=1,
                    inner_diameter_mm=100,
                )
            ],
            external_grids=[
                GasExternalGrid(
                    external_grid_id='e',
                    junction_id='j1',
                    pressure_bar=10,
                    temperature_k=290,
                )
            ],
            fluid='methane',
            source='fixture',
        )


def test_gas_compressor_rejects_pressure_ratio_below_one():
    with pytest.raises(ValidationError, match='must be >= 1'):
        GasCompressor(
            compressor_id='c',
            from_junction='j1',
            to_junction='j2',
            pressure_ratio=0.9,
        )


def test_pandapipes_payload_preserves_explicit_hydraulic_inputs():
    request = GasNetworkStudyRequest(study_id='gas', network=network())
    payload = build_pandapipes_payload(request)

    assert payload.executable is True
    assert payload.source_license == 'BSD-3-Clause'
    assert payload.fluid == 'methane'
    assert payload.junction_records[0]['pn_bar'] == pytest.approx(30)
    assert payload.pipe_records[0]['inner_diameter_mm'] == pytest.approx(300)
    assert payload.pipe_records[0]['roughness_mm'] == pytest.approx(0.05)
    assert payload.source_records[0]['mdot_kg_per_s'] == pytest.approx(5)
    assert payload.sink_records[0]['mdot_kg_per_s'] == pytest.approx(4)
    assert payload.compressor_records[0]['pressure_ratio'] == pytest.approx(1.2)


def test_pandapipes_runtime_dependency_boundary_is_explicit():
    if not pandapipes_dependency_available():
        request = GasNetworkStudyRequest(study_id='gas', network=network())
        with pytest.raises(RuntimeError, match='ISOLATED_RUNTIME_UNAVAILABLE'):
            run_pandapipes_pipeflow(request)
    else:
        assert pandapipes_dependency_available() is True


def test_pandapipes_dependency_requires_runnable_interpreter_not_just_existing_file(
    tmp_path,
    monkeypatch,
):
    fake_python = tmp_path / "python.exe"
    fake_python.write_text("not a python interpreter", encoding="utf-8")
    monkeypatch.setenv("VIDA_PANDAPIPES_PYTHON", str(fake_python))

    assert pandapipes_dependency_available() is False
