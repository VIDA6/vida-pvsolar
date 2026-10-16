import pytest
from pydantic import ValidationError

from app.adapters.salib import (
    build_salib_problem,
    run_salib_analysis,
    salib_dependency_available,
)
from app.platform.sensitivity import (
    GlobalSensitivityProblem,
    OneWaySensitivityRequest,
    SensitivityParameter,
)
from app.services.sensitivity import evaluate_one_way_sensitivity


def parameters():
    return [
        SensitivityParameter(name='x', lower=0, base=1, upper=2, unit='-'),
        SensitivityParameter(name='y', lower=1, base=2, upper=4, unit='-'),
    ]


def test_one_way_sensitivity_changes_one_parameter_at_a_time():
    request = OneWaySensitivityRequest(
        study_id='sens',
        output_name='f',
        parameters=parameters(),
    )

    def evaluator(values):
        return 3 * values['x'] + values['y']

    result = evaluate_one_way_sensitivity(request, evaluator)
    x = next(point for point in result.points if point.parameter == 'x')
    y = next(point for point in result.points if point.parameter == 'y')

    assert x.base_output == pytest.approx(5)
    assert x.lower_output == pytest.approx(2)
    assert x.upper_output == pytest.approx(8)
    assert x.output_swing == pytest.approx(6)
    assert x.slope_low_to_high == pytest.approx(3)

    assert y.lower_output == pytest.approx(4)
    assert y.upper_output == pytest.approx(7)
    assert y.output_swing == pytest.approx(3)
    assert result.ranking_by_absolute_swing == ['x', 'y']


def test_one_way_evaluator_receives_independent_input_dicts():
    seen = []

    def evaluator(values):
        seen.append(dict(values))
        values['x'] = 999
        return values['y']

    evaluate_one_way_sensitivity(
        OneWaySensitivityRequest(
            study_id='sens',
            output_name='f',
            parameters=parameters(),
        ),
        evaluator,
    )

    # Mutating one evaluator input must not contaminate later cases.
    assert any(item['x'] == 1 for item in seen)
    assert seen[-1]['x'] == 1


def test_sensitivity_parameter_requires_ordered_nonzero_range():
    with pytest.raises(ValidationError, match='lower <= base <= upper'):
        SensitivityParameter(name='bad', lower=2, base=1, upper=3)
    with pytest.raises(ValidationError, match='must differ'):
        SensitivityParameter(name='flat', lower=1, base=1, upper=1)


def test_salib_problem_payload_matches_names_bounds_seed_and_method():
    problem = GlobalSensitivityProblem(
        study_id='global',
        method='SOBOL',
        parameters=parameters(),
        sample_size=1024,
        seed=42,
        calc_second_order=True,
    )
    payload = build_salib_problem(problem)

    assert payload.executable is True
    assert payload.source_license == 'MIT'
    assert payload.problem == {
        'num_vars': 2,
        'names': ['x', 'y'],
        'bounds': [[0.0, 2.0], [1.0, 4.0]],
    }
    assert payload.sample_size == 1024
    assert payload.seed == 42
    assert payload.options['calc_second_order'] is True
    assert payload.options['scramble'] is True


def test_morris_payload_has_explicit_levels_without_running_salib():
    payload = build_salib_problem(
        GlobalSensitivityProblem(
            study_id='morris',
            method='MORRIS',
            parameters=parameters(),
            sample_size=100,
            seed=7,
        )
    )
    assert payload.options == {'num_levels': 4}


def test_salib_runtime_dependency_boundary_is_explicit():
    problem = GlobalSensitivityProblem(
        study_id='global',
        method='SOBOL',
        parameters=parameters(),
        sample_size=16,
    )
    if not salib_dependency_available():
        with pytest.raises(RuntimeError, match='DEPENDENCY_UNAVAILABLE'):
            run_salib_analysis(problem, lambda values: values['x'] + values['y'])
    else:
        assert salib_dependency_available() is True
