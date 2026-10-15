import pytest
from pydantic import ValidationError

from app.platform.thermal import (
    FluidPropertyInput,
    FluidPropertyRequest,
)
from app.services.thermophysical import (
    coolprop_dependency_available,
    evaluate_fluid_properties,
)


def request():
    return FluidPropertyRequest(
        fluid='Water',
        input_a=FluidPropertyInput(key='TEMPERATURE_K', value=300),
        input_b=FluidPropertyInput(key='PRESSURE_PA', value=101325),
        outputs=['DENSITY_KG_PER_M3', 'SPECIFIC_HEAT_J_PER_KG_K'],
    )


def test_property_request_requires_two_distinct_independent_inputs():
    with pytest.raises(ValidationError, match='two distinct'):
        FluidPropertyRequest(
            fluid='Water',
            input_a=FluidPropertyInput(key='TEMPERATURE_K', value=300),
            input_b=FluidPropertyInput(key='TEMPERATURE_K', value=310),
            outputs=['DENSITY_KG_PER_M3'],
        )


def test_property_request_rejects_duplicate_outputs():
    with pytest.raises(ValidationError, match='Duplicate thermophysical output'):
        FluidPropertyRequest(
            fluid='Water',
            input_a=FluidPropertyInput(key='TEMPERATURE_K', value=300),
            input_b=FluidPropertyInput(key='PRESSURE_PA', value=101325),
            outputs=['DENSITY_KG_PER_M3', 'DENSITY_KG_PER_M3'],
        )


def test_coolprop_service_is_controlled_and_fail_closed_when_dependency_missing():
    if not coolprop_dependency_available():
        with pytest.raises(RuntimeError, match='DEPENDENCY_UNAVAILABLE'):
            evaluate_fluid_properties(request())
    else:
        result = evaluate_fluid_properties(request())
        assert result.solver == 'CoolProp'
        assert 900 < result.values['DENSITY_KG_PER_M3'] < 1100
        assert 3000 < result.values['SPECIFIC_HEAT_J_PER_KG_K'] < 5000
