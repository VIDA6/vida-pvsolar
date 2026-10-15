import math

import pytest

from app.adapters.salib import (
    SensitivityRuntimeError,
    run_salib_analysis,
    salib_dependency_available,
)
from app.platform.sensitivity import (
    GlobalSensitivityProblem,
    SensitivityParameter,
)


pytestmark = pytest.mark.skipif(
    not salib_dependency_available(),
    reason="SALib runtime dependency unavailable",
)


def ishigami_problem(second_order=False, sample_size=2048, seed=42):
    return GlobalSensitivityProblem(
        study_id="salib.ishigami",
        method="SOBOL",
        parameters=[
            SensitivityParameter(
                name="x1",
                lower=-math.pi,
                base=0,
                upper=math.pi,
            ),
            SensitivityParameter(
                name="x2",
                lower=-math.pi,
                base=0,
                upper=math.pi,
            ),
            SensitivityParameter(
                name="x3",
                lower=-math.pi,
                base=0,
                upper=math.pi,
            ),
        ],
        sample_size=sample_size,
        seed=seed,
        calc_second_order=second_order,
    )


def ishigami(values):
    x1 = values["x1"]
    x2 = values["x2"]
    x3 = values["x3"]
    return math.sin(x1) + 7 * math.sin(x2) ** 2 + 0.1 * x3**4 * math.sin(x1)


def test_sobol_ishigami_runtime_matches_known_first_and_total_order_indices():
    result = run_salib_analysis(ishigami_problem(), ishigami)

    assert result.method == "SOBOL"
    assert result.solver == "SALib"
    assert result.solver_version == "1.6.0"
    assert result.sample_rows == 2048 * (3 + 2)
    assert result.evaluated_rows == result.sample_rows

    by_name = {item.parameter: item for item in result.indices}
    assert by_name["x1"].first_order == pytest.approx(0.3139, abs=0.04)
    assert by_name["x2"].first_order == pytest.approx(0.4424, abs=0.04)
    assert by_name["x3"].first_order == pytest.approx(0.0, abs=0.04)

    assert by_name["x1"].total_order == pytest.approx(0.5576, abs=0.04)
    assert by_name["x2"].total_order == pytest.approx(0.4424, abs=0.04)
    assert by_name["x3"].total_order == pytest.approx(0.2437, abs=0.04)


def test_sobol_second_order_outputs_are_normalized_when_requested():
    result = run_salib_analysis(
        ishigami_problem(second_order=True, sample_size=1024, seed=7),
        ishigami,
    )

    assert result.sample_rows == 1024 * (2 * 3 + 2)
    assert len(result.second_order_indices) == 3
    pairs = {
        (item.parameter_i, item.parameter_j): item
        for item in result.second_order_indices
    }
    assert ("x1", "x3") in pairs
    assert math.isfinite(pairs[("x1", "x3")].second_order)


def morris_problem(seed=9):
    return GlobalSensitivityProblem(
        study_id="salib.morris.linear",
        method="MORRIS",
        parameters=[
            SensitivityParameter(name="x", lower=0, base=0.5, upper=1),
            SensitivityParameter(name="y", lower=0, base=0.5, upper=1),
            SensitivityParameter(name="z", lower=0, base=0.5, upper=1),
        ],
        sample_size=128,
        seed=seed,
    )


def linear_model(values):
    return 3.0 * values["x"] + 0.5 * values["y"] + 0.05 * values["z"]


def test_morris_runtime_recovers_linear_effect_ranking():
    result = run_salib_analysis(morris_problem(), linear_model)

    assert result.method == "MORRIS"
    by_name = {item.parameter: item for item in result.indices}

    assert by_name["x"].morris_mu_star == pytest.approx(3.0, rel=1e-8)
    assert by_name["y"].morris_mu_star == pytest.approx(0.5, rel=1e-8)
    assert by_name["z"].morris_mu_star == pytest.approx(0.05, rel=1e-8)
    assert by_name["x"].morris_sigma == pytest.approx(0.0, abs=1e-12)
    assert (
        by_name["x"].morris_mu_star
        > by_name["y"].morris_mu_star
        > by_name["z"].morris_mu_star
    )


def test_salib_seed_reproducibility_is_preserved():
    first = run_salib_analysis(morris_problem(seed=123), linear_model)
    second = run_salib_analysis(morris_problem(seed=123), linear_model)

    assert first.sample_rows == second.sample_rows
    assert first.indices == second.indices


def test_nonfinite_model_output_fails_closed():
    with pytest.raises(
        SensitivityRuntimeError,
        match="MODEL_OUTPUT_NON_FINITE",
    ):
        run_salib_analysis(
            morris_problem(),
            lambda values: float("nan"),
        )


def test_model_exception_is_normalized_with_row_context():
    def failing(values):
        raise RuntimeError("boom")

    with pytest.raises(
        SensitivityRuntimeError,
        match="MODEL_EVALUATION_FAILED",
    ):
        run_salib_analysis(morris_problem(), failing)


def test_constant_model_output_is_rejected_for_global_sensitivity():
    with pytest.raises(
        SensitivityRuntimeError,
        match="ZERO_OUTPUT_VARIANCE",
    ):
        run_salib_analysis(morris_problem(), lambda values: 1.0)
